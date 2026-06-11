"""
各 Agent 的工具 Schema

依赖链:
  WorldBuilding: user_story → world_setting
  Outline:       user_story → outline
  Character:     world_setting + outline → character_cards
  VolumeOutline: world_setting + outline + character_cards → volume_outline (2卷+)
  DetailedOutline: world_setting + character_cards + volume_outline → detailed_outline
  Chapter:       detailed_outline + character_cards + world_setting + outline → chapter
"""

from pydantic import BaseModel, Field


# ============================================================
# L2 规划层
# ============================================================
class PlanItem(BaseModel):
    id: int = Field(description="任务ID")
    type: str = Field(description="类型: worldbuilding/outline/character/volume_outline/detailed_outline/chapter")
    description: str = Field(description="任务描述")
    chapter_index: int = Field(default=-1)


class PlanningOutput(BaseModel):
    thinking: str = Field(description="分析用户需求")
    plans: list = Field(description="任务计划列表")


# ============================================================
# 世界观Agent (仅依赖 user_story)
# ============================================================
class WorldSettingTool(BaseModel):
    thinking: str = Field(description="分析用户需求中的世界观元素")
    world_setting: str = Field(description="完整世界观设定，约500-800字")


# ============================================================
# 大纲Agent (仅依赖 user_story)
# ============================================================
class OutlineTool(BaseModel):
    thinking: str = Field(description="基于用户需求构思主线情节")
    outline: str = Field(description="完整故事大纲，约500-800字")


# ============================================================
# 人物Agent (依赖 world_setting + outline)
# ============================================================
class CharacterCardTool(BaseModel):
    thinking: str = Field(description="分析世界观和大纲，设计有深度的人物")
    character_cards: str = Field(
        description="所有人物卡片的Markdown文档。每个人物以'## 身份_姓名'的二级标题开头。"
        "至少3个主要人物，至多8个。每个卡片含: 基本信息/性格特点/背景故事/核心动机/关系网/成长弧线。"
        "示例: ## 主角_萧逸\\n\\n### 基本信息\\n- 姓名: 萧逸\\n- 年龄: 25\\n..."
    )


# ============================================================
# 卷纲Agent (依赖 world_setting + outline + character_cards, 2卷+)
# ============================================================
class VolumeOutlineTool(BaseModel):
    thinking: str = Field(description="分析大纲和人物，决定分卷方案(至少2卷)")
    volume_outline: str = Field(description="分卷规划。必须≥2卷，每卷含: 卷标题/核心事件/章节范围/人物发展/情感推进")


# ============================================================
# 细纲Agent (依赖 world_setting + character_cards + volume_outline)
# ============================================================
class DetailedOutlineTool(BaseModel):
    thinking: str = Field(description="基于卷纲和人物，展开每章详细规划")
    detailed_outline: str = Field(description="按卷+章划分的详细写作规划")


class ChapterCountTool(BaseModel):
    thinking: str = Field(description="根据细纲分析最优章节数")
    chapter_count: int = Field(description="建议章节数(3-15)")


# ============================================================
# 章节Agent (依赖 detailed_outline + character_cards + world_setting + outline)
# ============================================================
class ChapterTool(BaseModel):
    thinking: str = Field(description="回顾细纲、人物和世界观，构思本章内容")
    chapter_title: str = Field(description="本章标题")
    chapter_content: str = Field(description="本章完整正文")
