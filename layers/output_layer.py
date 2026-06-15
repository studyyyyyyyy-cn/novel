"""
L6 输出层：保存所有生成结果

项目目录结构:
  世界观.md / 大纲.md / 人物卡/*.md / 卷纲.md / 细纲.md / 正文/卷X/第XX章.txt
"""

import os, re
from datetime import datetime
from state import NovelState
from logger import get_logger


def output_layer(state: NovelState) -> dict:
    logger = get_logger()
    project_root = os.path.dirname(os.path.dirname(__file__))

    project_dir = state.get("project_dir", "")
    if project_dir:
        run_dir = project_dir
    else:
        run_dir = os.path.join(project_root, "output", datetime.now().strftime("%Y%m%d_%H%M%S"))

    os.makedirs(run_dir, exist_ok=True)

    def w(filename: str, content: str):
        with open(os.path.join(run_dir, filename), "w", encoding="utf-8") as f:
            f.write(content)

    w("世界观.md", state.get("world_setting", "") or "（未生成）")
    w("大纲.md", state.get("outline", "") or "（未生成）")
    w("卷纲.md", state.get("volume_outline", "") or "（未生成）")
    w("细纲.md", state.get("detailed_outline", "") or "（未生成）")

    # 按卷细纲
    outlines = state.get("detailed_outlines", {})
    if outlines:
        from project_manager import save_detailed_outline
        for vol, content in outlines.items():
            save_detailed_outline(run_dir, vol, content)

    # 人物卡
    cards_dir = os.path.join(run_dir, "人物卡")
    os.makedirs(cards_dir, exist_ok=True)
    for c in state.get("character_cards", []):
        safe = f"{c.get('identity','')}_{c.get('name','')}".replace("/", "-")[:60]
        with open(os.path.join(cards_dir, f"{safe}.md"), "w", encoding="utf-8") as f:
            f.write(c.get("content", ""))

    # 章节（按卷分文件夹）
    chapters = state.get("chapters", [])
    for ch in sorted(chapters, key=lambda c: c.get("index", 0)):
        idx = ch.get("index", 0)
        vol = ch.get("volume", 1)
        vol_dir = os.path.join(run_dir, "正文", f"卷{vol}")
        os.makedirs(vol_dir, exist_ok=True)
        safe_title = re.sub(r'[/\\:*?"<>|]', '-', ch.get("title", f"第{idx+1}章"))[:30]
        with open(os.path.join(vol_dir, f"第{idx+1:02d}章 {safe_title}.txt"), "w", encoding="utf-8") as f:
            f.write(ch.get("content", ""))

    # 完整小说
    parts = [f"《{state.get('user_story', '')[:50]}》\n\n", "=" * 50 + "\n\n"]
    for ch in sorted(state.get("chapters", []), key=lambda c: c.get("index", 0)):
        parts.append(f"# {ch.get('title', '')}\n\n")
        parts.append(ch.get("content", ""))
        parts.append("\n\n" + "-" * 30 + "\n\n")
    w("完整小说.txt", "".join(parts))

    logger.write_to_file(os.path.join(run_dir, "执行日志.txt"))
    logger.log("L6-输出层", f"已保存到 {run_dir}")

    return {"complete_novel": "".join(parts), "output_dir": run_dir, "current_step": "output_layer"}
