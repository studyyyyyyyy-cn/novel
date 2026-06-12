"""审查评判标准加载模块"""

import os
import re

_CRITERIA_DIR = os.path.dirname(__file__)

REVIEW_TYPE_FILES = {
    "worldbuilding": "worldbuilding_review.md",
    "outline": "outline_review.md",
    "volume_outline": "volume_outline_review.md",
    "detailed_outline": "detailed_outline_review.md",
    "chapter": "chapter_review.md",
}

REVIEW_TYPE_NAMES = {
    "worldbuilding": "世界观",
    "outline": "大纲",
    "volume_outline": "卷纲",
    "detailed_outline": "细纲",
    "chapter": "正文",
}


def load_criteria(review_type: str) -> str:
    """加载对应类型的评判标准 Markdown 全文"""
    filename = REVIEW_TYPE_FILES.get(review_type)
    if not filename:
        raise ValueError(f"未知审查类型: {review_type}")
    path = os.path.join(_CRITERIA_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def parse_dimensions(criteria_text: str) -> list[str]:
    """从评判标准 MD 中解析维度名称（## 一、xxx 格式）"""
    dims = []
    for line in criteria_text.split("\n"):
        m = re.match(r"^##\s*[一二三四五六七八九十]+、(.+)$", line.strip())
        if m:
            dims.append(m.group(1).strip())
    return dims
