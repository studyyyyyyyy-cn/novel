"""
交互式菜单系统

主菜单 → 项目菜单 → 各编辑模式
每种模式调用不同的 Agent，生成后新旧对比让用户选择保留哪个。
支持 Ctrl+C 中断生成。
"""

import os
import sys
from config import create_llm
from project_manager import (
    list_projects, create_project, load_project, save_component,
    save_chapter, save_all, extract_novel_name, PROJECTS_ROOT,
)
from logger import init_logger, get_logger
from interrupt_handler import (
    is_interrupted, reset_interrupted, check_interrupt, setup as setup_interrupt,
)


# ============================================================
# 工具函数
# ============================================================

def _clear():
    os.system("cls" if os.name == "nt" else "clear")


def _print_header(title: str):
    _clear()
    print("=" * 55)
    print(f"  {title}")
    print("=" * 55)


def _show_content(title: str, content: str, max_lines: int = 25):
    """展示内容摘要"""
    print(f"\n{'─' * 50}")
    print(f"  {title}  ({len(content)} 字)")
    print(f"{'─' * 50}")
    lines = content.split("\n")
    for line in lines[:max_lines]:
        print(line)
    if len(lines) > max_lines:
        print(f"... [共 {len(lines)} 行，显示前 {max_lines} 行]")


def _input_multiline(prompt: str = "请输入（空行结束）: ") -> str:
    """多行输入"""
    print(prompt)
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    return "\n".join(lines)


# ============================================================
# 编辑模式（核心交互）
# ============================================================

def edit_mode(
    project_dir: str,
    state: dict,
    component_key: str,
    component_name: str,
    agent_fn,
    llm,
):
    """通用编辑模式：Agent生成 → 新旧对比 → 用户选择

    Args:
        project_dir: 项目目录
        state: 当前完整状态 dict
        component_key: 组件键名（如 "outline"）
        component_name: 显示名（如 "大纲"）
        agent_fn: Agent 函数，签名为 fn(state_dict, llm) -> dict
        llm: LLM 实例
    """
    _print_header(f"编辑 {component_name}")

    old_content = state.get(component_key, "")
    print(f"\n当前{component_name}: {'有内容 ' + str(len(old_content)) + ' 字' if old_content else '（空）'}")
    print("\n正在调用 Agent 生成新的{}... (Ctrl+C 可中断)\n".format(component_name))

    try:
        result = agent_fn(state, llm)

        # 检查是否在生成过程中被中断
        if is_interrupted():
            print(f"\n⏸ {component_name}生成已中断，保留原有内容。")
            reset_interrupted()
            input("\n按回车返回...")
            return state

        new_content = result.get(component_key, "")
        if not new_content:
            # 尝试从完整结果中提取
            for k, v in result.items():
                if isinstance(v, str) and len(v) > 50 and k != "current_step":
                    new_content = v
                    break

        if not new_content:
            print(f"\n[错误] Agent 未能生成新的{component_name}")
            input("\n按回车返回...")
            return state

        # 如果旧内容为空，预览后确认保存
        if not old_content:
            print(f"\n生成完成（{len(new_content)} 字）。")
            _show_content(f"新的{component_name}", new_content)
            confirm = input(f"\n保存？[Y=保存 / n=放弃 / e=手动编辑] ").strip().lower()
            if confirm == "n":
                print(f"✗ 已放弃，{component_name}保持为空。")
                input("\n按回车返回...")
                return state
            elif confirm == "e":
                print("\n请粘贴修改后的内容（空行结束）:")
                edited = _input_multiline()
                if edited.strip():
                    save_component(project_dir, component_key, edited)
                    state[component_key] = edited
                    print(f"✓ 已保存修改后的{component_name}")
                input("\n按回车返回...")
                return state
            else:  # 默认 Y
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
                print(f"✓ 已保存{component_name}")
                input("\n按回车返回...")
                return state

        # 新旧对比
        while True:
            _print_header(f"{component_name} — 新旧对比")
            print(f"\n[旧版] {len(old_content)} 字  |  [新版] {len(new_content)} 字")
            print(f"{'─' * 50}")
            print("  1 — 保留新版（覆盖旧版）")
            print("  2 — 保留旧版（放弃新版）")
            print("  3 — 查看旧版全文")
            print("  4 — 查看新版全文")
            print("  5 — 手动编辑新版后再保存")
            print("  0 — 返回（不做更改）")
            print(f"{'─' * 50}")

            choice = input("请选择 [0-5]: ").strip()

            if choice == "1":
                save_component(project_dir, component_key, new_content)
                state[component_key] = new_content
                print(f"✓ 已保存新版{component_name}")
                input("\n按回车返回...")
                return state
            elif choice == "2":
                print(f"✓ 保留旧版，放弃新版")
                input("\n按回车返回...")
                return state
            elif choice == "3":
                _show_content(f"旧版 {component_name}", old_content)
                input("\n按回车继续...")
            elif choice == "4":
                _show_content(f"新版 {component_name}", new_content)
                input("\n按回车继续...")
            elif choice == "5":
                print(f"\n当前新版{component_name}:")
                print(new_content[:2000])
                print("\n请粘贴修改后的内容（空行结束）:")
                edited = _input_multiline()
                if edited.strip():
                    save_component(project_dir, component_key, edited)
                    state[component_key] = edited
                    print(f"✓ 已保存修改后的{component_name}")
                input("\n按回车返回...")
                return state
            elif choice == "0":
                return state

    except KeyboardInterrupt:
        print(f"\n⏸ {component_name}生成已被用户中断，保留原有内容。")
        reset_interrupted()
        input("\n按回车返回...")
        return state
    except Exception as e:
        print(f"\n[错误] {e}")
        import traceback
        traceback.print_exc()
        input("\n按回车返回...")
        return state


# ============================================================
# 章节生成
# ============================================================

def generate_chapters_interactive(project_dir: str, state: dict, llm):
    """交互式章节生成"""
    from agents.chapter_agent import run_chapter_agent

    _print_header("章节生成")

    chapter_count = state.get("chapter_count", 5)
    chapters = state.get("chapters", [])
    existing_indices = {c["index"] for c in chapters}

    print(f"\n规划章节数: {chapter_count}  已有章节: {len(chapters)}")
    print(f"{'─' * 50}")
    print("  1 — 生成全部章节（覆盖已有）")
    print("  2 — 仅生成缺失的章节")
    print("  3 — 单章重新生成（指定章节号）")
    print("  4 — 查看已有章节列表")
    print("  0 — 返回")
    print(f"{'─' * 50}")

    choice = input("请选择 [0-4]: ").strip()

    if choice == "0":
        return state

    if choice == "4":
        _print_header("已有章节")
        sorted_chs = sorted(chapters, key=lambda c: c["index"])
        for ch in sorted_chs:
            print(f"  第{ch['index']+1}章 {ch.get('title','')} — {len(ch.get('content',''))} 字")
        input("\n按回车返回...")
        return state

    # 确定要生成的章节列表
    to_generate = []

    if choice == "1":
        to_generate = list(range(chapter_count))
    elif choice == "2":
        to_generate = [i for i in range(chapter_count) if i not in existing_indices]
        if not to_generate:
            print("所有章节已生成完毕！")
            input("\n按回车返回...")
            return state
    elif choice == "3":
        try:
            idx = int(input("请输入章节号（从1开始）: ").strip()) - 1
            if 0 <= idx < chapter_count:
                to_generate = [idx]
            else:
                print(f"章节号应在 1-{chapter_count} 之间")
                input("\n按回车返回...")
                return state
        except ValueError:
            print("无效的章节号")
            input("\n按回车返回...")
            return state

    if not to_generate:
        return state

    print(f"\n即将生成 {len(to_generate)} 个章节... (Ctrl+C 可中断)")
    for idx in to_generate:
        # 中断检查
        if is_interrupted():
            print(f"\n⏸ 章节生成已中断，已完成的部分已保存。")
            reset_interrupted()
            input("\n按回车返回...")
            return state

        print(f"\n{'─' * 50}")
        print(f"  生成第 {idx+1}/{chapter_count} 章...")

        try:
            # 临时设置待生成的章节
            temp_state = dict(state)
            temp_state["chapter_index"] = idx
            temp_state["chapter_count"] = chapter_count

            result = run_chapter_agent(temp_state, llm)
            new_chapters = result.get("chapters", [])
            if new_chapters:
                for ch in new_chapters:
                    if ch["index"] == idx:
                        # 保存章节
                        save_chapter(project_dir, idx, ch.get("title", ""), ch.get("content", ""))
                        # 更新 state
                        old_chapters = state.get("chapters", [])
                        updated = [c for c in old_chapters if c["index"] != idx]
                        updated.append(ch)
                        state["chapters"] = updated
                        print(f"  ✓ 第{idx+1}章 «{ch.get('title','')}» {len(ch.get('content',''))} 字")
                        break
        except KeyboardInterrupt:
            print(f"\n⏸ 第{idx+1}章生成已中断，已完成的部分已保存。")
            reset_interrupted()
            input("\n按回车返回...")
            return state

    if not is_interrupted():
        print(f"\n章节生成完成！")
    input("\n按回车返回...")
    return state


# ============================================================
# 世界观编辑（特殊：一次Agent调用生成两个组件）
# ============================================================

def _edit_worldbuilding(project_dir: str, state: dict, llm):
    """世界观编辑：Agent 同时生成世界观+人物档案，统一对比保存"""
    from agents.worldbuilding_agent import run_worldbuilding_agent

    _print_header("编辑 世界观 & 人物档案")

    old_ws = state.get("world_setting", "")
    old_cp = state.get("character_profiles", "")

    status_ws = f"有内容 {len(old_ws)} 字" if old_ws else "（空）"
    status_cp = f"有内容 {len(old_cp)} 字" if old_cp else "（空）"
    print(f"\n当前世界观: {status_ws}  |  人物档案: {status_cp}")
    print("\n正在调用 WorldBuilding Agent... (Ctrl+C 可中断)\n")

    try:
        result = run_worldbuilding_agent(state, llm)

        if is_interrupted():
            print("\n⏸ 世界观生成已中断，保留原有内容。")
            reset_interrupted()
            input("\n按回车返回...")
            return state

        new_ws = result.get("world_setting", "")
        new_cp = result.get("character_profiles", "")

        if not new_ws and not new_cp:
            print("\n[错误] Agent 未能生成新内容")
            input("\n按回车返回...")
            return state

        # 逐个对比
        for key, name, old_val, new_val in [
            ("world_setting", "世界观", old_ws, new_ws),
            ("character_profiles", "人物档案", old_cp, new_cp),
        ]:
            if not new_val:
                continue
            if not old_val:
                # 新内容，预览确认
                _show_content(f"新的{name}", new_val)
                c = input(f"\n保存{name}？[Y/n] ").strip().lower()
                if c != "n":
                    save_component(project_dir, key, new_val)
                    state[key] = new_val
                    print(f"✓ {name} 已保存")
            elif new_val != old_val:
                # 新旧对比
                state = _compare_and_save(project_dir, state, key, name, old_val, new_val)
            else:
                print(f"  {name}: 内容无变化，跳过")

        input("\n按回车返回...")
        return state

    except KeyboardInterrupt:
        print("\n⏸ 世界观生成已被中断，保留原有内容。")
        reset_interrupted()
        input("\n按回车返回...")
        return state
    except Exception as e:
        print(f"\n[错误] {e}")
        import traceback
        traceback.print_exc()
        input("\n按回车返回...")
        return state


def _compare_and_save(project_dir: str, state: dict, key: str, name: str, old_val: str, new_val: str) -> dict:
    """新旧对比子函数，供 _edit_worldbuilding 复用"""
    while True:
        _print_header(f"{name} — 新旧对比")
        print(f"\n[旧版] {len(old_val)} 字  |  [新版] {len(new_val)} 字")
        print(f"{'─' * 50}")
        print("  1 — 保留新版")
        print("  2 — 保留旧版")
        print("  3 — 查看旧版")
        print("  4 — 查看新版")
        print("  0 — 跳过（不做更改）")
        print(f"{'─' * 50}")
        c = input("请选择 [0-4]: ").strip()
        if c == "1":
            save_component(project_dir, key, new_val)
            state[key] = new_val
            print(f"✓ 已保存新版{name}")
            return state
        elif c == "2":
            print(f"✓ 保留旧版")
            return state
        elif c == "3":
            _show_content(f"旧版 {name}", old_val)
            input("\n按回车继续...")
        elif c == "4":
            _show_content(f"新版 {name}", new_val)
            input("\n按回车继续...")
        elif c == "0":
            return state


# ============================================================
# 项目菜单
# ============================================================

def project_menu(project_dir: str, project_name: str):
    """项目操作菜单"""
    llm = create_llm()
    init_logger("")
    logger = get_logger()

    # 加载项目
    state = load_project(project_dir)
    if not state.get("user_story"):
        state["user_story"] = project_name

    while True:
        _print_header(f"项目: 《{project_name}》")

        status = {
            "世界观": "✓" if state.get("world_setting") else "○",
            "人物档案": "✓" if state.get("character_profiles") else "○",
            "大纲": "✓" if state.get("outline") else "○",
            "卷纲": "✓" if state.get("volume_outline") else "○",
            "细纲": "✓" if state.get("detailed_outline") else "○",
            "章节": f"{len(state.get('chapters', []))}章",
        }

        print(f"\n  状态: {' | '.join(f'{k}:{v}' for k,v in status.items())}")
        print(f"\n{'─' * 50}")
        print("  [编辑模式 — 每种模式调用不同的Agent]")
        print(f"{'─' * 50}")
        print("  1 — 世界观编辑    (WorldBuilding Agent)")
        print("  2 — 大纲编辑      (Outline Agent)")
        print("  3 — 卷纲编辑      (Volume Outline Agent)")
        print("  4 — 细纲编辑      (Detailed Outline Agent)")
        print("  5 — 章节生成      (Chapter Agent)")
        print(f"{'─' * 50}")
        print("  6 — 查看全部内容")
        print("  7 — 一键全流程生成 (自动执行1→2→3→4→5)")
        print("  8 — 保存所有内容")
        print("  0 — 返回主菜单")
        print(f"{'─' * 50}")

        choice = input("\n请选择 [0-8]: ").strip()

        if choice == "0":
            return

        elif choice == "1":
            from agents.worldbuilding_agent import run_worldbuilding_agent
            # 世界观Agent同时生成世界观+人物档案
            state = _edit_worldbuilding(project_dir, state, llm)

        elif choice == "2":
            from agents.outline_agent import run_outline_agent
            state = edit_mode(project_dir, state, "outline", "大纲",
                              lambda s, l: run_outline_agent(s, l), llm)

        elif choice == "3":
            from agents.volume_outline_agent import run_volume_outline_agent
            state = edit_mode(project_dir, state, "volume_outline", "卷纲",
                              lambda s, l: run_volume_outline_agent(s, l), llm)

        elif choice == "4":
            from agents.detailed_outline_agent import run_detailed_outline_agent
            state = edit_mode(project_dir, state, "detailed_outline", "细纲",
                              lambda s, l: run_detailed_outline_agent(s, l), llm)

        elif choice == "5":
            state = generate_chapters_interactive(project_dir, state, llm)

        elif choice == "6":
            # 查看正文：列出章节，选择后用记事本打开
            _print_header(f"《{project_name}》 — 正文")
            chapters = state.get("chapters", [])
            sorted_chs = sorted(chapters, key=lambda c: c["index"])
            if not sorted_chs:
                print("\n  （暂无章节）")
                input("\n按回车返回...")
            else:
                print(f"\n  共 {len(sorted_chs)} 章:")
                for i, ch in enumerate(sorted_chs, 1):
                    print(f"  {i}. 第{ch['index']+1}章 {ch.get('title','')} — {len(ch.get('content',''))} 字")
                print(f"\n{'─' * 50}")
                print("  输入数字用记事本打开对应章节")
                print("  A — 用记事本打开所有章节")
                print("  W — 打开正文文件夹")
                print("  0 — 返回")
                print(f"{'─' * 50}")
                c = input("\n请选择: ").strip().upper()

                chapters_dir = os.path.join(project_dir, "正文")
                if c == "0":
                    pass  # 返回
                elif c == "A":
                    for ch in sorted_chs:
                        fname = f"第{ch['index']+1:02d}章 {ch.get('title','')[:30]}.txt"
                        fpath = os.path.join(chapters_dir, fname)
                        if os.path.exists(fpath):
                            os.startfile(fpath) if os.name == "nt" else os.system(f"open '{fpath}'")
                    print(f"  已打开 {len(sorted_chs)} 个文件")
                    input("\n按回车返回...")
                elif c == "W":
                    os.startfile(chapters_dir) if os.name == "nt" else os.system(f"open '{chapters_dir}'")
                    input("\n按回车返回...")
                elif c.isdigit() and 1 <= int(c) <= len(sorted_chs):
                    ch = sorted_chs[int(c) - 1]
                    fname = f"第{ch['index']+1:02d}章 {ch.get('title','')[:30]}.txt"
                    fpath = os.path.join(chapters_dir, fname)
                    if os.path.exists(fpath):
                        os.startfile(fpath) if os.name == "nt" else os.system(f"open '{fpath}'")
                        print(f"  已打开: {fname}")
                    else:
                        print(f"  文件不存在: {fpath}")
                    input("\n按回车返回...")
                else:
                    print("无效选择")
                    input("\n按回车返回...")

        elif choice == "7":
            # 一键全流程
            print("\n开始全流程生成... (Ctrl+C 可中断任意步骤)\n")
            reset_interrupted()
            from agents.worldbuilding_agent import run_worldbuilding_agent
            from agents.outline_agent import run_outline_agent
            from agents.volume_outline_agent import run_volume_outline_agent
            from agents.detailed_outline_agent import run_detailed_outline_agent

            steps = [
                ("世界观", run_worldbuilding_agent, ["world_setting", "character_profiles"]),
                ("大纲", run_outline_agent, ["outline"]),
                ("卷纲", run_volume_outline_agent, ["volume_outline"]),
                ("细纲", run_detailed_outline_agent, ["detailed_outline", "chapter_count"]),
            ]
            for name, agent_fn, keys in steps:
                if check_interrupt(name):
                    break
                print(f"  [{name}] 生成中...")
                try:
                    r = agent_fn(state, llm)
                    for k in keys:
                        if k in r and r[k]:
                            state[k] = r[k]
                            save_component(project_dir, k, r[k])
                    print(f"  ✓ {name} 完成")
                except KeyboardInterrupt:
                    print(f"  ⏸ {name} 已中断，已完成的步骤已保存。")
                    reset_interrupted()
                    break
                except Exception as e:
                    print(f"  ✗ {name} 失败: {e}")

            if not is_interrupted():
                # 生成章节
                state = generate_chapters_interactive(project_dir, state, llm)
            else:
                reset_interrupted()

            print("\n流程结束（已完成的部分已保存）。")
            input("\n按回车返回...")

        elif choice == "8":
            save_all(state)
            print("✓ 所有内容已保存")
            input("\n按回车返回...")

        else:
            print("无效选择")


# ============================================================
# 主菜单
# ============================================================

def main_menu():
    """主菜单：新建项目 / 打开已有 / 一键生成 / 退出"""
    while True:
        _print_header("小说生成 Agent")

        projects = list_projects()
        if projects:
            print(f"\n  已有项目 ({len(projects)} 个):")
            for i, (name, path, mtime) in enumerate(projects[:9], 1):
                from datetime import datetime
                t = datetime.fromtimestamp(mtime).strftime("%m-%d %H:%M")
                print(f"    {i}. 《{name}》 ({t})")
        else:
            print("\n  （暂无项目）")

        print(f"\n{'─' * 50}")
        print("  N  — 新建项目")
        if projects:
            print("  1-9 — 打开对应项目")
        print("  B  — 一键批处理生成 (读 input.txt)")
        print("  Q  — 退出")
        print(f"{'─' * 50}")

        choice = input("\n请选择: ").strip().upper()

        if choice == "Q":
            print("再见！")
            sys.exit(0)

        elif choice == "N":
            _print_header("新建项目")
            story = input("请输入故事描述（或粘贴到 input.txt 后按回车）: ").strip()
            if not story:
                # 尝试从 input.txt 读取
                input_path = os.path.join(os.path.dirname(__file__), "input.txt")
                if os.path.exists(input_path):
                    with open(input_path, "r", encoding="utf-8") as f:
                        story = f.read().strip()
                if not story:
                    print("未找到故事描述，请先创建 input.txt")
                    input("\n按回车返回...")
                    continue

            name = extract_novel_name(story)
            print(f"\n项目名: 《{name}》")
            custom = input("确认项目名（回车确认 / 输入新名称 / 输入 Q 取消）: ").strip()
            if custom.upper() == "Q":
                print("已取消新建项目")
                input("\n按回车返回主菜单...")
                continue
            if custom:
                name = custom

            project_dir = create_project(name, story)
            print(f"✓ 项目已创建: {project_dir}")
            input("\n按回车进入项目...")
            project_menu(project_dir, name)
            # 从 project_menu 返回后自动回到主菜单循环

        elif choice == "B":
            # 批处理模式
            _print_header("一键批处理生成")
            input_path = os.path.join(os.path.dirname(__file__), "input.txt")
            if not os.path.exists(input_path):
                print("未找到 input.txt！")
                input("\n按回车返回...")
                continue
            with open(input_path, "r", encoding="utf-8") as f:
                story = f.read().strip()
            if not story:
                print("input.txt 为空！")
                input("\n按回车返回...")
                continue

            print(f"需求: {story[:80]}")
            print("\n开始全流程生成... (Ctrl+C 可中断)\n")
            reset_interrupted()

            from graph import build_novel_graph
            llm = create_llm()
            graph = build_novel_graph(llm)
            try:
                config = {"configurable": {"thread_id": "batch"}, "recursion_limit": 200}
                init_logger(story)
                result = graph.invoke({}, config)
                output_dir = result.get("output_dir", "")
                if is_interrupted():
                    print(f"\n⏸ 批处理已中断，已生成的内容已保存至: {output_dir}")
                    reset_interrupted()
                else:
                    print(f"\n✓ 批处理完成！输出: {output_dir}")
            except KeyboardInterrupt:
                print(f"\n⏸ 批处理已被用户中断")
                reset_interrupted()
            except Exception as e:
                print(f"\n✗ 错误: {e}")
                import traceback
                traceback.print_exc()
            input("\n按回车返回...")

        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(projects):
                name, path, _ = projects[idx]
                project_menu(path, name)
            else:
                print("无效的项目编号")
                input("\n按回车继续...")

        else:
            print("无效选择")
            input("\n按回车继续...")
