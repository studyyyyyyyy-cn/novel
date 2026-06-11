"""
L6 输出层：保存所有生成结果

保存到 output/YYYYMMDD_HHMMSS/ 目录：
- 00_执行日志.txt
- 01_世界观设定.txt
- 02_人物档案.txt
- 03_大纲.txt
- 04_细纲.txt
- 05_第XX章_标题.txt
- 06_完整小说.txt
"""

import os
from datetime import datetime

from state import NovelState
from logger import get_logger


def output_layer(state: NovelState) -> dict:
    """L6: 将所有生成内容保存到时间戳目录"""
    logger = get_logger()

    # 创建输出目录
    project_root = os.path.dirname(os.path.dirname(__file__))
    output_base = os.path.join(project_root, "output")
    run_dir_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(output_base, run_dir_name)
    os.makedirs(run_dir, exist_ok=True)

    def w(filename: str, content: str):
        with open(os.path.join(run_dir, filename), "w", encoding="utf-8") as f:
            f.write(content)

    # 世界观测
    world_setting = state.get("world_setting", "")
    character_profiles = state.get("character_profiles", "")
    w("01_世界观设定.txt", world_setting or "（未生成）")
    w("02_人物档案.txt", character_profiles or "（未生成）")

    # 大纲细纲
    w("03_大纲.txt", state.get("outline", "") or "（未生成）")
    w("04_细纲.txt", state.get("detailed_outline", "") or "（未生成）")

    # 各章节
    chapters = state.get("chapters", [])
    sorted_chapters = sorted(chapters, key=lambda c: c.get("index", 0))
    for ch in sorted_chapters:
        idx = ch.get("index", 0)
        title = ch.get("title", f"第{idx+1}章")
        content = ch.get("content", "")
        safe_title = title.replace("/", "-").replace("\\", "-").replace(":", "-")[:30]
        w(f"05_第{idx+1:02d}章_{safe_title}.txt", content)

    # 完整小说：拼接
    parts = [f"《{state['user_story'][:50]}》\n\n", "=" * 50 + "\n\n"]
    for ch in sorted_chapters:
        parts.append(f"# {ch.get('title', '')}\n\n")
        parts.append(ch.get("content", ""))
        parts.append("\n\n" + "-" * 30 + "\n\n")
    complete_novel = "".join(parts)
    w("06_完整小说.txt", complete_novel)

    # 日志
    log_path = os.path.join(run_dir, "00_执行日志.txt")
    logger.write_to_file(log_path)

    logger.log("L6-输出层", f"已保存到 {run_dir}")

    return {
        "complete_novel": complete_novel,
        "output_dir": run_dir,
        "current_step": "output_layer",
    }
