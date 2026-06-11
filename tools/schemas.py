"""
各 Agent 的工具 Schema（Pydantic 结构化输出）

Agent 专属工具集：
- 世界观Agent:   WorldSettingTool, CharacterProfilesTool
- 大纲Agent:     OutlineTool
- 卷纲Agent:     VolumeOutlineTool
- 细纲Agent:     DetailedOutlineTool, ChapterCountTool
- 章节Agent:     ChapterTool
- 规划层:       PlanningOutput
"""

from pydantic import BaseModel, Field


# ============================================================
# L2 规划层 输出
# ============================================================
class PlanItem(BaseModel):
    id: int = Field(description="任务ID（从1开始）")
    type: str = Field(description="任务类型：worldbuilding / outline / volume_outline / detailed_outline / chapter")
    description: str = Field(description="任务描述")
    chapter_index: int = Field(default=-1, description="章节索引（仅chapter类型使用，其他填-1）")


class PlanningOutput(BaseModel):
    """L2 规划层：将用户需求拆解为多个 Plan"""
    thinking: str = Field(description="分析用户需求，制定完整的写作计划")
    plans: list = Field(description="任务计划列表")


# ============================================================
# L4 世界观Agent 工具
# ============================================================
class WorldSettingTool(BaseModel):
    """生成故事世界观设定"""
    thinking: str = Field(description="分析需求中的世界观元素：时代背景、地理环境、社会结构、势力格局")
    world_setting: str = Field(description="完整世界观设定，约500-800字")


class CharacterProfilesTool(BaseModel):
    """生成主要人物档案"""
    thinking: str = Field(description="分析故事需要的人物类型，构思角色性格、背景、动机")
    character_profiles: str = Field(description="3-5个主要人物档案，每人含姓名/年龄/身份/性格/背景/动机/关系/成长方向")


# ============================================================
# L4 大纲Agent 工具
# ============================================================
class OutlineTool(BaseModel):
    """基于世界观生成完整故事大纲"""
    thinking: str = Field(description="基于世界观和人物，构思主线情节、核心冲突、情感线和结局")
    outline: str = Field(description="完整故事大纲，含主线情节/核心冲突/情感线/高潮/结局，约500-800字")


# ============================================================
# L4 卷纲Agent 工具
# ============================================================
class VolumeOutlineTool(BaseModel):
    """基于大纲生成卷纲（分卷规划）"""
    thinking: str = Field(description="分析大纲结构，决定最优分卷方案，每卷包含若干章节")
    volume_outline: str = Field(description="""分卷规划。每卷含：
- 卷标题
- 本卷核心事件
- 包含的章节范围（如第1-3章）
- 本卷的人物发展重点
- 本卷的情感线推进
通常分为2-4卷，每卷3-5章。""")


# ============================================================
# L4 细纲Agent 工具
# ============================================================
class DetailedOutlineTool(BaseModel):
    """展开章节写作规划"""
    thinking: str = Field(description="分析大纲和卷纲，确定每章核心事件和人物发展节点")
    detailed_outline: str = Field(description="按章节划分的详细写作规划，每章含标题/核心事件/人物发展/情感推进/预估字数")


class ChapterCountTool(BaseModel):
    """决定最优章节数量"""
    thinking: str = Field(description="根据细纲内容分析最优章节数量（3-8章）")
    chapter_count: int = Field(description="建议的章节数量（3-8之间）")


# ============================================================
# L4 章节Agent 工具
# ============================================================
class ChapterTool(BaseModel):
    """生成单个章节内容"""
    thinking: str = Field(description="回顾细纲中本章要点，考虑与前章的连贯性，构思本章开场、发展和结尾")
    chapter_title: str = Field(description="本章标题")
    chapter_content: str = Field(description="本章完整正文，文笔流畅，对话自然，情节有力推进")
