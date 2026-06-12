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
    thinking: str = Field(description="基于用户需求构思主线情节与结构")
    outline: str = Field(description="故事大纲。按需展开，可后续扩写。建议包含：主线情节(起承转合)、核心冲突、情感线、高潮、结局。篇幅不限，根据故事复杂度自行决定。后续可通过编辑模式扩写补充。")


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


# ============================================================
# 审查Agent (依赖 chapter_content + world_setting + detailed_outline + character_cards)
# ============================================================
class ChapterReviewTool(BaseModel):
    """6维度严苛审查，平均分<8则退回重写"""
    thinking: str = Field(description="逐维度分析本章质量")

    # 六个维度 1-10分
    hook_score: int = Field(description="一、钩子-过程-落点闭环 (1-10): 开篇悬念/过程紧凑/结尾下钩")
    info_score: int = Field(description="二、信息增量与叙事效率 (1-10): 有效推进/无注水/节奏密度")
    emotion_score: int = Field(description="三、情绪曲线与即时爽感 (1-10): 微情绪单元/爽点兑现/情绪基调到位")
    structure_score: int = Field(description="四、单章微戏剧结构 (1-10): 目标冲突/行动反应/局势变化")
    detail_score: int = Field(description="五、细节与文笔 (1-10): 视点清晰/场景演示/无水分冗余")
    consistency_score: int = Field(description="六、一致性与人工率 (1-10): 动机合理/无世界观冲突/不似AI所写")

    passed: bool = Field(description="平均分是否≥8，通过审查")
    overall_comment: str = Field(description="总体评价(刻薄严厉)")
    improvement_suggestions: str = Field(description="具体改进指令(若不通过则必须详细列出每项问题及修改要求)")
