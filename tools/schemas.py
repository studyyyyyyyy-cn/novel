"""
各 Agent 的工具 Schema — 严格依赖链，每级必须遵循前级设定不得冲突

依赖链:
  WorldBuilding:  user_story → world_setting (仅背景/历史，不含剧情)
  Outline:        user_story + world_setting → outline (必须与世界观一致)
  Character:      world_setting + outline → character_cards (必须存在于世界观内)
  VolumeOutline:  world_setting + outline + character_cards → volume_outline (≥2卷，忠于大纲)
  DetailedOutline: world_setting + outline + volume_outline + character_cards → detailed_outline (展开细纲)
  Chapter:        detailed_outline + character_cards + world_setting + outline + event_memory → chapter (完整正文)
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
    thinking: str = Field(description="分析用户需求中的世界观背景元素（时代、地理、历史、社会、文化、规则）")
    world_setting: str = Field(
        description="完整世界观背景设定。只包含：时代背景、地理环境、历史沿革、社会结构、势力分布、文化习俗、特殊规则/力量体系。"
        "不包含：主线剧情走向、主角成长路线、后续事件发展规划、故事结局方向。纯粹是世界的静态背景板。"
        "篇幅根据故事复杂度自行决定。"
    )


# ============================================================
# 大纲Agent (仅依赖 user_story)
# ============================================================
class OutlineTool(BaseModel):
    thinking: str = Field(description="基于用户需求和世界观设定，构思主线情节与结构。必须检查与世界观的一致性。")
    outline: str = Field(
        description="故事大纲。必须严格遵循已有的世界观设定，不得与之有任何冲突。"
        "只写故事走向和核心冲突，不重述世界观。保持概括性，给后续细纲留拓展空间。"
        "含：主线走向、核心冲突、关键转折、结局方向。"
        "所有设定（地点、势力、规则、历史事件等）须与世界观一致。"
    )


# ============================================================
# 人物Agent (依赖 world_setting + outline)
# ============================================================
class CharacterCardTool(BaseModel):
    thinking: str = Field(description="分析世界观和大纲，构思人物。必须确认每个角色与世界观设定一致。")
    character_cards: str = Field(
        description="所有人物卡片的Markdown文档。每个人物以'## 身份_姓名'的二级标题开头。"
        "至少3个主要人物，至多8个。每个卡片含: 基本信息/性格特点/背景故事/核心动机/关系网/成长弧线。"
        "所有角色的出生地、所属势力、能力等级必须与世界观设定一致，不得编造。"
        "示例: ## 主角_萧逸\\n\\n### 基本信息\\n- 姓名: 萧逸\\n- 年龄: 25\\n..."
    )


# ============================================================
# 新增人物Agent (依赖 user_input + world_setting + outline + existing_characters)
# ============================================================
class SingleCharacterTool(BaseModel):
    thinking: str = Field(description="分析用户描述、世界观和大纲中已有角色，设计新角色的定位、关系和成长弧线。必须确认与已有设定无冲突。")
    character_card: str = Field(
        description="单个人物卡片的Markdown文档。以'## 身份_姓名'的二级标题开头。"
        "含: 基本信息（姓名/年龄/身份/所属势力/活动区域）/ 性格特点 / 背景故事 / 核心动机 / 关系网（与已有角色的关系）/ 成长弧线。"
        "所有设定必须与世界观和大纲严格一致，不得编造不存在的地点/势力/规则。"
        "示例: ## 反派_暗影剑客\\n\\n### 基本信息\\n- 姓名: 墨渊\\n- 年龄: 32\\n- 身份: 铁墓城暗杀组织「影蛛」核心成员\\n..."
    )


# ============================================================
# 卷纲Agent (依赖 world_setting + outline + character_cards, 2卷+)
# ============================================================
class VolumeOutlineTool(BaseModel):
    thinking: str = Field(description="分析大纲、人物和世界观，制定分卷方案。必须确认每卷与世界观和大纲一致。")
    volume_outline: str = Field(
        description="分卷规划。必须≥2卷。每卷含: 卷标题/核心事件/章节范围/人物发展/情感推进。"
        "卷中所有地点、势力、事件必须与世界观和大纲一致，不得偏离主线。"
    )


# ============================================================
# 细纲Agent (依赖 world_setting + outline + volume_outline + character_cards)
# ============================================================
class DetailedOutlineTool(BaseModel):
    thinking: str = Field(description="基于世界观、大纲、卷纲和人物，展开每章详细规划。必须确认一致性。")
    detailed_outline: str = Field(
        description="按卷+章划分的详细写作规划。每章含: 标题/核心事件/人物发展/情感推进。"
        "所有细节必须与世界观、大纲、卷纲一致，不得使用不存在的地名/势力名/角色。"
    )


class ChapterCountTool(BaseModel):
    thinking: str = Field(description="根据细纲分析最优章节数")
    chapter_count: int = Field(description="建议章节数(3-15)")


# ============================================================
# 章节Agent (依赖 detailed_outline + character_cards + world_setting + outline)
# ============================================================
class ChapterTool(BaseModel):
    thinking: str = Field(description="回顾所有设定文档（世界观/大纲/细纲/人物），确认本章内容与全部一致")
    chapter_title: str = Field(description="本章标题")
    chapter_content: str = Field(description="本章完整正文，3000字左右。所有细节（地名/势力/规则/人物行为）必须与世界观、大纲、细纲、人物设定严格一致。")

