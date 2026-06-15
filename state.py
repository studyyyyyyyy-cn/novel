"""
小说生成 Agent 的 State 定义
"""

from typing import List
from typing_extensions import TypedDict


class Plan(TypedDict):
    id: int
    type: str
    description: str
    status: str
    chapter_index: int


class NovelState(TypedDict, total=False):
    # === 项目 ===
    project_name: str
    project_dir: str

    # === L1 输入 ===
    user_story: str
    target_word_count: int

    # === L2 规划 ===
    plans: List[dict]

    # === L4 Agent 输出 ===
    # 世界观Agent (仅依赖 user_story)
    world_setting: str

    # 大纲Agent (仅依赖 user_story)
    outline: str

    # 人物Agent (依赖 world_setting + outline)
    character_cards: List[dict]   # [{"name":"","identity":"","content":""}]

    # 卷纲Agent (依赖 world_setting + outline + character_cards, 2卷+)
    volume_outline: str

    # 细纲Agent (依赖 world_setting + character_cards + volume_outline)
    detailed_outline: str                       # 拼接后的完整细纲（向后兼容）
    detailed_outlines: dict                     # {1: "第一卷细纲...", 2: "第二卷细纲...", ...}

    # 事件记忆 (依赖 世界观 + 大纲 + 细纲，用于章节生成参考)
    event_memory: str

    # 章节Agent (依赖 detailed_outline + character_cards + world_setting + outline)
    chapter_count: int
    chapter_plan: List[dict]       # 解析后的章纲 [{"index":0,"title_hint":"","volume":1,"plan_text":""}]
    chapters: List[dict]           # [{"index":0, "volume":1, "title":"", "content":""}]

    # === 编辑 ===
    edit_feedback: str  # 用户修改意见，供 Agent 在原文基础上改写

    # === 审查 ===
    review_feedback: str       # 编号改进建议 (1.xxx\n2.xxx)
    review_suggestions: List[str]  # 建议文本列表（按优先级排序）
    review_passed: bool
    review_avg_score: float
    review_scores: dict        # {维度名: 分数}
    review_comment: str        # 总体评价

    # === 最终 ===
    complete_novel: str
    current_step: str
    output_dir: str
