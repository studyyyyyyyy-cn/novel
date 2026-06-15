"""
交互式菜单系统

依赖链:
  世界观  ← user_story
  大纲    ← user_story + 世界观(如有)
  人物    ← 世界观 + 大纲
  卷纲    ← 世界观 + 大纲 + 人物 (≥2卷)
  细纲    ← 世界观 + 人物 + 卷纲
  事件记忆 ← 世界观 + 大纲 + 细纲
  正文    ← 细纲 + 人物 + 世界观 + 大纲 + 事件记忆
"""

import os, sys
from config import create_llm
from project_manager import (
    list_projects, create_project, load_project, save_component,
    save_chapter, save_all, save_character_cards, extract_novel_name,
)
from logger import init_logger, get_logger
from interrupt_handler import (
    is_interrupted, reset_interrupted, check_interrupt, setup as setup_interrupt,
)
from execution_lock import execution_lock


# ============================================================
# 审查模块配置
# ============================================================

REVIEW_COMPONENTS = {
    "1": ("worldbuilding", "world_setting", "世界观", "run_worldbuilding_agent"),
    "2": ("outline", "outline", "大纲", "run_outline_agent"),
    "3": ("detailed_outline", "detailed_outline", "细纲", "run_detailed_outline_agent"),
    "4": ("volume_outline", "volume_outline", "章纲", "run_volume_outline_agent"),
    "5": ("chapter", None, "正文", "run_chapter_agent"),
}


def _clear_review_state(state):
    for k in ("review_feedback", "review_suggestions", "review_passed",
              "review_avg_score", "review_scores", "review_comment"):
        state.pop(k, None)


def _display_review_result(result: dict, title: str = "审查结果"):
    """展示审查评分与编号建议"""
    print(f"\n{'═' * 50}")
    print(f"  {title}")
    print(f"{'═' * 50}")
    avg = result.get("review_avg_score", 0)
    passed = result.get("review_passed", False)
    status = "✓ 通过" if passed else "✗ 未通过"
    print(f"\n  综合评分: {avg}/10  [{status}] (及格线 8.0)")

    scores = result.get("review_scores", {})
    if scores:
        print(f"\n  各维度评分:")
        for dim, score in scores.items():
            s = int(score) if isinstance(score, (int, float)) else 0
            s = max(0, min(10, s))
            bar = "█" * s + "░" * (10 - s)
            print(f"    {dim}: {s}/10  {bar}")

    comment = result.get("review_comment", "")
    if comment:
        print(f"\n  总体评价: {comment}")

    suggestions = result.get("review_suggestions", [])
    if suggestions:
        print(f"\n  📋 改进建议 (优先级从高到低):")
        print(f"  {'─' * 45}")
        for i, s in enumerate(suggestions, 1):
            print(f"  [{i}] {s}")
    else:
        print(f"\n  （无改进建议）")
    print(f"  {'─' * 45}")


def _select_review_suggestions(suggestions: list[str]) -> list[str]:
    """让用户勾选要采纳的审查意见"""
    if not suggestions:
        return []

    print(f"\n  请选择要采纳的改进意见:")
    for i, s in enumerate(suggestions, 1):
        print(f"    {i}. {s}")
    print(f"\n  输入编号，逗号分隔 (如 1,3) 或 A 全选，回车跳过")
    raw = input("  👉 ").strip()

    if not raw:
        return []
    if raw.upper() == "A":
        return list(suggestions)

    selected = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < len(suggestions):
                selected.append(suggestions[idx])
    return selected


def _build_feedback(selected: list[str], custom: str = "") -> str:
    """将选中的建议与用户自填意见合并为 edit_feedback"""
    parts = []
    if selected:
        parts.append("【审查改进意见 — 请逐条落实】")
        for i, s in enumerate(selected, 1):
            parts.append(f"{i}. {s}")
    if custom.strip():
        parts.append(f"\n【用户补充意见】\n{custom.strip()}")
    return "\n".join(parts)


def _get_agent_fn(agent_import: str):
    """动态导入 agent 函数"""
    if agent_import == "run_worldbuilding_agent":
        from agents.worldbuilding_agent import run_worldbuilding_agent
        return run_worldbuilding_agent
    elif agent_import == "run_outline_agent":
        from agents.outline_agent import run_outline_agent
        return run_outline_agent
    elif agent_import == "run_volume_outline_agent":
        from agents.volume_outline_agent import run_volume_outline_agent
        return run_volume_outline_agent
    elif agent_import == "run_detailed_outline_agent":
        from agents.detailed_outline_agent import run_detailed_outline_agent
        return run_detailed_outline_agent
    elif agent_import == "run_chapter_agent":
        from agents.chapter_agent import run_chapter_agent
        return run_chapter_agent
    raise ValueError(f"未知 agent: {agent_import}")


def _post_review_interactive(state, suggestions, component_name, project_dir,
                              llm, component_key, agent_import, old_content,
                              chapter_index):
    """审查后交互：展示建议列表让用户自由勾选，可选的修改流程。
    返回: "keep" | "modified" | "back"
    """
    if not suggestions:
        # 无建议 → 简化菜单
        print(f"\n  {'─' * 45}")
        print(f"  （无改进建议）")
        print(f"  0/回车 — 返回")
        print(f"  {'─' * 45}")
        c = input("  👉 请选择: ").strip()
        _clear_review_state(state)
        return "back" if c == "0" else "keep"

    # 展示所有建议（可选勾选）
    print(f"\n  {'─' * 45}")
    print(f"  📋 改进建议 — 勾选要应用的 (可多选，仅应用选中的)")
    print(f"  {'─' * 45}")
    for i, s in enumerate(suggestions, 1):
        print(f"  [{i}] {s}")
    print(f"\n  [A] 全选    [0/回车] 保留原文件不修改")
    print(f"  {'─' * 45}")

    raw = input("  👉 输入编号 (逗号分隔, 如 1,3): ").strip()

    # 解析选择
    if not raw or raw == "0":
        print(f"  ✓ 未选择建议，保留原文件")
        _clear_review_state(state)
        return "keep"

    if raw.upper() == "A":
        selected = list(suggestions)
        print(f"  ✓ 已全选 {len(selected)} 条建议")
    else:
        selected = []
        for part in raw.replace("，", ",").split(","):
            part = part.strip()
            if part.isdigit():
                idx = int(part) - 1
                if 0 <= idx < len(suggestions):
                    selected.append(suggestions[idx])
        if not selected:
            print(f"  ✓ 未选中有效建议，保留原文件")
            _clear_review_state(state)
            return "keep"
        print(f"  ✓ 已选择 {len(selected)} 条建议")

    # 可选：补充自定义意见
    print(f"\n  可输入补充修改意见 (空行结束，直接回车跳过):")
    custom = _input_multiline("  ")

    # 执行修改
    agent_fn = _get_agent_fn(agent_import)
    state, status = _apply_review_modify(
        project_dir, state, llm, component_key, component_name,
        agent_fn, old_content, chapter_index, selected, custom)
    return "modified" if status == "done" else "back"


def _apply_review_modify(project_dir, state, llm, component_key, component_name,
                          agent_fn, old_content, chapter_index=None,
                          selected_suggestions=None, custom_feedback=""):
    """根据选中的建议修改 → 新旧对比 → 用户决定。返回 (state, "done"|"back")"""
    # 组装反馈（建议已在 _post_review_interactive 中由用户勾选）
    feedback = _build_feedback(selected_suggestions or [], custom_feedback)
    if not feedback.strip():
        print(f"  ⚠ 未选择任何意见，取消修改")
        return state, "back"

    state["edit_feedback"] = feedback
    _clear_review_state(state)

    if execution_lock.is_executing:
        print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
        state.pop("edit_feedback", None)
        return state, "back"

    print(f"\n  🔄 正在根据审查意见修改{component_name}...\n")
    try:
        temp_state = dict(state)
        if chapter_index is not None:
            temp_state["chapter_index"] = chapter_index
        result = agent_fn(temp_state, llm)
    except Exception as e:
        print(f"\n  ❌ 修改失败: {e}")
        import traceback; traceback.print_exc()
        state.pop("edit_feedback", None)
        return state, "back"

    # --- 提取新内容 ---
    is_chapter = (component_key == "chapter" and chapter_index is not None)
    if is_chapter:
        new_ch = next((ch for ch in result.get("chapters", []) if ch.get("index") == chapter_index), None)
        if not new_ch or len(new_ch.get("content", "")) < 100:
            print(f"  ❌ 修改失败，未生成有效内容")
            state.pop("edit_feedback", None)
            return state, "back"
        new_content = new_ch.get("content", "")
    else:
        new_content = result.get(component_key, "")
        if not new_content:
            for k, v in result.items():
                if isinstance(v, str) and len(v) > 50 and k != "current_step":
                    new_content = v; break
        if not new_content:
            print(f"  ❌ 修改失败，未生成新内容")
            state.pop("edit_feedback", None)
            return state, "back"

    # --- 对比菜单 (有上限，防止无限查看) ---
    decision = None  # "save" | "keep" | "cancel"
    for _ in range(20):
        _print_header(f"{component_name} — 修改后对比")
        print(f"\n  [原版] {len(old_content)} 字  |  [修改版] {len(new_content)} 字")
        print(f"  {'─' * 45}")
        print(f"  1 — 保存修改版    2 — 保留原版")
        print(f"  3 — 查看原版      4 — 查看修改版")
        print(f"  0 — 返回")
        choice = input("\n  👉 请选择: ").strip()

        if choice == "1":
            if is_chapter:
                updated = [c for c in state.get("chapters", []) if c["index"] != chapter_index]
                updated.append(new_ch)
                state["chapters"] = updated
                save_chapter(project_dir, chapter_index, new_ch.get("title", ""),
                           new_content, new_ch.get("volume", 1))
            else:
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
            print(f"  ✓ 已保存修改版")
            decision = "save"; break
        elif choice == "2":
            print(f"  ✓ 保留原版")
            decision = "keep"; break
        elif choice == "3":
            label = "原版" if is_chapter else f"原版 {component_name}"
            _show_content(label, old_content); input("\n按回车...")
        elif choice == "4":
            label = "修改版" if is_chapter else f"修改版 {component_name}"
            _show_content(label, new_content); input("\n按回车...")
        elif choice == "0":
            decision = "cancel"; break

    state.pop("edit_feedback", None)
    if decision == "cancel":
        return state, "back"
    if decision is None:  # 20次循环超限
        print(f"  ⚠ 对比超时，自动保留原版")
        return state, "back"
    return state, "done"


def _run_review_flow(project_dir, state, llm, review_type, component_key,
                     component_name, agent_import, chapter_index=None,
                     pause_at_end=True):
    """
    审查 → 展示结果 → 用户选择处理方式 → 可选重新审查 → 返回
    支持反复审查：修改后可立即再次审查修改后的内容。
    返回 (state, last_action)
      last_action ∈ {"keep", "modified", "back", None}
    """
    from agents.review_agent import run_review_agent

    # ── 1. 前置校验 ──
    if execution_lock.is_executing:
        print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
        if pause_at_end: input("\n按回车返回...")
        return state, None

    _clear_review_state(state)
    old_content = ""
    if review_type == "chapter" and chapter_index is not None:
        for ch in state.get("chapters", []):
            if ch.get("index") == chapter_index:
                old_content = ch.get("content", ""); break
        if not old_content:
            print(f"\n  ❌ 第{chapter_index + 1}章尚未生成，无法审查")
            if pause_at_end: input("\n按回车返回...")
            return state, None
    elif component_key:
        old_content = state.get(component_key, "")
        if not old_content:
            print(f"\n  ❌ {component_name}尚未生成，无法审查")
            if pause_at_end: input("\n按回车返回...")
            return state, None

    # ── 2. 审查循环：支持修改后再次审查 ──
    last_action = None
    review_round = 0
    MAX_REVIEW_ROUNDS = 10

    while review_round < MAX_REVIEW_ROUNDS:
        review_round += 1
        _clear_review_state(state)

        # 刷新 old_content（可能在上轮被修改过）
        if review_type == "chapter" and chapter_index is not None:
            for ch in state.get("chapters", []):
                if ch.get("index") == chapter_index:
                    old_content = ch.get("content", ""); break
        elif component_key:
            old_content = state.get(component_key, "")

        _print_header(f"审查 {component_name}" +
                      (f" (第{review_round}轮)" if review_round > 1 else ""))
        if review_round > 1:
            print(f"\n  🔄 正在重新审查修改后的{component_name}...\n")
        else:
            print(f"\n  正在调用审查 Agent... (Ctrl+C 可中断)\n")

        try:
            reset_interrupted()
            temp_state = dict(state)
            if chapter_index is not None:
                temp_state["chapter_index"] = chapter_index

            result = run_review_agent(temp_state, llm, review_type, chapter_index)

            if is_interrupted():
                reset_interrupted()
                if pause_at_end: input("\n按回车返回...")
                return state, last_action

            # ── 3. 存储 + 展示结果 ──
            state.update({
                "review_passed": result.get("review_passed"),
                "review_avg_score": result.get("review_avg_score"),
                "review_scores": result.get("review_scores", {}),
                "review_comment": result.get("review_comment", ""),
                "review_feedback": result.get("review_feedback", ""),
                "review_suggestions": result.get("review_suggestions", []),
            })

            title = f"审查结果 — {component_name}"
            if chapter_index is not None:
                title = f"审查结果 — 第{chapter_index + 1}章"
            if review_round > 1:
                title += f" (第{review_round}轮)"
            try:
                _display_review_result(state, title)
            except Exception:
                print(f"\n  ⚠ 审查结果展示异常，但你可根据上方日志判断质量")
                import traceback; traceback.print_exc()

            # ── 4. 建议可选：用户自由勾选要应用的改进意见 ──
            suggestions = state.get("review_suggestions", [])
            action = _post_review_interactive(
                state, suggestions, component_name,
                project_dir, llm, component_key or "chapter",
                agent_import, old_content, chapter_index)

            if action == "modified":
                last_action = "modified"
                # 修改完成 → 询问是否再次审查
                print(f"\n  {'─' * 45}")
                print(f"  ✅ 修改已应用。是否重新审查修改后的内容？")
                print(f"  Y — 重新审查    回车 — 完成，返回")
                print(f"  {'─' * 45}")
                again = input("  👉 请选择: ").strip().upper()
                if again == "Y":
                    continue  # 回到循环开头，重新审查
                else:
                    break  # 退出循环
            elif action == "back":
                last_action = last_action or "back"
                break  # 用户选了返回
            else:
                # "keep" — 未做修改，直接结束
                last_action = last_action or action
                break

        except KeyboardInterrupt:
            print(f"\n⏸ 审查已中断")
            reset_interrupted()
            _clear_review_state(state)
            break
        except Exception as e:
            print(f"\n  ❌ 错误: {e}")
            import traceback; traceback.print_exc()
            _clear_review_state(state)
            break

    if review_round >= MAX_REVIEW_ROUNDS:
        print(f"\n  ⚠ 审查轮次已达上限 ({MAX_REVIEW_ROUNDS})，自动退出")

    if pause_at_end:
        input("\n按回车返回...")
    return state, last_action


def review_component_menu(project_dir, state, llm):
    """R — 审查组件菜单"""
    _print_header("审查组件")
    print(f"\n  选择要审查的组件:")
    print(f"  {'─' * 45}")
    for key, (_, _, name, _) in REVIEW_COMPONENTS.items():
        print(f"  {key} — {name}")
    print(f"  0 — 返回")
    print(f"  {'─' * 45}")

    choice = input("\n  👉 请选择: ").strip()
    if choice == "0":
        return state

    if choice == "5":
        state, _ = review_single_chapter_menu(project_dir, state, llm)
        return state

    if choice == "3":
        # 细纲 → 按卷审查
        state = review_detailed_outline_volume_menu(project_dir, state, llm)
        return state

    cfg = REVIEW_COMPONENTS.get(choice)
    if not cfg:
        print("  无效选择")
        input("\n按回车返回...")
        return state

    review_type, component_key, component_name, agent_import = cfg
    state, _ = _run_review_flow(project_dir, state, llm, review_type, component_key,
                                 component_name, agent_import)
    return state


def review_single_chapter_menu(project_dir, state, llm, chapter_index=None,
                               pause_at_end=True):
    """9 — 审查单章正文"""
    from outline_parser import parse_chapter_plan

    if chapter_index is None:
        _print_header("审查章节正文")
        volume_outline = state.get("volume_outline", "")
        detailed_outline = state.get("detailed_outline", "")
        chapter_plan = parse_chapter_plan(volume_outline, detailed_outline,
                                          state.get("chapter_count", 5))
        chapter_count = len(chapter_plan)
        chapters = state.get("chapters", [])
        existing = {c["index"] for c in chapters}

        print(f"\n  已有章节 ({len(existing)}/{chapter_count}):")
        for p in chapter_plan:
            idx = p["index"]
            tag = "✓" if idx in existing else "○"
            ch = next((c for c in chapters if c["index"] == idx), None)
            title = ch.get("title", p.get("title_hint", "")) if ch else p.get("title_hint", "")
            print(f"    {tag} 第{idx + 1}章 {title}")

        print(f"\n  0 — 返回")
        try:
            num = input("\n  输入要审查的章节号: ").strip()
            if num == "0":
                return state
            chapter_index = int(num) - 1
            if not (0 <= chapter_index < chapter_count):
                print(f"  无效章节号 (1-{chapter_count})")
                input("\n按回车返回...")
                return state
        except ValueError:
            print("  无效输入")
            input("\n按回车返回...")
            return state

    cfg = REVIEW_COMPONENTS["5"]
    review_type, component_key, component_name, agent_import = cfg
    state, action = _run_review_flow(
        project_dir, state, llm, review_type, component_key,
        component_name, agent_import, chapter_index, pause_at_end=pause_at_end)
    return state, action



def _clear():
    os.system("cls" if os.name == "nt" else "clear")

def _print_header(title: str):
    _clear()
    print("=" * 55)
    print(f"  {title}")
    print("=" * 55)

def _show_content(title: str, content: str, max_lines: int = 0):
    """显示内容。max_lines=0 表示全部显示"""
    print(f"\n{'─' * 50}")
    print(f"  {title}  ({len(content)} 字)")
    print(f"{'─' * 50}")
    lines = content.split("\n")
    if max_lines > 0 and len(lines) > max_lines:
        for line in lines[:max_lines]:
            print(line)
        print(f"... [共 {len(lines)} 行，显示前 {max_lines} 行]")
    else:
        for line in lines:
            print(line)


def _input_multiline(prompt: str = "请输入（空行结束）: ") -> str:
    print(prompt)
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    return "\n".join(lines)


# ============================================================
# 通用编辑模式
# ============================================================

def edit_mode(project_dir, state, component_key, component_name, agent_fn, llm):
    """通用编辑: Agent生成 → 新旧对比 → 用户选择"""
    _print_header(f"编辑 {component_name}")
    old_content = state.get(component_key, "")

    if execution_lock.is_executing:
        print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
        input("\n按回车返回...")
        return state

    print(f"\n当前{component_name}: {'有内容 ' + str(len(old_content)) + ' 字' if old_content else '（空）'}")
    print("\n正在调用 Agent 生成新的{}... (Ctrl+C 可中断)\n".format(component_name))

    try:
        result = agent_fn(state, llm)
        if is_interrupted():
            print(f"\n⏸ {component_name}生成已中断，保留原有内容。")
            reset_interrupted()
            input("\n按回车返回...")
            return state

        new_content = result.get(component_key, "")
        if not new_content:
            for k, v in result.items():
                if isinstance(v, str) and len(v) > 50 and k != "current_step":
                    new_content = v; break

        if not new_content:
            print(f"\n[错误] Agent 未能生成新的{component_name}")
            input("\n按回车返回...")
            return state

        if not old_content:
            # 首次生成：保存/编辑/放弃 (单次选择)
            print(f"\n生成完成（{len(new_content)} 字）。")
            print(f"{'─' * 45}")
            print(f"  Y — 保存    E — 手动编辑后保存    N — 放弃")
            confirm = input(f"\n  👉 选择: ").strip().lower()
            if confirm == "n":
                print(f"✗ 已放弃。")
            elif confirm == "e":
                edited = _input_multiline("请输入修改后的内容（空行结束）: ")
                if edited.strip():
                    save_component(project_dir, component_key, edited)
                    state[component_key] = edited
                    print(f"✓ 已保存修改。")
                else:
                    save_component(project_dir, component_key, new_content)
                    state[component_key] = new_content
                    print(f"✓ 已保存。")
            else:
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
                print(f"✓ 已保存。")
            input("\n按回车返回...")
            return state

        # 旧内容存在 → 新旧对比 (有上限循环)
        for _ in range(20):
            _print_header(f"{component_name} — 新旧对比")
            print(f"\n[旧版] {len(old_content)} 字  |  [新版] {len(new_content)} 字")
            print(f"{'─' * 50}")
            print("  1 — 保留新版          2 — 保留旧版")
            print("  3 — 查看旧版          4 — 查看新版")
            print("  5 — 手动编辑           0 — 返回")
            c = input("\n  👉 请选择: ").strip()
            if c == "1":
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
                print(f"✓ 已保存新版"); break
            elif c == "2":
                print(f"✓ 保留旧版"); break
            elif c == "3":
                _show_content(f"旧版 {component_name}", old_content); input("\n按回车...")
            elif c == "4":
                _show_content(f"新版 {component_name}", new_content); input("\n按回车...")
            elif c == "5":
                print(f"\n当前新版{component_name}:")
                print(new_content)
                edited = _input_multiline("\n请输入修改后的内容（空行结束）: ")
                if edited.strip():
                    save_component(project_dir, component_key, edited)
                    state[component_key] = edited
                    print(f"✓ 已保存修改后的{component_name}")
                else:
                    save_component(project_dir, component_key, new_content)
                    state[component_key] = new_content
                break
            elif c == "0":
                return state
        else:
            # 20次循环超限，自动保留旧版
            print(f"\n  ⚠ 对比超时，自动保留旧版")
        input("\n按回车返回..."); return state
    except KeyboardInterrupt:
        print(f"\n⏸ 已中断，保留原有内容。"); reset_interrupted()
        input("\n按回车返回..."); return state
    except Exception as e:
        print(f"\n[错误] {e}"); import traceback; traceback.print_exc()
        input("\n按回车返回..."); return state


# ============================================================
# 人物编辑模式（特殊：生成多个卡片，保存到人物卡/文件夹）
# ============================================================

def edit_characters(project_dir, state, llm):
    """人物Agent: 生成人物卡片，每个单独保存"""
    from agents.character_agent import run_character_agent

    _print_header("编辑 人物卡片")
    old_cards = state.get("character_cards", [])
    print(f"\n当前人物: {len(old_cards)} 个 {' '.join(c.get('name','') for c in old_cards)}")
    print("\n正在调用 Character Agent... (Ctrl+C 可中断)\n")

    try:
        result = run_character_agent(state, llm)
        if is_interrupted():
            print("\n⏸ 人物生成已中断。"); reset_interrupted()
            input("\n按回车返回..."); return state

        new_cards = result.get("character_cards", [])
        if not new_cards:
            print("\n[错误] 未能生成人物卡片")
            input("\n按回车返回..."); return state

        # 预览
        print(f"\n生成 {len(new_cards)} 个人物:")
        for c in new_cards:
            print(f"  {c.get('identity','')}_{c.get('name','')} — {len(c.get('content',''))} 字")

        if not old_cards:
            c = input("\n保存？[Y/n] ").strip().lower()
            if c != "n":
                save_character_cards(project_dir, new_cards)
                state["character_cards"] = new_cards
                print("✓ 已保存所有人物卡片")
        else:
            print(f"\n[旧] {len(old_cards)}个 | [新] {len(new_cards)}个")
            c = input("1保留新版 / 2保留旧版 / 0返回: ").strip()
            if c == "1":
                save_character_cards(project_dir, new_cards)
                state["character_cards"] = new_cards
                print("✓ 已更新人物卡片")
            elif c == "2":
                print("✓ 保留旧版")

        input("\n按回车返回..."); return state
    except KeyboardInterrupt:
        print("\n⏸ 已中断"); reset_interrupted()
        input("\n按回车返回..."); return state
    except Exception as e:
        print(f"\n[错误] {e}"); import traceback; traceback.print_exc()
        input("\n按回车返回..."); return state


# ============================================================
# 新增人物卡片
# ============================================================

def add_character_menu(project_dir, state, llm):
    """A — 根据用户描述新增单个人物卡"""
    from agents.character_agent import run_add_character_agent

    _print_header("新增人物卡片")
    cards = state.get("character_cards", [])
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")

    if not world_setting and not outline:
        print("\n  ⚠ 建议先生成世界观和大纲，以确保新角色与设定一致")
        if input("\n  继续？[Y/n] ").strip().lower() == "n":
            return state

    print(f"\n  已有角色 ({len(cards)} 人):")
    if cards:
        for c in cards:
            print(f"    {c.get('identity','')}_{c.get('name','')}")
    else:
        print(f"    （暂无）")
    print(f"\n  {'─' * 45}")
    print(f"  请输入新角色的描述，含身份、姓名和大致设定：")
    print(f"  格式示例: 反派_暗影剑客，铁墓城刺客组织成员，曾与主角...")
    print(f"  （空行结束，Ctrl+C 取消）")
    print(f"  {'─' * 45}")

    user_input = _input_multiline("  ")
    if not user_input.strip():
        print(f"  ⚠ 未输入描述，已取消")
        return state

    if execution_lock.is_executing:
        print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
        input("\n按回车返回...")
        return state

    print(f"\n  🔄 正在生成新角色... (Ctrl+C 可中断)\n")
    try:
        result = run_add_character_agent(state, llm, user_input)

        if is_interrupted():
            print(f"\n⏸ 已中断"); reset_interrupted()
            input("\n按回车返回..."); return state

        new_cards = result.get("character_cards", [])
        if not new_cards:
            print(f"\n  ❌ 未能生成角色")
            input("\n按回车返回..."); return state

        new_char = new_cards[0]
        print(f"\n  ✓ 生成完成:")
        print(f"    {new_char['identity']}_{new_char['name']}")
        print(f"    {len(new_char.get('content',''))} 字")
        print(f"\n  {'─' * 45}")
        _show_content(f"预览: {new_char['identity']}_{new_char['name']}",
                      new_char.get("content", ""))

        print(f"\n  {'─' * 45}")
        print(f"  Y — 保存到人物卡     N — 放弃")
        print(f"  E — 手动编辑后保存   V — 重新查看")
        choice = input(f"\n  👉 选择: ").strip().lower()

        if choice == "e":
            print(f"\n  请在下方编辑人物卡 Markdown（空行结束）:")
            print(f"  {'─' * 45}")
            print(new_char.get("content", ""))
            print(f"  {'─' * 45}")
            edited = _input_multiline("  ")
            if edited.strip():
                # 保持 ## heading 一致
                header = f"## {new_char['identity']}_{new_char['name']}"
                if not edited.strip().startswith('## '):
                    edited = f"{header}\n{edited}"
                new_char["content"] = edited.strip()
                print(f"  ✓ 已保存编辑")
            else:
                print(f"  未输入内容，保留原版")

        if choice != "n":
            # 添加到已有角色列表
            existing = list(cards)
            existing.append(new_char)
            state["character_cards"] = existing
            save_character_cards(project_dir, existing)
            print(f"  ✓ 已保存 {new_char['identity']}_{new_char['name']}")
            print(f"  当前角色: {len(existing)} 人")

        if choice == "v":
            _show_content(f"预览: {new_char['identity']}_{new_char['name']}",
                         new_char.get("content", ""))
        input("\n按回车返回..."); return state

    except KeyboardInterrupt:
        print(f"\n⏸ 已中断"); reset_interrupted()
        input("\n按回车返回..."); return state
    except Exception as e:
        print(f"\n[错误] {e}"); import traceback; traceback.print_exc()
        input("\n按回车返回..."); return state


# ============================================================
# 章节生成
# ============================================================

def generate_chapters_interactive(project_dir, state, llm):
    """章节生成 — 两层循环：for每章 × for菜单(≤20次)，简洁不卡住"""
    from agents.chapter_agent import run_chapter_agent
    from outline_parser import parse_chapter_plan

    _print_header("章节生成")

    # === 解析章纲 ===
    volume_outline = state.get("volume_outline", "")
    detailed_outline = state.get("detailed_outline", "")
    chapter_plan = parse_chapter_plan(volume_outline, detailed_outline,
                                       state.get("chapter_count", 5))
    state["chapter_plan"] = chapter_plan
    chapter_count = len(chapter_plan)
    state["chapter_count"] = chapter_count

    chapters = state.get("chapters", [])
    existing_indices = {c["index"] for c in chapters}

    vol_map = {}
    for p in chapter_plan:
        vn = p.get("volume", 1)
        if vn not in vol_map:
            vol_map[vn] = {"name": p.get("volume_name", f"卷{vn}"), "chapters": []}
        vol_map[vn]["chapters"].append(p["index"])

    # === 打印章纲概览 ===
    print(f"\n  章纲计划 ({chapter_count}章, {len(vol_map)}卷):")
    for vn in sorted(vol_map.keys()):
        vi = vol_map[vn]
        done = sum(1 for idx in vi["chapters"] if idx in existing_indices)
        print(f"    [{vi['name']}] ({done}/{len(vi['chapters'])})")
        for idx in vi["chapters"]:
            p = chapter_plan[idx]
            tag = "✓" if idx in existing_indices else "○"
            print(f"      {tag} 第{idx+1}章 {p.get('title_hint','')}")

    print(f"\n{'─' * 50}")
    print("  1 — 生成全部章节      2 — 仅生成缺失章节")
    print("  3 — 按卷生成          4 — 指定章节")
    print("  5 — 查看已有章节      0 — 返回")
    print(f"{'─' * 50}")

    choice = input("请选择 [0-5]: ").strip()
    if choice == "0": return state
    if choice == "5":
        for vn in sorted(vol_map.keys()):
            print(f"\n  [{vol_map[vn]['name']}]")
            for idx in vol_map[vn]["chapters"]:
                ch = next((c for c in chapters if c["index"] == idx), None)
                if ch:
                    print(f"    第{idx+1}章 {ch.get('title','')} — {len(ch.get('content',''))} 字")
                else:
                    print(f"    第{idx+1}章 — 未生成")
        input("\n按回车返回..."); return state

    to_generate = []
    if choice == "1":
        to_generate = list(range(chapter_count))
    elif choice == "2":
        to_generate = [i for i in range(chapter_count) if i not in existing_indices]
        if not to_generate:
            print("所有章节已生成完毕！"); input("\n按回车返回..."); return state
    elif choice == "3":
        print(f"\n  可选卷:")
        for vn in sorted(vol_map.keys()):
            vi = vol_map[vn]
            print(f"    {vn} — {vi['name']} ({len(vi['chapters'])}章)")
        try:
            vn = int(input("\n  选择卷号: ").strip())
            if vn in vol_map: to_generate = vol_map[vn]["chapters"]
            else: print(f"无效卷号"); input("\n按回车..."); return state
        except ValueError:
            print("无效"); input("\n按回车..."); return state
    elif choice == "4":
        try:
            idx = int(input("章节号（从1开始）: ").strip()) - 1
            if 0 <= idx < chapter_count: to_generate = [idx]
            else: print(f"应在 1-{chapter_count}"); input("\n按回车..."); return state
        except ValueError:
            print("无效"); input("\n按回车..."); return state
    if not to_generate: return state

    print(f"\n即将生成 {len(to_generate)} 章... (Ctrl+C 可中断)")

    # === 逐章生成 (外层循环) ===
    for idx in to_generate:
        if is_interrupted():
            print("\n⏸ 已中断，已完成部分已保存。"); reset_interrupted()
            input("\n按回车返回..."); return state

        print(f"\n{'─' * 50}\n  生成第 {idx+1}/{chapter_count} 章...")

        current_ch = None
        ch_title = ""
        ch_len = 0

        # ── 章节编辑循环 (有上限 gen_round ≤ 10) ──
        for gen_round in range(1, 11):
            try:
                if gen_round == 1:
                    state.pop("edit_feedback", None)

                temp_state = dict(state)
                temp_state["chapter_index"] = idx
                temp_state["chapter_count"] = chapter_count
                result = run_chapter_agent(temp_state, llm)
                new_chapters = result.get("chapters", [])

                current_ch = next((ch for ch in new_chapters if ch["index"] == idx), None)

                # 内容过短 → 自动重试
                if not current_ch or len(current_ch.get("content", "")) < 100:
                    short_len = len(current_ch.get("content", "")) if current_ch else 0
                    print(f"  ⚠ 生成内容过短({short_len}字)，自动重试...")
                    for retry in range(3):
                        temp_state = dict(state)
                        temp_state["chapter_index"] = idx
                        temp_state["chapter_count"] = chapter_count
                        result = run_chapter_agent(temp_state, llm)
                        for ch in result.get("chapters", []):
                            if ch["index"] == idx and len(ch.get("content", "")) >= 100:
                                current_ch = ch; break
                        if current_ch and len(current_ch.get("content", "")) >= 100:
                            break
                        print(f"    重试 {retry+1}/3...")
                    if not current_ch or len(current_ch.get("content", "")) < 100:
                        print(f"  ❌ 多次重试仍内容过短，跳过本章")
                        break

                # 保存到 state
                updated = [c for c in state.get("chapters", []) if c["index"] != idx]
                updated.append(current_ch)
                state["chapters"] = updated

                ch_title = current_ch.get("title", f"第{idx+1}章")
                ch_len = len(current_ch.get("content", ""))
                print(f"\n  📖 生成完成: 《{ch_title}》 {ch_len} 字")

                # ── 章节菜单 (内层循环, ≤20次) ──
                for menu_i in range(1, 21):
                    print(f"\n  {'─'*45}")
                    print(f"  📌 第{idx+1}章 «{ch_title}» {ch_len}字 | 第{gen_round}轮")
                    print(f"  {'─'*45}")
                    print(f"  1 — ✓ 满意，保存并继续下一章")
                    print(f"  2 — 🔍 审查本章")
                    print(f"  3 — ✏️ 输入修改意见后重写")
                    if gen_round > 1:
                        print(f"  4 — ↩ 撤销本轮修改，保留上一版")
                    print(f"  0 — ⏭ 跳过本章(不保存)")
                    c = input(f"\n  👉 请选择: ").strip()

                    if c == "1":
                        state.pop("edit_feedback", None)
                        _clear_review_state(state)
                        save_chapter(project_dir, idx, ch_title,
                                     current_ch.get("content", ""),
                                     current_ch.get("volume", 1))
                        print(f"  ✅ 第{idx+1}章已保存")
                        break  # 退出菜单循环

                    elif c == "2":
                        state, review_action = review_single_chapter_menu(
                            project_dir, state, llm, chapter_index=idx, pause_at_end=False)
                        if review_action == "modified":
                            for ch in state.get("chapters", []):
                                if ch.get("index") == idx:
                                    current_ch = ch
                                    ch_title = current_ch.get("title", ch_title)
                                    ch_len = len(current_ch.get("content", ""))
                                    break
                            print(f"\n  📖 修改后: 《{ch_title}» {ch_len} 字")
                        # 继续菜单循环（不退出）

                    elif c == "3":
                        print(f"  ✏️ 请输入修改意见 (空行结束):")
                        lines = []
                        while True:
                            line = input()
                            if line == "":
                                if lines: break
                            else:
                                lines.append(line)
                        fb = "\n".join(lines).strip()
                        if not fb:
                            print(f"  ⚠ 未输入意见，返回菜单")
                            continue
                        state["edit_feedback"] = fb
                        _clear_review_state(state)
                        break  # 退出菜单循环，触发生成循环重生成

                    elif c == "4" and gen_round > 1:
                        state.pop("edit_feedback", None)
                        _clear_review_state(state)
                        break  # 退出菜单循环，触发生成循环重生成

                    elif c == "0":
                        state.pop("edit_feedback", None)
                        _clear_review_state(state)
                        break  # 退出菜单循环

                    else:
                        print(f"  ⚠ 无效选择")
                else:
                    # menu_i 达到 20 → 自动保存
                    save_chapter(project_dir, idx, ch_title,
                                 current_ch.get("content", ""),
                                 current_ch.get("volume", 1))
                    print(f"  ⚠ 菜单迭代超限，自动保存")
                    break  # 退出生成循环

                # ── 根据菜单选择决定下一步 ──
                if c == "1":
                    break          # 保存 → 下一章
                elif c in ("0", "4"):
                    break          # 跳过/撤销 → 下一章
                elif c == "3":
                    continue        # 编辑反馈 → 重新生成
                # c == "2" (审查) 已通过 continue 在菜单循环内处理

            except KeyboardInterrupt:
                print(f"\n⏸ 第{idx+1}章已中断"); reset_interrupted()
                input("\n按回车返回..."); return state
            except Exception as e:
                print(f"\n  ❌ 异常: {e}")
                import traceback; traceback.print_exc()
                if current_ch:
                    try:
                        save_chapter(project_dir, idx, current_ch.get("title", ""),
                                     current_ch.get("content", ""),
                                     current_ch.get("volume", 1))
                    except: pass
                break

        else:
            # gen_round 达到 11 → 强制结束
            print(f"  ⚠ 重生成次数超限，保留当前版本")
            if current_ch:
                save_chapter(project_dir, idx, ch_title,
                             current_ch.get("content", ""),
                             current_ch.get("volume", 1))

    if not is_interrupted():
        print(f"\n章节生成完成！")
    input("\n按回车返回..."); return state


# ============================================================
# 事件记忆生成
# ============================================================

def _generate_event_memory(project_dir, state, llm):
    """根据世界观+大纲+细纲+卷纲生成事件记忆"""
    from langchain_core.messages import SystemMessage, HumanMessage
    from stream_utils import safe_stream_invoke
    from tools.schemas import BaseModel, Field

    class EventMemoryTool(BaseModel):
        thinking: str = Field(description="分析各卷事件脉络")
        event_memory: str = Field(description="按卷分割的事件记忆。格式：\\n## 卷X：卷名\\n- 主要人物：XXX\\n- 事件：略写...")

    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    detailed_outline = state.get("detailed_outline", "")
    volume_outline = state.get("volume_outline", "")

    if not detailed_outline:
        print("\n请先生成细纲！")
        return state

    _print_header("生成事件记忆")

    system = SystemMessage(content=f"""你是小说策划编辑。根据以下文档生成 **事件记忆**。

要求：
1. 按卷分割，每卷列出该卷所有主要事件
2. 每条格式: 主要人物：XXX / 事件：一句话概括
3. 按时间顺序排列，确保前后事件连贯
4. 语言精炼，每条事件不超过一行

参考：
【世界观】{world_setting[:500]}
【大纲】{outline[:800]}
【卷纲】{volume_outline[:1000]}
【细纲】{detailed_outline[:2000]}""")

    print("\n正在生成事件记忆...")
    result, ok = safe_stream_invoke(llm, EventMemoryTool,
                                     [system, HumanMessage(content="请生成事件记忆。")],
                                     "📋 生成事件记忆...",
                                     fallback_key="event_memory")
    if ok:
        content = result.event_memory
    else:
        content = str(result)

    save_component(project_dir, "event_memory", content)
    state["event_memory"] = content
    print(f"\n✓ 事件记忆已生成 ({len(content)} 字) → 事件记忆.md")
    return state


# ============================================================
# 按卷细纲编辑 / 审查
# ============================================================

def _get_volume_count(state: dict) -> int:
    """从卷纲解析卷数"""
    from outline_parser import parse_volume_count
    return parse_volume_count(state.get("volume_outline", ""))


def edit_detailed_outline_menu(project_dir, state, llm):
    """5 — 按卷编辑细纲：列出所有卷，选择某卷生成/重生成/查看"""
    from agents.detailed_outline_agent import run_detailed_outline_agent
    from project_manager import save_detailed_outline, save_detailed_outlines

    total_vols = _get_volume_count(state)
    outlines = state.get("detailed_outlines", {})

    _print_header("按卷编辑细纲")
    print(f"\n  当前卷数: {total_vols}")
    for v in range(1, total_vols + 1):
        content = outlines.get(v, "")
        status = f"✓ {len(content)}字" if content else "○ 未生成"
        print(f"    {v} — 第{v}卷细纲  [{status}]")
    print(f"\n  {'─' * 45}")
    print(f"  A — 一键生成/重生成全部卷细纲")
    print(f"  1-{total_vols} — 编辑指定卷细纲")
    print(f"  V — 查看某卷细纲")
    print(f"  0 — 返回")
    print(f"  {'─' * 45}")

    choice = input("\n  👉 请选择: ").strip().upper()
    if choice == "0":
        return state
    if choice == "A":
        # 全量生成
        if execution_lock.is_executing:
            print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行")
            input("\n按回车返回..."); return state
        print(f"\n  🔄 正在生成全部 {total_vols} 卷细纲...\n")
        try:
            result = run_detailed_outline_agent(state, llm)
            outlines = result.get("detailed_outlines", {})
            state["detailed_outlines"] = outlines
            state["detailed_outline"] = result.get("detailed_outline", "")
            state["chapter_count"] = result.get("chapter_count", state.get("chapter_count", 5))
            save_detailed_outlines(project_dir, outlines)
            print(f"  ✓ 已保存 {len(outlines)} 卷细纲")
        except Exception as e:
            print(f"  ❌ 错误: {e}")
            import traceback; traceback.print_exc()
        input("\n按回车返回..."); return state

    if choice == "V":
        try:
            v = int(input("  查看第几卷: ").strip())
        except ValueError:
            print("  无效"); input("\n按回车返回..."); return state
        content = outlines.get(v, "")
        if content:
            _show_content(f"第{v}卷细纲", content)
        else:
            print(f"  第{v}卷细纲尚未生成")
        input("\n按回车返回..."); return state

    try:
        vol = int(choice)
    except ValueError:
        print("  无效选择"); input("\n按回车返回..."); return state

    if not (1 <= vol <= total_vols):
        print(f"  卷号应在 1-{total_vols} 之间")
        input("\n按回车返回..."); return state

    # ── 单卷编辑 ──
    old_content = outlines.get(vol, "")
    _print_header(f"编辑 第{vol}卷细纲")

    if execution_lock.is_executing:
        print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行")
        input("\n按回车返回..."); return state

    if old_content:
        print(f"\n  已有内容: {len(old_content)} 字")
        print(f"\n  1 — 查看现有细纲")
        print(f"  2 — 重新生成（覆盖）")
        print(f"  3 — 输入修改意见后修改")
        print(f"  0 — 返回")
        c = input("\n  👉 请选择: ").strip()
        if c == "0": return state
        if c == "1":
            _show_content(f"第{vol}卷细纲", old_content)
            input("\n按回车返回..."); return state
        if c == "2":
            # 清空该卷再生成
            if vol in outlines:
                del outlines[vol]
                state["detailed_outlines"] = outlines
        if c == "3":
            print(f"  ✏️ 请输入修改意见 (空行结束):")
            fb = _input_multiline("  ")
            if not fb.strip():
                print(f"  ⚠ 未输入意见，取消")
                input("\n按回车返回..."); return state
            state["edit_feedback"] = f"修改第{vol}卷细纲：\n{fb}"

    print(f"\n  🔄 正在生成第{vol}卷细纲...\n")
    try:
        result = run_detailed_outline_agent(state, llm)
        new_outlines = result.get("detailed_outlines", {})
        new_content = new_outlines.get(vol, "")
        if not new_content:
            print(f"  ❌ 生成失败，未获取到内容")
            state.pop("edit_feedback", None)
            input("\n按回车返回..."); return state

        # ── 对比 / 保存 ──
        _print_header(f"第{vol}卷细纲 — 生成完成")
        print(f"  {len(new_content)} 字")
        if old_content:
            for _ in range(20):
                print(f"\n  {'─' * 45}")
                print(f"  1 — 保存新版    2 — 保留旧版")
                print(f"  3 — 查看新版    4 — 查看旧版")
                print(f"  0 — 返回")
                c2 = input("\n  👉 请选择: ").strip()
                if c2 == "1":
                    outlines[vol] = new_content
                    state["detailed_outlines"] = outlines
                    state["detailed_outline"] = result.get("detailed_outline", "")
                    state["chapter_count"] = result.get("chapter_count", state.get("chapter_count", 5))
                    save_detailed_outline(project_dir, vol, new_content)
                    print(f"  ✓ 已保存第{vol}卷细纲"); break
                elif c2 == "2":
                    print(f"  ✓ 保留旧版"); break
                elif c2 == "3":
                    _show_content(f"第{vol}卷细纲（新版）", new_content); input("\n按回车...")
                elif c2 == "4":
                    _show_content(f"第{vol}卷细纲（旧版）", old_content); input("\n按回车...")
                elif c2 == "0":
                    break
        else:
            # 首次生成
            print(f"\n  Y — 保存    V — 查看    N — 放弃")
            c2 = input("\n  👉 选择: ").strip().lower()
            if c2 == "n":
                print(f"  ✗ 已放弃")
            else:
                if c2 == "v":
                    _show_content(f"第{vol}卷细纲", new_content)
                outlines[vol] = new_content
                state["detailed_outlines"] = outlines
                state["detailed_outline"] = result.get("detailed_outline", "")
                state["chapter_count"] = result.get("chapter_count", state.get("chapter_count", 5))
                save_detailed_outline(project_dir, vol, new_content)
                print(f"  ✓ 已保存第{vol}卷细纲")
    except KeyboardInterrupt:
        print(f"\n⏸ 已中断"); reset_interrupted()
    except Exception as e:
        print(f"\n  ❌ 错误: {e}")
        import traceback; traceback.print_exc()
    state.pop("edit_feedback", None)
    input("\n按回车返回..."); return state


def review_detailed_outline_volume_menu(project_dir, state, llm):
    """按卷审查细纲"""
    from project_manager import save_detailed_outline

    total_vols = _get_volume_count(state)
    outlines = state.get("detailed_outlines", {})

    _print_header("审查 细纲（按卷）")
    print(f"\n  当前卷数: {total_vols}")
    for v in range(1, total_vols + 1):
        content = outlines.get(v, "")
        status = f"✓ {len(content)}字" if content else "○ 未生成"
        print(f"    {v} — 第{v}卷细纲  [{status}]")
    print(f"\n  0 — 返回")
    print(f"  {'─' * 45}")

    try:
        vol = int(input("\n  👉 选择要审查的卷号: ").strip())
    except ValueError:
        print("  无效"); input("\n按回车返回..."); return state

    if vol == 0:
        return state
    if not (1 <= vol <= total_vols):
        print(f"  卷号应在 1-{total_vols} 之间")
        input("\n按回车返回..."); return state

    vol_content = outlines.get(vol, "")
    if not vol_content:
        print(f"  ❌ 第{vol}卷细纲尚未生成")
        input("\n按回车返回..."); return state

    # 将单卷内容注入 state 供审查
    from agents.review_agent import run_review_agent
    state["detailed_outline"] = vol_content

    cfg = REVIEW_COMPONENTS["3"]
    review_type, component_key, component_name, agent_import = cfg

    state, action = _run_review_flow(
        project_dir, state, llm, review_type, component_key,
        f"第{vol}卷细纲", agent_import)
    # action: "keep" | "modified" | "back"

    # 如果修改了，回存到 volumes dict
    if action == "modified":
        new_content = state.get("detailed_outline", "")
        if new_content and new_content != vol_content:
            outlines[vol] = new_content
            state["detailed_outlines"] = outlines
            save_detailed_outline(project_dir, vol, new_content)
            # 重建拼接版
            parts = []
            for v in sorted(outlines.keys()):
                parts.append(f"## 第{v}卷细纲\n\n{outlines[v]}")
            state["detailed_outline"] = "\n\n".join(parts)

    return state


# ============================================================
# 项目菜单
# ============================================================

def project_menu(project_dir: str, project_name: str):
    llm = create_llm()
    init_logger("")
    state = load_project(project_dir)
    if not state.get("user_story"): state["user_story"] = project_name

    while True:
        _print_header(f"项目: 《{project_name}》")
        cards = state.get("character_cards", [])
        status = {
            "世界观": "✓" if state.get("world_setting") else "○",
            "大纲": "✓" if state.get("outline") else "○",
            "人物": f"{len(cards)}人" if cards else "○",
            "卷纲": "✓" if state.get("volume_outline") else "○",
            "细纲": "✓" if state.get("detailed_outline") else "○",
            "章节": f"{len(state.get('chapters', []))}章",
            "事件记忆": "✓" if state.get("event_memory") else "○",
        }
        print(f"\n  状态: {' | '.join(f'{k}:{v}' for k,v in status.items())}")
        print(f"\n{'─' * 50}")
        print("  依赖链: 世界观/大纲 → 人物 → 卷纲 → 细纲 → 事件记忆 → 正文")
        print(f"{'─' * 50}")
        print("  1 — 世界观编辑    (← user_story)")
        print("  2 — 大纲编辑      (← user_story + 世界观)")
        print("  3 — 人物编辑      (← 世界观 + 大纲)      A — 新增人物卡")
        print("  4 — 卷纲编辑      (← 世界观 + 大纲 + 人物)")
        print("  5 — 细纲编辑      (← 世界观 + 人物 + 卷纲)")
        print("  6 — 章节生成      (← 细纲 + 人物 + 世界观 + 大纲 + 事件记忆)")
        print(f"{'─' * 50}")
        print("  7 — 一键全流程 (1→2→3→4→5→6)")
        print("  8 — 查看正文")
        print("  9 — 审查章节正文")
        print("  R — 审查组件 (世界观/大纲/细纲/章纲/正文)")
        print("  E — 生成事件记忆")
        print("  S — 保存所有内容       0 — 返回主菜单")
        print(f"{'─' * 50}")

        choice = input("\n请选择: ").strip().upper()
        if choice == "0": return

        elif choice == "1":
            from agents.worldbuilding_agent import run_worldbuilding_agent
            state = edit_mode(project_dir, state, "world_setting", "世界观",
                              lambda s, l: run_worldbuilding_agent(s, l), llm)

        elif choice == "2":
            from agents.outline_agent import run_outline_agent
            state = edit_mode(project_dir, state, "outline", "大纲",
                              lambda s, l: run_outline_agent(s, l), llm)

        elif choice == "3":
            state = edit_characters(project_dir, state, llm)

        elif choice == "A":
            state = add_character_menu(project_dir, state, llm)

        elif choice == "4":
            from agents.volume_outline_agent import run_volume_outline_agent
            state = edit_mode(project_dir, state, "volume_outline", "卷纲",
                              lambda s, l: run_volume_outline_agent(s, l), llm)

        elif choice == "5":
            state = edit_detailed_outline_menu(project_dir, state, llm)

        elif choice == "6":
            state = generate_chapters_interactive(project_dir, state, llm)

        elif choice == "9":
            state, _ = review_single_chapter_menu(project_dir, state, llm)

        elif choice == "R":
            state = review_component_menu(project_dir, state, llm)

        elif choice == "7":
            if execution_lock.is_executing:
                print(f"\n  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
                input("\n按回车返回...")
                continue
            print("\n开始全流程生成... (Ctrl+C 可中断)\n")
            reset_interrupted()
            from agents.worldbuilding_agent import run_worldbuilding_agent
            from agents.outline_agent import run_outline_agent
            from agents.character_agent import run_character_agent
            from agents.volume_outline_agent import run_volume_outline_agent
            from agents.detailed_outline_agent import run_detailed_outline_agent

            steps = [
                ("世界观", run_worldbuilding_agent, ["world_setting"]),
                ("大纲",   run_outline_agent,       ["outline"]),
                ("人物",   run_character_agent,      ["character_cards"]),
                ("卷纲",   run_volume_outline_agent, ["volume_outline"]),
                ("细纲",   run_detailed_outline_agent, ["detailed_outline", "chapter_count"]),
            ]
            for name, agent_fn, keys in steps:
                if check_interrupt(name): break
                print(f"  [{name}] 生成中...")
                try:
                    r = agent_fn(state, llm)
                    for k in keys:
                        if k in r and r[k]:
                            state[k] = r[k]
                            if k == "character_cards":
                                save_character_cards(project_dir, r[k])
                            elif k in ("world_setting", "outline", "volume_outline", "detailed_outline"):
                                save_component(project_dir, k, r[k])
                    print(f"  ✓ {name} 完成")
                except KeyboardInterrupt:
                    print(f"  ⏸ {name} 已中断，已完成步骤已保存。"); reset_interrupted(); break
                except Exception as e:
                    print(f"  ✗ {name} 失败: {e}")

            # 章节生成 (事件记忆不再强制，可选通过菜单 E 手动生成)
            if not is_interrupted():
                state = generate_chapters_interactive(project_dir, state, llm)
            else:
                reset_interrupted()
            print("\n流程结束（已完成部分已保存）。")
            input("\n按回车返回...")

        elif choice == "8":
            _print_header(f"《{project_name}》— 正文")
            chapters = state.get("chapters", [])
            sorted_chs = sorted(chapters, key=lambda c: c["index"])
            if not sorted_chs:
                print("\n（暂无章节）"); input("\n按回车返回...")
            else:
                print(f"\n共 {len(sorted_chs)} 章:")
                for i, ch in enumerate(sorted_chs, 1):
                    print(f"  {i}. 第{ch['index']+1}章 {ch.get('title','')} — {len(ch.get('content',''))} 字 (卷{ch.get('volume',1)})")
                print(f"\n{'─' * 50}")
                print("  数字→记事本打开 / A→全部打开 / W→正文文件夹 / 0→返回")
                c = input("\n请选择: ").strip().upper()
                body_dir = os.path.join(project_dir, "正文")
                if c == "0": pass
                elif c == "A":
                    for ch in sorted_chs:
                        vol = ch.get("volume", 1)
                        fname = f"第{ch['index']+1:02d}章 {ch.get('title','')[:30]}.txt"
                        vol_dir = os.path.join(body_dir, f"卷{vol}")
                        fpath = os.path.join(vol_dir, fname) if os.path.exists(vol_dir) else os.path.join(body_dir, fname)
                        if os.path.exists(fpath):
                            os.startfile(fpath) if os.name == "nt" else os.system(f"open '{fpath}'")
                    input("\n按回车返回...")
                elif c == "W":
                    os.startfile(body_dir) if os.name == "nt" else os.system(f"open '{body_dir}'")
                    input("\n按回车返回...")
                elif c.isdigit() and 1 <= int(c) <= len(sorted_chs):
                    ch = sorted_chs[int(c)-1]
                    vol = ch.get("volume", 1)
                    fname = f"第{ch['index']+1:02d}章 {ch.get('title','')[:30]}.txt"
                    vol_dir = os.path.join(body_dir, f"卷{vol}")
                    fpath = os.path.join(vol_dir, fname) if os.path.exists(vol_dir) else os.path.join(body_dir, fname)
                    if os.path.exists(fpath):
                        os.startfile(fpath) if os.name == "nt" else os.system(f"open '{fpath}'")
                    else:
                        # 搜索
                        found = False
                        for root, dirs, files in os.walk(body_dir):
                            for ff in files:
                                if f"第{ch['index']+1:02d}章" in ff:
                                    os.startfile(os.path.join(root, ff)) if os.name == "nt" else None
                                    found = True; break
                            if found: break
                        if not found: print(f"  文件未找到")
                    input("\n按回车返回...")
                else: print("无效"); input("\n按回车...")

        elif choice == "E":
            state = _generate_event_memory(project_dir, state, llm)
            input("\n按回车返回...")

        elif choice == "S":
            save_all(state)
            print("✓ 所有内容已保存")
            input("\n按回车返回...")

        else:
            print("无效选择")


# ============================================================
# 主菜单
# ============================================================

def main_menu():
    while True:
        _print_header("小说生成 Agent")
        projects = list_projects()
        if projects:
            print(f"\n  已有项目 ({len(projects)} 个):")
            for i, (name, path, mtime) in enumerate(projects[:9], 1):
                from datetime import datetime
                t = datetime.fromtimestamp(mtime).strftime("%m-%d %H:%M")
                print(f"    {i}. 《{name}》 ({t})")
        else: print("\n  （暂无项目）")

        print(f"\n{'─' * 50}")
        print("  N — 新建项目")
        if projects: print("  1-9 — 打开项目")
        print("  B — 批处理 (读 input.txt)")
        print("  Q — 退出")

        choice = input("\n请选择: ").strip().upper()
        if choice == "Q": print("再见！"); sys.exit(0)

        elif choice == "N":
            _print_header("新建项目")
            story = input("故事描述（回车则读 input.txt）: ").strip()
            if not story:
                ip = os.path.join(os.path.dirname(__file__), "input.txt")
                if os.path.exists(ip):
                    with open(ip, "r", encoding="utf-8") as f: story = f.read().strip()
                if not story:
                    print("未找到故事描述"); input("\n按回车返回..."); continue

            name = extract_novel_name(story)
            print(f"\n项目名: 《{name}》")
            custom = input("确认(Q取消/回车确认/新名称): ").strip()
            if custom.upper() == "Q": print("已取消"); input("\n按回车..."); continue
            if custom: name = custom

            project_dir = create_project(name, story)
            print(f"✓ 已创建: {project_dir}")
            input("\n按回车进入项目...")
            project_menu(project_dir, name)

        elif choice == "B":
            _print_header("批处理生成")
            ip = os.path.join(os.path.dirname(__file__), "input.txt")
            if not os.path.exists(ip): print("未找到 input.txt！"); input("\n按回车..."); continue
            with open(ip, "r", encoding="utf-8") as f: story = f.read().strip()
            if not story: print("input.txt 为空！"); input("\n按回车..."); continue

            print(f"需求: {story[:80]}")
            print("\n开始全流程... (Ctrl+C 中断)\n")
            reset_interrupted()

            # 检查执行锁 — 防止同时运行多个批处理
            if execution_lock.is_executing:
                print(f"  ❌ 已有任务 [{execution_lock.current_task}] 正在执行，请等待完成。")
                input("\n按回车返回..."); continue

            from graph import build_novel_graph
            llm = create_llm(); graph = build_novel_graph(llm)
            config = {"configurable": {"thread_id": "batch"}, "recursion_limit": 300}

            try:
                init_logger(story)
                result = graph.invoke({}, config)
                od = result.get("output_dir", "")
                if is_interrupted():
                    print(f"\n⏸ 已中断，已保存至: {od}")
                    reset_interrupted()
                else:
                    print(f"\n✓ 批处理完成！输出: {od}")
            except KeyboardInterrupt:
                print("\n⏸ 已中断"); reset_interrupted()
            except Exception as e:
                print(f"\n✗ 错误: {e}"); import traceback; traceback.print_exc()
            input("\n按回车返回...")

        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(projects):
                name, path, _ = projects[idx]
                project_menu(path, name)
            else: print("无效编号"); input("\n按回车...")
        else: print("无效选择"); input("\n按回车...")
