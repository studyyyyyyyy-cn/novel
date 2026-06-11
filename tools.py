"""
小说生成的结构化输出 Schema 定义

使用 Pydantic BaseModel 定义 LLM 结构化输出的格式。
通过 llm.with_structured_output(Schema) 直接获取类型化响应。

每个 Schema 包含：
- thinking: ReAct 模式的【思考】过程
- 对应的生成内容字段

（已简化：移除 ReflectionOutput）
"""

from pydantic import BaseModel, Field


# ============================================================
# Schema 1: 大纲生成输出
# ============================================================
class OutlineOutput(BaseModel):
    """大纲生成的结构化输出"""
    thinking: str = Field(
        description="【ReAct-思考】分析用户需求，构思故事类型、背景设定、人物关系、核心冲突、高潮和结局方向。"
    )
    outline: str = Field(
        description="【大纲正文】完整的小说大纲，包括：1)故事背景 2)主要人物(3-5人含性格特点) 3)主线情节发展 4)核心冲突 5)高潮设计 6)结局方向。约500-800字。"
    )


# ============================================================
# Schema 2: 细纲生成输出
# ============================================================
class DetailedOutlineOutput(BaseModel):
    """细纲生成的结构化输出"""
    thinking: str = Field(
        description="【ReAct-思考】分析已确认的大纲，构思如何将故事分解为多个章节，确定每章的核心事件和人物发展节奏。"
    )
    detailed_outline: str = Field(
        description="【细纲正文】按章节划分的详细写作规划。每章包含：章节标题、核心事件、人物发展节点、情感线推进、预估字数分配（目标约10000字）。"
    )


# ============================================================
# Schema 3: 章节生成输出
# ============================================================
class ChapterOutput(BaseModel):
    """章节生成的结构化输出"""
    thinking: str = Field(
        description="【ReAct-思考】回顾细纲中本章的写作要点，考虑与前章的连贯性，构思本章的开场、发展和结尾。"
    )
    chapter_title: str = Field(
        description="本章标题"
    )
    chapter_content: str = Field(
        description="【章节正文】本章完整内容，包含环境描写、对白、情节推进和情感表达。"
    )
