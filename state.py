"""
小说生成 Agent 的 State 定义

六层架构 + 交互式项目模式
"""

from typing import List
from typing_extensions import TypedDict


class Plan(TypedDict):
    """规划层产出的单个任务计划（message）"""
    id: int
    type: str           # "worldbuilding" | "outline" | "volume_outline" | "detailed_outline" | "chapter"
    description: str    # 任务描述
    status: str         # "pending" | "done"
    chapter_index: int  # 仅 chapter 类型使用


class NovelState(TypedDict, total=False):
    """小说生成 Agent 的全局状态"""

    # === 项目 ===
    project_name: str
    project_dir: str

    # === L1 输入 ===
    user_story: str
    target_word_count: int

    # === L2 规划 ===
    plans: List[dict]

    # === L4 Agent 输出 ===
    world_setting: str
    character_profiles: str
    outline: str
    volume_outline: str       # 卷纲（大纲→细纲之间的层级）
    detailed_outline: str
    chapter_count: int
    chapter_titles: List[str]
    chapters: List[dict]      # [{"index":0, "title":"", "content":""}]
    complete_novel: str

    # === 控制 ===
    current_step: str
    output_dir: str
