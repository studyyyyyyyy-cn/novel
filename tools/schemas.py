"""
各 Agent 的工具 Schema（Pydantic 结构化输出）

每个 Agent 拥有自己专属的工具集：
- 世界观Agent: WorldSettingTool, CharacterProfilesTool
- 大纲Agent:   OutlineTool
- 细纲Agent:   DetailedOutlineTool, ChapterCountTool
- 章节Agent:   ChapterTool
- 规划层:     PlanningOutput
"""

from pydantic import BaseModel, Field


# ============================================================
# L2 规划层 输出
# ============================================================
class PlanItem(BaseModel):
    """单个任务计划"""
    id: int = Field(description="任务ID（从1开始）")
    type: str = Field(description="任务类型：worldbuilding / outline / detailed_outline / chapter")
    description: str = Field(description="任务描述")
    chapter_index: int = Field(default=-1, description="章节索引（仅chapter类型使用，worldbuilding/outline/detailed_outline填-1）")


class PlanningOutput(BaseModel):
    """L2 规划层：将用户需求拆解为多个 Plan"""
    thinking: str = Field(description="分析用户需求，制定完整的写作计划")
    plans: list = Field(description="任务计划列表。注意：必须是 list 类型，包含多个 PlanItem 对象。"
                        "例如 [{'id':1, 'type':'worldbuilding', 'description':'...', 'chapter_index':-1}, ...]")


# ============================================================
# L4 世界观Agent 工具
# ============================================================
class WorldSettingTool(BaseModel):
    """【世界观Agent 工具1】生成故事世界观设定"""
    thinking: str = Field(description="分析用户需求中的世界观元素：时代背景、地理环境、社会结构、势力格局")
    world_setting: str = Field(description="完整的世界观设定，包括：时代背景、地理环境、社会阶层、势力分布、特殊规则/力量体系，约500-800字")


class CharacterProfilesTool(BaseModel):
    """【世界观Agent 工具2】生成主要人物档案"""
    thinking: str = Field(description="分析故事需要的人物类型，构思每个角色的性格、背景、动机和成长弧线")
    character_profiles: str = Field(description="3-5个主要人物档案，每人包括：姓名、年龄、身份、性格特点、背景故事、核心动机、与其他角色的关系、成长方向")


# ============================================================
# L4 大纲Agent 工具
# ============================================================
class OutlineTool(BaseModel):
    """【大纲Agent 工具】基于世界观生成完整故事大纲"""
    thinking: str = Field(description="基于世界观和人物设定，构思主线情节、核心冲突、情感线和结局方向")
    outline: str = Field(description="完整故事大纲，包括：主线情节(起承转合)、核心冲突设计、情感线推进、高潮和结局，约500-800字")


# ============================================================
# L4 细纲Agent 工具
# ============================================================
class DetailedOutlineTool(BaseModel):
    """【细纲Agent 工具1】展开章节写作规划"""
    thinking: str = Field(description="分析大纲，确定最优章节划分，为每章安排核心事件和人物发展节点")
    detailed_outline: str = Field(description="按章节划分的详细写作规划，每章含：章节标题、核心事件、人物发展、情感推进、预估字数")


class ChapterCountTool(BaseModel):
    """【细纲Agent 工具2】决定最优章节数量"""
    thinking: str = Field(description="根据细纲内容分析最优的章节数量（3-8章）")
    chapter_count: int = Field(description="建议的章节数量（3-8之间的整数）")


# ============================================================
# L4 章节Agent 工具
# ============================================================
class ChapterTool(BaseModel):
    """【章节Agent 工具】生成单个章节内容"""
    thinking: str = Field(description="回顾细纲中本章要点，考虑与前章的连贯性，构思本章的开场、发展和结尾")
    chapter_title: str = Field(description="本章标题")
    chapter_content: str = Field(description="本章完整正文内容，文笔流畅，对话自然，情节有力推进")
