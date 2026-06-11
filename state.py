"""
小说生成 Agent 的 State 定义

六层架构：
L1 输入层 → L2 规划层 → L3 分发层 → L4 Agents层 → L5 Replan层 → L6 输出层
"""

from typing import List
from typing_extensions import TypedDict


class Plan(TypedDict):
    """规划层产出的单个任务计划（message）"""
    id: int
    type: str           # "worldbuilding" | "outline" | "detailed_outline" | "chapter"
    description: str    # 任务描述
    status: str         # "pending" | "done"
    chapter_index: int  # 仅 chapter 类型使用


class NovelState(TypedDict, total=False):
    """小说生成 Agent 的全局状态"""

    # === L1 输入 ===
    user_story: str
    target_word_count: int

    # === L2 规划 ===
    plans: List[dict]  # Plan 列表

    # === L4 Agent 输出 ===
    world_setting: str         # 世界观Agent 输出
    character_profiles: str    # 人物设定Agent 输出
    outline: str               # 大纲Agent 输出
    detailed_outline: str      # 细纲Agent 输出
    chapter_count: int         # 章节数量
    chapter_titles: List[str]  # 章节标题
    chapters: List[dict]       # 章节内容 [{"index":0, "title":"", "content":""}]
    complete_novel: str        # 拼接后完整小说

    # === 控制 ===
    current_step: str
    output_dir: str
