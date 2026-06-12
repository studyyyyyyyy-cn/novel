"""
审查标准动态加载模块

用法:
    from review_criteria import load_criteria
    criteria = load_criteria("outline")  # 加载大纲评判标准
"""
import os

_CRITERIA_DIR = os.path.dirname(__file__)

CRITERIA_MAP = {
    "outline": "outline_review.md",
    "worldbuilding": "worldbuilding_review.md",
    "world_setting": "worldbuilding_review.md",
    "volume_outline": "volume_outline_review.md",
    "detailed_outline": "detailed_outline_review.md",
    "chapter": "chapter_review.md",
}

CRITERIA_LABELS = {
    "outline": "大纲",
    "worldbuilding": "世界观",
    "world_setting": "世界观",
    "volume_outline": "卷纲",
    "detailed_outline": "细纲",
    "chapter": "章节",
}


def load_criteria(component_type: str) -> str:
    """加载指定组件类型的评判标准文件内容"""
    filename = CRITERIA_MAP.get(component_type)
    if not filename:
        # 搜索相似
        for key, fn in CRITERIA_MAP.items():
            if component_type in key:
                filename = fn
                break
    if not filename:
        return ""
    filepath = os.path.join(_CRITERIA_DIR, filename)
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def get_label(component_type: str) -> str:
    return CRITERIA_LABELS.get(component_type, component_type)
