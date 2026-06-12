"""
交互式菜单系统

依赖链:
  世界观 ← user_story
  大纲   ← user_story
  人物   ← 世界观 + 大纲
  卷纲   ← 世界观 + 大纲 + 人物 (≥2卷)
  细纲   ← 世界观 + 人物 + 卷纲
  正文   ← 细纲 + 人物 + 世界观 + 大纲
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


def _clear():
    os.system("cls" if os.name == "nt" else "clear")

def _print_header(title: str):
    _clear()
    print("=" * 55)
    print(f"  {title}")
    print("=" * 55)

def _show_content(title: str, content: str, max_lines: int = 25):
    print(f"\n{'─' * 50}")
    print(f"  {title}  ({len(content)} 字)")
    print(f"{'─' * 50}")
    lines = content.split("\n")
    for line in lines[:max_lines]:
        print(line)
    if len(lines) > max_lines:
        print(f"... [共 {len(lines)} 行，显示前 {max_lines} 行]")

def _parse_suggestions(feedback: str) -> list:
    """解析审查反馈中的编号建议，返回 [(序号, 内容), ...]"""
    import re
    items = re.findall(r'(\d+)[\.、）\)]\s*(.+?)(?=\n\d+[\.、）\)]|\n*$)', feedback, re.DOTALL)
    result = []
    for num, text in items:
        text = text.strip().replace('\n', ' ')
        if len(text) > 5:
            result.append((int(num), text))
    if not result:
        # 按行拆分
        lines = [l.strip() for l in feedback.split('\n') if l.strip() and len(l.strip()) > 10]
        result = [(i+1, l) for i, l in enumerate(lines[:8])]
    return result


def _select_suggestions(feedback: str) -> str:
    """让用户选择保留哪些建议，并可追加自己的意见"""
    items = _parse_suggestions(feedback)
    if not items:
        print(f"\n  未解析到编号建议，使用全文。")
        extra = input(f"  附加意见（回车跳过）: ").strip()
        return (feedback + "\n" + extra) if extra else feedback

    print(f"\n  📋 AI 建议列表 (优先级从高到低):")
    print(f"  {'─'*45}")
    for num, text in items:
        print(f"  [{num}] {text[:100]}")
    print(f"  {'─'*45}")
    print(f"  输入要保留的建议编号（如: 1,3,5 或 all 或 1-4）")
    print(f"  输入 0 清空所有，直接回车 = 保留全部")
    choice = input(f"  👉 选择: ").strip()

    selected = []
    if choice == "0":
        selected = []
    elif choice == "" or choice.lower() == "all":
        selected = [text for _, text in items]
    else:
        # 解析范围
        import re
        nums = set()
        for part in choice.split(','):
            part = part.strip()
            if '-' in part:
                a, b = part.split('-', 1)
                nums.update(range(int(a.strip()), int(b.strip()) + 1))
            elif part.isdigit():
                nums.add(int(part))
        selected = [text for num, text in items if num in nums]

    # 追加用户自己的意见
    print(f"\n  已选 {len(selected)} 条建议。")
    extra = input(f"  追加自己的意见（回车跳过）: ").strip()
    if extra:
        selected.append(f"（用户补充）{extra}")

    if not selected:
        print(f"  ⚠ 未选任何建议！")
        return ""

    result = "\n".join(f"{i+1}. {t}" for i, t in enumerate(selected))
    print(f"  ✓ 共 {len(selected)} 条建议将发送给 Agent")
    return result


def _input_multiline(prompt: str = "请输入（空行结束）: ") -> str:
    print(prompt)
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    return "\n".join(lines)


def _component_to_review_type(component_key: str) -> str:
    """组件键名 → 审查类型"""
    mapping = {
        "world_setting": "worldbuilding",
        "outline": "outline",
        "volume_outline": "volume_outline",
        "detailed_outline": "detailed_outline",
    }
    return mapping.get(component_key, "")


def _run_review_and_decide(project_dir, state, component_key, component_name, content, review_type, llm):
    """运行审查并让用户决定：保存/重写/放弃"""
    from agents.review_agent import run_review_agent

    print(f"\n  🔍 正在调用审查 Agent（{review_type}标准）...")
    temp_state = dict(state)
    temp_state[component_key] = content
    try:
        r = run_review_agent(temp_state, llm, review_type=review_type)
    except Exception as e:
        print(f"  ⚠ 审查失败: {e}")
        return

    scores = r.get("review_scores", {})
    avg = r.get("review_avg_score", 0)
    feedback = r.get("review_feedback", "")
    comment = r.get("review_comment", "")

    print(f"\n  {'='*50}")
    print(f"  🔍 {component_name} 审查结果")
    print(f"  {'='*50}")
    for key, val in scores.items():
        bar = "█" * max(val,1) + "░" * (10 - max(val,1))
        print(f"  {key:16s} [{bar}] {val}/10")
    print(f"  {'─'*50}")
    print(f"  平均分: {avg:.1f}  →  {'✓ 达标' if avg >= 8 else '✗ 需改进'}")
    if comment: print(f"  📝 {comment[:300]}")
    if feedback: print(f"  💡 {feedback[:400]}")

    while True:
        print(f"\n  审查后决定:")
        print(f"  1 — 保存（接受当前版本）")
        if feedback:
            print(f"  2 — 选择建议后重写")
        print(f"  3 — 自行输入修改意见后重写")
        print(f"  0 — 放弃（保留旧版）/ 返回")
        c = input(f"  👉 选择: ").strip()
        if c == "1":
            save_component(project_dir, component_key, content)
            state[component_key] = content
            print(f"  ✓ 已保存"); return
        elif c == "2" and feedback:
            selected = _select_suggestions(feedback)
            if selected:
                state["review_feedback"] = selected
                return  # 返回后由 edit_mode 触发重写
            continue  # 未选任何建议，回到菜单
        elif c == "3":
            note = input(f"  ✏️ 修改意见: ").strip()
            if note:
                state["review_feedback"] = note
                return
            print(f"  ⚠ 意见为空")
            continue
        elif c == "0":
            return
        else:
            print(f"  ⚠ 无效选择")


# ============================================================
# 通用编辑模式
# ============================================================

def edit_mode(project_dir, state, component_key, component_name, agent_fn, llm):
    """通用编辑: Agent生成 → 新旧对比 → 用户选择"""
    _print_header(f"编辑 {component_name}")
    old_content = state.get(component_key, "")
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

        review_type = _component_to_review_type(component_key)

        if not old_content:
            # 首次生成：保存/审查/放弃
            while True:
                print(f"\n生成完成（{len(new_content)} 字）。")
                print(f"{'─' * 45}")
                print(f"  Y — 保存")
                if review_type:
                    print(f"  R — 调用审查模式（{review_type}标准）")
                print(f"  E — 手动编辑后保存")
                print(f"  N — 放弃")
                confirm = input(f"\n  👉 选择: ").strip().lower()
                if confirm == "n":
                    print(f"✗ 已放弃。"); break
                elif confirm == "r" and review_type:
                    _run_review_and_decide(project_dir, state, component_key, component_name, new_content, review_type, llm)
                    if state.get("review_feedback"):
                        print(f"\n  🔄 正在根据审查建议重新生成...")
                        try:
                            result2 = agent_fn(state, llm)
                            v2 = result2.get(component_key, "")
                            if v2:
                                new_content = v2
                                state[component_key] = v2
                                print(f"  ✓ 重新生成完成（{len(v2)} 字）")
                                save_component(project_dir, component_key, v2)
                        except Exception as e:
                            print(f"  ⚠ 重写失败: {e}")
                        state.pop("review_feedback", None)
                    else:
                        break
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
                    break
                else:  # Y 默认
                    save_component(project_dir, component_key, new_content)
                    state[component_key] = new_content
                    print(f"✓ 已保存。"); break
            input("\n按回车返回...")
            return state

        # 旧内容存在 → 新旧对比 + 审查
        while True:
            _print_header(f"{component_name} — 新旧对比")
            print(f"\n[旧版] {len(old_content)} 字  |  [新版] {len(new_content)} 字")
            print(f"{'─' * 50}")
            print("  1 — 保留新版          2 — 保留旧版")
            print("  3 — 查看旧版          4 — 查看新版")
            if review_type:
                print(f"  R — 🔍 审查新版（{review_type}标准）")
            print("  5 — 手动编辑           0 — 返回")
            c = input("\n  👉 请选择: ").strip()
            if c == "1":
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
                print(f"✓ 已保存新版"); break
            elif c == "2": print(f"✓ 保留旧版"); break
            elif c == "3": _show_content(f"旧版 {component_name}", old_content); input("\n按回车...")
            elif c == "4": _show_content(f"新版 {component_name}", new_content); input("\n按回车...")
            elif c == "r" and review_type:
                _run_review_and_decide(project_dir, state, component_key, component_name, new_content, review_type, llm)
                if state.get("review_feedback"):
                    # 用户选了重写，回到Agent重新生成
                    state[component_key] = old_content  # 暂存旧版
                    print(f"\n  🔄 正在根据审查建议重新生成...")
                    try:
                        result2 = agent_fn(state, llm)
                        v2 = result2.get(component_key, "")
                        if v2:
                            new_content = v2
                            state[component_key] = v2
                            print(f"  ✓ 重新生成完成（{len(v2)} 字）")
                    except Exception as e:
                        print(f"  ⚠ 重写失败: {e}")
                    state.pop("review_feedback", None)
                else:
                    break
            elif c == "5":
                print(f"\n当前新版{component_name}:")
                print(new_content[:2000])
                edited = _input_multiline("\n请输入修改后的内容（空行结束）: ")
                if edited.strip():
                    save_component(project_dir, component_key, edited)
                    state[component_key] = edited
                    print(f"✓ 已保存修改后的{component_name}")
                else:
                    save_component(project_dir, component_key, new_content)
                    state[component_key] = new_content
                break
            elif c == "0": return state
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
# 章节生成
# ============================================================

def generate_chapters_interactive(project_dir, state, llm):
    from agents.chapter_agent import run_chapter_agent
    from outline_parser import parse_chapter_plan

    _print_header("章节生成")

    # === 解析章纲计划（权威来源） ===
    volume_outline = state.get("volume_outline", "")
    detailed_outline = state.get("detailed_outline", "")
    chapter_plan = parse_chapter_plan(volume_outline, detailed_outline,
                                       state.get("chapter_count", 5))
    state["chapter_plan"] = chapter_plan  # 存入state供agent使用
    chapter_count = len(chapter_plan)
    state["chapter_count"] = chapter_count  # 同步修正

    chapters = state.get("chapters", [])
    existing_indices = {c["index"] for c in chapters}

    # 统计卷信息
    vol_map = {}  # {vol_num: {"name": str, "chapters": [idx, ...]}}
    for p in chapter_plan:
        vn = p.get("volume", 1)
        if vn not in vol_map:
            vol_map[vn] = {"name": p.get("volume_name", f"卷{vn}"), "chapters": []}
        vol_map[vn]["chapters"].append(p["index"])

    # 打印章纲概览（按卷分组）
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
    print("  1 — 生成全部章节")
    print("  2 — 仅生成缺失章节")
    print("  3 — 按卷生成    (选卷号 → 生成该卷所有章节)")
    print("  4 — 指定章节    (输入章号 → 单章生成)")
    print("  5 — 查看已有章节")
    print("  0 — 返回")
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
        # 按卷生成
        print(f"\n  可选卷:")
        for vn in sorted(vol_map.keys()):
            vi = vol_map[vn]
            print(f"    {vn} — {vi['name']} ({len(vi['chapters'])}章)")
        try:
            vn = int(input("\n  选择卷号: ").strip())
            if vn in vol_map:
                to_generate = vol_map[vn]["chapters"]
            else:
                print(f"无效卷号"); input("\n按回车..."); return state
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
    from agents.review_agent import run_review_agent

    for idx in to_generate:
        if is_interrupted():
            print("\n⏸ 已中断，已完成部分已保存。"); reset_interrupted()
            input("\n按回车返回..."); return state

        print(f"\n{'─' * 50}\n  生成第 {idx+1}/{chapter_count} 章...")

        # 生成 + 审查 + 重写循环（最多5轮，第5轮自动保存）
        for review_round in range(5):
            if review_round >= 4:
                print(f"  ⚠ 已达最大重写轮次({review_round+1}/5)，本轮将自动保存")
            try:
                if review_round == 0:
                    state.pop("review_feedback", None)

                temp_state = dict(state)
                temp_state["chapter_index"] = idx
                temp_state["chapter_count"] = chapter_count
                result = run_chapter_agent(temp_state, llm)
                new_chapters = result.get("chapters", [])

                # 取当前章节内容
                current_ch = None
                for ch in new_chapters:
                    if ch["index"] == idx:
                        current_ch = ch; break

                if not current_ch or len(current_ch.get("content", "")) < 100:
                    print(f"  ⚠ 生成内容过短({len(current_ch.get('content','')) if current_ch else 0}字)，自动重试...")
                    # 不消耗 review_round，单独重试
                    for retry in range(3):
                        temp_state = dict(state)
                        temp_state["chapter_index"] = idx
                        temp_state["chapter_count"] = chapter_count
                        result = run_chapter_agent(temp_state, llm)
                        for ch in result.get("chapters", []):
                            if ch["index"] == idx and len(ch.get("content","")) >= 100:
                                current_ch = ch; break
                        if current_ch and len(current_ch.get("content","")) >= 100:
                            break
                        print(f"    重试 {retry+1}/3...")
                    if not current_ch or len(current_ch.get("content","")) < 100:
                        print(f"  ❌ 多次重试仍内容过短，跳过本章")
                        break  # 跳出 review_round 循环

                # 更新state
                old_chapters = state.get("chapters", [])
                updated = [c for c in old_chapters if c["index"] != idx]
                updated.append(current_ch)
                state["chapters"] = updated

                # 打印章节摘要
                ch_title = current_ch.get("title", f"第{idx+1}章")
                ch_len = len(current_ch.get("content", ""))
                print(f"\n  📖 生成完成: 《{ch_title}》 {ch_len} 字")
                print(f"  {'─'*45}")

                # === 用户快速决定 ===
                if review_round >= 4:
                    # 最后一轮：自动保存
                    save_chapter(project_dir, idx, ch_title, current_ch.get("content", ""),
                                 current_ch.get("volume", 1))
                    print(f"  ✅ 已达最大轮次，自动保存第{idx+1}章")
                    break

                menu_iters = 0
                while menu_iters < 20:  # 内层菜单循环，最多20次防死循环
                    menu_iters += 1
                    print(f"\n  {'─'*45}")
                    print(f"  📌 第{idx+1}章 «{ch_title}» {ch_len}字 | 第{review_round+1}/5轮")
                    print(f"  {'─'*45}")
                    print(f"  1 — ✓ 满意，保存并继续下一章")
                    print(f"  2 — 🔍 审查评分")
                    print(f"  3 — ✏️ 输入修改意见后重写")
                    if review_round > 0:
                        print(f"  4 — ↩ 撤销本轮修改，保留上一版")
                    print(f"  0 — ⏭ 跳过本章(不保存)")
                    c = input(f"\n  👉 请选择: ").strip()

                    if c == "1":
                        state.pop("review_feedback", None)
                        save_chapter(project_dir, idx, ch_title, current_ch.get("content", ""),
                                     current_ch.get("volume", 1))
                        print(f"  ✅ 第{idx+1}章已保存")
                        break  # 跳出内层菜单

                    elif c == "2":
                        # === 审查 ===
                        print(f"\n  🔍 正在审查...")
                        try:
                            review_result = run_review_agent(state, llm)
                        except Exception as e:
                            print(f"  ⚠ 审查异常: {e}")
                            review_result = {"review_avg_score": 0, "review_scores": {},
                                             "review_comment": f"审查失败: {e}", "review_feedback": ""}

                        scores = review_result.get("review_scores", {})
                        avg = review_result.get("review_avg_score", 0)
                        feedback = review_result.get("review_feedback", "")
                        comment = review_result.get("review_comment", "")

                        # 打印评分
                        s = scores
                        print(f"\n  {'='*50}")
                        print(f"  🔍 审查结果")
                        print(f"  {'='*50}")
                        for key, label in [("hook","一、钩子-过程-落点"),("info","二、信息增量与效率"),
                                           ("emotion","三、情绪曲线与爽感"),("structure","四、微戏剧结构"),
                                           ("detail","五、细节与文笔"),("consistency","六、一致性与人工率")]:
                            v = s.get(key, 0)
                            bar = "█" * max(v,1) + "░" * (10 - max(v,1))
                            print(f"  {label:20s} [{bar}] {v}/10")
                        print(f"  {'─'*50}")
                        print(f"  平均分: {avg:.1f}  {'✓ 达标' if avg >= 8 else '✗ 未达标'}")
                        if comment: print(f"  📝 {comment[:300]}")
                        if feedback: print(f"  💡 原始建议:\n{feedback[:500]}")

                        # 审查后子菜单（最多10次防死循环）
                        rev_iters = 0
                        while rev_iters < 10:
                            rev_iters += 1
                            print(f"\n  审查后操作:")
                            print(f"  A — 接受保存")
                            print(f"  S — 选择建议后重写 (勾选+追加你的意见)")
                            print(f"  R — 直接使用全部AI建议重写")
                            print(f"  B — 返回上级菜单(不改动)")
                            c2 = input(f"  👉 选择 [A/S/R/B]: ").strip().upper()

                            if c2 == "A":
                                save_chapter(project_dir, idx, ch_title, current_ch.get("content", ""),
                                             current_ch.get("volume", 1))
                                print(f"  ✅ 已保存"); break
                            elif c2 == "S":
                                # 选择建议
                                selected = _select_suggestions(feedback) if feedback else ""
                                if not selected:
                                    print(f"  ⚠ 未选择任何建议，返回菜单")
                                    continue
                                state["review_feedback"] = selected
                                print(f"  🔄 使用选中的建议重新生成...")
                                break
                            elif c2 == "R":
                                state["review_feedback"] = feedback or "请全面提升本章质量。"
                                print(f"  🔄 使用全部AI建议重新生成...")
                                break
                            elif c2 == "B":
                                print(f"  ↩ 返回")
                                break
                            else:
                                print(f"  ⚠ 无效选择")
                        if rev_iters >= 10:
                            print(f"  ⚠ 审查菜单迭代超限，自动接受")
                            c2 = "A"  # 强制接受
                        # 审查子菜单结束 → 决定去向
                        if c2 == "A":
                            c = "1_done"
                        elif c2 in ("S", "R"):
                            pass  # 继续外层重写循环
                        else:  # B
                            continue  # 回到主菜单

                # 兜底：菜单迭代超限 → 自动保存
                if menu_iters >= 20:
                    save_chapter(project_dir, idx, ch_title, current_ch.get("content", ""),
                                 current_ch.get("volume", 1))
                    print(f"  ⚠ 菜单迭代超限，自动保存")
                    break

                # 内层菜单结束 → 判断去向
                if c in ("1", "1_done"):
                    state.pop("review_feedback", None)
                    if c != "1_done":
                        save_chapter(project_dir, idx, ch_title, current_ch.get("content", ""),
                                     current_ch.get("volume", 1))
                    print(f"  ✅ 第{idx+1}章已保存，继续下一章")
                    break  # 跳出 review_round 循环
                elif c in ("4", "0"):
                    state.pop("review_feedback", None)
                    break  # 跳出 review_round 循环（撤回/跳过）
                # c == "2" (重写) 或 c == "3" (直接重写) → 继续 review_round 循环

            except KeyboardInterrupt:
                print(f"\n⏸ 第{idx+1}章已中断"); reset_interrupted()
                input("\n按回车返回..."); return state
            except Exception as e:
                print(f"\n  ❌ 异常: {e}")
                import traceback; traceback.print_exc()
                # 尝试保存当前内容
                try:
                    if current_ch:
                        save_chapter(project_dir, idx, current_ch.get("title", ""),
                                     current_ch.get("content", ""), current_ch.get("volume", 1))
                except: pass
                break

    if not is_interrupted(): print(f"\n章节生成完成！")
    input("\n按回车返回..."); return state


# ============================================================
# 组件审查菜单
# ============================================================

def _review_component_menu(project_dir, state, llm):
    """审查指定组件：动态加载对应评判标准"""
    from agents.review_agent import run_review_agent

    _print_header("审查组件")

    review_types = [
        ("worldbuilding", "🌍 世界观"),
        ("outline", "📋 大纲"),
        ("volume_outline", "📚 卷纲"),
        ("detailed_outline", "📝 细纲"),
    ]
    print("\n  选择要审查的组件:")
    for i, (rt, label) in enumerate(review_types, 1):
        content = state.get(_get_review_key(rt), "")
        status = f"{len(content)}字" if content else "（空）"
        print(f"    {i} — {label} {status}")
    print(f"    0 — 返回")

    c = input("\n  选择: ").strip()
    if c == "0" or not c.isdigit():
        return
    idx = int(c) - 1
    if not (0 <= idx < len(review_types)):
        return

    rt, label = review_types[idx]
    content = state.get(_get_review_key(rt), "")
    if not content:
        print(f"\n  {label}内容为空，请先生成！")
        return

    print(f"\n  正在审查{label}（自动加载对应评判标准）...")
    result = run_review_agent(state, llm, review_type=rt)

    scores = result.get("review_scores", {})
    avg = result.get("review_avg_score", 0)
    passed = result.get("review_passed", False)
    comment = result.get("review_comment", "")
    feedback = result.get("review_feedback", "")

    print(f"\n  {'='*50}")
    print(f"  🔍 {label}审查结果")
    print(f"  {'='*50}")
    for key, val in scores.items():
        bar = "█" * max(val, 1) + "░" * (10 - max(val, 1))
        label_map = {
            # 大纲
            "hierarchy": "阶层递进", "ceiling": "天花板地板", "side_quests": "支线储备", "anti_collapse": "防崩检查",
            # 世界观
            "iceberg": "解谜深度", "variety": "玩法多样", "factions": "势力生态", "economy": "经济抗通胀",
            # 卷纲
            "rhythm": "节奏密度", "hooks": "断章艺术", "emotion_growth": "情感成长", "redundancy": "冗余检测",
            # 细纲
            "granularity": "颗粒度", "continuity": "状态连续", "flexibility": "弹性区间", "switching": "多线切换",
            # 章节
            "hook": "钩子落点", "info": "信息增量", "emotion": "情绪曲线", "structure": "戏剧结构",
            "detail": "细节文笔", "consistency": "一致性",
        }
        display = label_map.get(key, key)
        print(f"  {display:14s} [{bar}] {val}/10")
    print(f"  {'─'*50}")
    print(f"  平均分: {avg:.1f}  →  {'✓ 达标(≥8)' if passed else '✗ 需改进(<8)'}")
    if comment: print(f"  📝 {comment[:400]}")
    if feedback: print(f"  💡 {feedback[:500]}")

    while True:
        print(f"\n  审查后操作:")
        print(f"  1 — 接受（不做修改）")
        if feedback:
            print(f"  2 — 选择建议后重写")
        print(f"  3 — 自行输入意见后重写")
        print(f"  0 — 返回")
        act = input(f"  👉 选择: ").strip()
        if act == "1" or act == "0":
            break
        elif act == "2" and feedback:
            selected = _select_suggestions(feedback)
            if selected:
                state["review_feedback"] = selected
                # 触发对应 agent 重写
                agent_map = {
                    "worldbuilding": ("world_setting", run_worldbuilding_agent),
                    "outline": ("outline", run_outline_agent),
                    "volume_outline": ("volume_outline", run_volume_outline_agent),
                    "detailed_outline": ("detailed_outline", run_detailed_outline_agent),
                }
                if rt in agent_map:
                    from agents.worldbuilding_agent import run_worldbuilding_agent
                    from agents.outline_agent import run_outline_agent
                    from agents.volume_outline_agent import run_volume_outline_agent
                    from agents.detailed_outline_agent import run_detailed_outline_agent
                    key, agent_fn = agent_map[rt]
                    print(f"  🔄 正在重新生成...")
                    r = agent_fn(state, llm)
                    v = r.get(key, "")
                    if v:
                        save_component(project_dir, key, v)
                        state[key] = v
                        print(f"  ✓ {label}已重新生成（{len(v)}字）")
                state.pop("review_feedback", None)
                break
        elif act == "3":
            note = input(f"  ✏️ 修改意见: ").strip()
            if note:
                state["review_feedback"] = note
                agent_map = {
                    "worldbuilding": ("world_setting", None),
                    "outline": ("outline", None),
                    "volume_outline": ("volume_outline", None),
                    "detailed_outline": ("detailed_outline", None),
                }
                if rt in agent_map:
                    from agents.worldbuilding_agent import run_worldbuilding_agent
                    from agents.outline_agent import run_outline_agent
                    from agents.volume_outline_agent import run_volume_outline_agent
                    from agents.detailed_outline_agent import run_detailed_outline_agent
                    agent_fn = {"worldbuilding": run_worldbuilding_agent, "outline": run_outline_agent,
                                "volume_outline": run_volume_outline_agent, "detailed_outline": run_detailed_outline_agent}[rt]
                    key = agent_map[rt][0]
                    r = agent_fn(state, llm)
                    v = r.get(key, "")
                    if v:
                        save_component(project_dir, key, v)
                        state[key] = v
                        print(f"  ✓ {label}已重新生成（{len(v)}字）")
                state.pop("review_feedback", None)
                break
        else:
            print(f"  ⚠ 无效选择")


def _get_review_key(rt: str) -> str:
    return {"worldbuilding": "world_setting"}.get(rt, rt)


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
        print("  依赖链: 世界观/大纲 → 人物 → 卷纲 → 细纲 → 正文")
        print(f"{'─' * 50}")
        print("  1 — 世界观编辑    (← user_story)")
        print("  2 — 大纲编辑      (← user_story)")
        print("  3 — 人物编辑      (← 世界观 + 大纲)")
        print("  4 — 卷纲编辑      (← 世界观 + 大纲 + 人物, ≥2卷)")
        print("  5 — 细纲编辑      (← 世界观 + 人物 + 卷纲)")
        print("  6 — 章节生成      (← 细纲 + 人物 + 世界观 + 大纲)")
        print(f"{'─' * 50}")
        print("  7 — 一键全流程 (1→2→3→4→5→6)")
        print("  8 — 查看正文     9 — 评审章节")
        print("  R — 审查组件(选类型)  E — 生成事件记忆")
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

        elif choice == "4":
            from agents.volume_outline_agent import run_volume_outline_agent
            state = edit_mode(project_dir, state, "volume_outline", "卷纲",
                              lambda s, l: run_volume_outline_agent(s, l), llm)

        elif choice == "5":
            from agents.detailed_outline_agent import run_detailed_outline_agent
            state = edit_mode(project_dir, state, "detailed_outline", "细纲",
                              lambda s, l: run_detailed_outline_agent(s, l), llm)

        elif choice == "6":
            state = generate_chapters_interactive(project_dir, state, llm)

        elif choice == "7":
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

            # 生成事件记忆
            if not check_interrupt("事件记忆"):
                print(f"  [事件记忆] 生成中...")
                state = _generate_event_memory(project_dir, state, llm)

            # 章节生成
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
                print("  数字→记事本打开 / R→评审该章 / A→全部打开 / W→正文文件夹 / 0→返回")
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
                elif c == "R":
                    # 在查看界面中评审指定章节
                    c2 = input("评审第几章？(输入数字): ").strip()
                    if c2.isdigit() and 1 <= int(c2) <= len(sorted_chs):
                        from agents.review_agent import run_review_agent
                        ch = sorted_chs[int(c2)-1]
                        ts = dict(state); ts["chapter_index"] = ch["index"]; ts["chapters"] = [ch]
                        r = run_review_agent(ts, None)
                        s = r.get("review_scores", {})
                        avg = r.get("review_avg_score", 0)
                        print(f"\n  评分: {s.get('hook',0)}/{s.get('info',0)}/{s.get('emotion',0)}/"
                              f"{s.get('structure',0)}/{s.get('detail',0)}/{s.get('consistency',0)} = {avg:.1f} "
                              f"{'✓通过' if r.get('review_passed') else '✗不通过'}")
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

        elif choice == "9":
            # 评审指定章节
            from agents.review_agent import run_review_agent
            chapters = state.get("chapters", [])
            sorted_chs = sorted(chapters, key=lambda c: c["index"])
            if not sorted_chs:
                print("\n暂无章节，请先生成。")
                input("\n按回车返回...")
            else:
                _print_header("评审章节")
                print(f"\n  可选章节:")
                for i, ch in enumerate(sorted_chs, 1):
                    print(f"  {i}. 第{ch['index']+1}章 {ch.get('title','')} — {len(ch.get('content',''))} 字")
                print(f"  0 — 返回")
                c = input("\n选择要评审的章节: ").strip()
                if c.isdigit() and 1 <= int(c) <= len(sorted_chs):
                    ch = sorted_chs[int(c)-1]
                    temp_state = dict(state)
                    temp_state["chapter_index"] = ch["index"]
                    temp_state["chapters"] = [ch]
                    print(f"\n正在评审《{ch.get('title','')}》...\n")
                    r = run_review_agent(temp_state, None)
                    scores = r.get("review_scores", {})
                    avg = r.get("review_avg_score", 0)
                    passed = r.get("review_passed", False)
                    print(f"  {'='*50}")
                    print(f"  评审结果: 《{ch.get('title','')}》")
                    print(f"  {'='*50}")
                    print(f"  一、钩子-过程-落点:  {scores.get('hook',0)}/10")
                    print(f"  二、信息增量与效率:  {scores.get('info',0)}/10")
                    print(f"  三、情绪曲线与爽感:  {scores.get('emotion',0)}/10")
                    print(f"  四、微戏剧结构:      {scores.get('structure',0)}/10")
                    print(f"  五、细节与文笔:      {scores.get('detail',0)}/10")
                    print(f"  六、一致性与人工率:  {scores.get('consistency',0)}/10")
                    print(f"  {'─'*50}")
                    print(f"  平均分: {avg:.1f}  →  {'✓ 通过 (≥8)' if passed else '✗ 不通过 (<8)'}")
                    if not passed:
                        print(f"\n  改进建议:\n{r.get('review_feedback','无')[:800]}")
                    input(f"\n按回车返回...")
                elif c != "0":
                    print("无效选择"); input("\n按回车...")

        elif choice == "R":
            _review_component_menu(project_dir, state, llm)
            input("\n按回车返回...")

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
            print("\n开始全流程... (Ctrl+C 可中断)\n")
            reset_interrupted()
            from graph import build_novel_graph
            llm = create_llm(); graph = build_novel_graph(llm)
            try:
                init_logger(story)
                result = graph.invoke({}, {"configurable": {"thread_id": "batch"}, "recursion_limit": 300})
                od = result.get("output_dir", "")
                if is_interrupted(): print(f"\n⏸ 已中断，已保存至: {od}"); reset_interrupted()
                else: print(f"\n✓ 批处理完成！输出: {od}")
            except KeyboardInterrupt: print("\n⏸ 已中断"); reset_interrupted()
            except Exception as e: print(f"\n✗ 错误: {e}"); import traceback; traceback.print_exc()
            input("\n按回车返回...")

        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(projects):
                name, path, _ = projects[idx]
                project_menu(path, name)
            else: print("无效编号"); input("\n按回车...")
        else: print("无效选择"); input("\n按回车...")
