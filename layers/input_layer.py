"""
L1 输入层：读取用户需求

从 input.txt 读取用户故事需求，初始化全局状态。
"""

import os
from state import NovelState
from logger import get_logger


def input_layer(state: NovelState) -> dict:
    """L1: 读取 input.txt，初始化状态"""
    logger = get_logger()

    input_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "input.txt")
    with open(input_path, "r", encoding="utf-8") as f:
        user_story = f.read().strip()

    if not user_story:
        raise ValueError("input.txt 为空，请提供故事描述！")

    logger.log("L1-输入层", f"读取成功: {user_story}")

    return {
        "user_story": user_story,
        "target_word_count": 0,  # 不限制总字数
        "plans": [],
        "world_setting": "",
        "outline": "",
        "character_cards": [],
        "volume_outline": "",
        "detailed_outline": "",
        "detailed_outlines": {},
        "chapter_count": 0,
        "chapters": [],
        "complete_novel": "",
        "current_step": "input_layer",
        "output_dir": "",
    }
