"""
小说生成 Agent 的 State 定义

State 是 LangGraph 中所有节点共享的数据容器。
每个节点读取 state，返回部分更新的 dict，LangGraph 自动合并。

（已简化：移除所有 Reflection 相关字段）
"""

from typing import List
from typing_extensions import TypedDict


class NovelState(TypedDict, total=False):
    """小说生成 Agent 的全局状态

    字段说明：
    - user_story: 用户原始需求（从 input.txt 读取）
    - target_word_count: 目标总字数（默认10000）
    - outline: 生成的小说大纲
    - detailed_outline: 生成的细纲（按章节划分的详细规划）
    - chapter_count: 模型决定的章节总数（3-8章）
    - chapter_titles: 各章节标题列表
    - chapters: 已生成的章节列表 [{"index": 0, "title": "...", "content": "..."}]
    - chapter_index: 当前正在生成的章节游标（0-based）
    - complete_novel: 拼接后的完整小说
    - current_step: 当前执行步骤名称（用于日志）
    - output_dir: 输出目录路径
    """

    # === 输入配置 ===
    user_story: str
    target_word_count: int

    # === 大纲 ===
    outline: str

    # === 细纲 ===
    detailed_outline: str

    # === 章节 ===
    chapter_count: int
    chapter_titles: List[str]
    chapters: List[dict]
    chapter_index: int

    # === 最终输出 ===
    complete_novel: str
    current_step: str
    output_dir: str
