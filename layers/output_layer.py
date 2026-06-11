"""
L6 输出层：保存所有生成结果

保存到 projects/《小说名》/ 目录（项目模式）
或 output/YYYYMMDD_HHMMSS/ 目录（批处理模式）

项目目录结构：
  世界观.md / 大纲.md / 卷纲.md / 细纲.md / 正文/第XX章 标题.txt
"""

import os
import re
from datetime import datetime

from state import NovelState
from logger import get_logger


def output_layer(state: NovelState) -> dict:
    """L6: 将所有生成内容保存"""
    logger = get_logger()
    project_root = os.path.dirname(os.path.dirname(__file__))

    # 决定输出目录
    project_dir = state.get("project_dir", "")
    if project_dir:
        run_dir = project_dir
    else:
        output_base = os.path.join(project_root, "output")
        run_dir_name = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = os.path.join(output_base, run_dir_name)

    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(os.path.join(run_dir, "正文"), exist_ok=True)

    def w(filename: str, content: str):
        with open(os.path.join(run_dir, filename), "w", encoding="utf-8") as f:
            f.write(content)

    # 各组件
    w("世界观.md", state.get("world_setting", "") or "（未生成）")
    w("人物档案.md", state.get("character_profiles", "") or "（未生成）")
    w("大纲.md", state.get("outline", "") or "（未生成）")
    w("卷纲.md", state.get("volume_outline", "") or "（未生成）")
    w("细纲.md", state.get("detailed_outline", "") or "（未生成）")

    # 章节
    chapters = state.get("chapters", [])
    sorted_chapters = sorted(chapters, key=lambda c: c.get("index", 0))
    for ch in sorted_chapters:
        idx = ch.get("index", 0)
        title = ch.get("title", f"第{idx+1}章")
        content = ch.get("content", "")
        safe_title = re.sub(r'[/\\:*?"<>|]', '-', title)[:30]
        ch_path = os.path.join(run_dir, "正文", f"第{idx+1:02d}章 {safe_title}.txt")
        with open(ch_path, "w", encoding="utf-8") as f:
            f.write(content)

    # 拼接完整小说
    parts = [f"《{state.get('user_story', '')[:50]}》\n\n", "=" * 50 + "\n\n"]
    for ch in sorted_chapters:
        parts.append(f"# {ch.get('title', '')}\n\n")
        parts.append(ch.get("content", ""))
        parts.append("\n\n" + "-" * 30 + "\n\n")
    complete_novel = "".join(parts)
    w("完整小说.txt", complete_novel)

    # 日志
    log_path = os.path.join(run_dir, "执行日志.txt")
    logger.write_to_file(log_path)

    logger.log("L6-输出层", f"已保存到 {run_dir}")

    return {
        "complete_novel": complete_novel,
        "output_dir": run_dir,
        "current_step": "output_layer",
    }
