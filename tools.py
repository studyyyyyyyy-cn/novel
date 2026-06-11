"""
小说生成的结构化输出 Schema 定义

使用 Pydantic BaseModel 定义 LLM 结构化输出的格式。
通过 llm.with_structured_output(Schema) 直接获取类型化响应，
避免了 @tool 装饰器 + bind_tools 的 Pydantic 兼容性问题。

每个 Schema 包含：
- thinking: ReAct 模式的【思考】过程
- 对应的生成内容字段

这实现了 ReAct 模式：Think(思考) → Act(输出结构化内容)
"""

from pydantic import BaseModel, Field


# ============================================================
# Schema 1: 大纲生成输出
# ============================================================
class OutlineOutput(BaseModel):
    """大纲生成的结构化输出

    ReAct 流程：
    - Think: thinking 字段捕获推理过程
    - Act: outline 字段承载生成结果
    """
    thinking: str = Field(
        description="【ReAct-思考】分析用户需求，构思故事类型、背景设定、人物关系、核心冲突、高潮和结局方向。先充分思考，再输出大纲。"
    )
    outline: str = Field(
        description="【大纲正文】完整的小说大纲，包括：1)故事背景 2)主要人物(3-5人含性格特点) 3)主线情节发展(起承转合) 4)核心冲突 5)高潮设计 6)结局方向。约500-800字。"
    )


# ============================================================
# Schema 2: 细纲生成输出
# ============================================================
class DetailedOutlineOutput(BaseModel):
    """细纲生成的结构化输出"""
    thinking: str = Field(
        description="【ReAct-思考】分析已确认的大纲，构思如何将故事分解为多个章节，确定每章的核心事件、人物发展节点和情感推进节奏。"
    )
    detailed_outline: str = Field(
        description="【细纲正文】按章节划分的详细写作规划。每章必须包含：章节标题、本章核心事件、人物发展节点、情感线推进、预估字数分配（目标总字数10000字）。章节划分要合理，建议4-7章。"
    )


# ============================================================
# Schema 3: 章节生成输出
# ============================================================
class ChapterOutput(BaseModel):
    """章节生成的结构化输出"""
    thinking: str = Field(
        description="【ReAct-思考】回顾细纲中本章的写作要点，考虑与前章的连贯性，构思本章的开场、发展和结尾。如有反思意见需针对性改进。"
    )
    chapter_title: str = Field(
        description="本章标题，应吸引读者且概括本章核心内容"
    )
    chapter_content: str = Field(
        description="【章节正文】本章的完整内容，包含生动的环境描写、自然的对白、有力的情节推进和细腻的情感表达。严格按细纲规划的字数撰写。"
    )


# ============================================================
# Schema 4: 反思输出（用于反思节点）
# ============================================================
class ReflectionOutput(BaseModel):
    """反思/审查的结构化输出"""
    verdict: str = Field(
        description="审查判定：'通过' 或 '不通过'"
    )
    issues: str = Field(
        description="发现的具体问题。如果通过则为'无'。"
    )
    suggestions: str = Field(
        description="具体的改进建议。如果通过则为'无'。"
    )
