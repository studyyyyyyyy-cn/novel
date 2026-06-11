"""
L4 世界观生成 Agent

拥有工具：
- WorldSettingTool:  生成故事世界观设定（时代背景、地理、势力格局）
- CharacterProfilesTool: 生成主要人物档案（3-5人）
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from tools.schemas import WorldSettingTool, CharacterProfilesTool
from logger import get_logger


# 全局标志
_structured_output_supported = True


def _safe_invoke(llm, schema, messages, agent_name):
    """安全的结构化输出调用，不支持时降级"""
    global _structured_output_supported
    if _structured_output_supported:
        try:
            return llm.with_structured_output(schema).invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(agent_name, "结构化输出不支持，降级为普通调用")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_worldbuilding_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """世界观Agent：依次使用两个工具生成世界观和人物设定"""
    logger = get_logger()
    user_story = state["user_story"]

    # ---- 工具1: WorldSettingTool ----
    logger.log("世界观Agent", "工具1/2: 生成世界观设定...")

    sys1 = SystemMessage(content="""你是一位资深的世界观架构师，专精于为小说构建引人入胜的世界观。

请使用你的【WorldSettingTool】工具：
1. 先在 thinking 中分析故事需要的世界观元素
2. 再在 world_setting 中输出完整设定

设定应涵盖：
- 时代背景（古代/现代/未来？具体年代特征）
- 地理环境（主要场景在什么地方？城市/乡村/特殊空间？）
- 社会结构（阶层分布、权力格局）
- 势力分布（有哪些重要组织/门派/势力？）
- 特殊规则（是否有异能/武功/科技等特殊设定？）

篇幅约500-800字，文字要有画面感。""")

    msg1 = HumanMessage(content=f"用户需求：{user_story}\n\n请使用 WorldSettingTool 生成世界观设定。")

    r1 = _safe_invoke(llm, WorldSettingTool, [sys1, msg1], "世界观Agent")
    if isinstance(r1, WorldSettingTool):
        world_setting = r1.world_setting
    else:
        world_setting = str(r1)

    logger.log("世界观Agent", f"工具1完成: 世界观 {len(world_setting)}字")

    # ---- 工具2: CharacterProfilesTool ----
    logger.log("世界观Agent", "工具2/2: 生成人物档案...")

    sys2 = SystemMessage(content=f"""你是一位资深的人物塑造专家，擅长设计有深度、有魅力的角色。

请使用你的【CharacterProfilesTool】工具，基于以下世界观来设计人物：

【世界观设定】
{world_setting[:1000]}

在 thinking 中分析故事需要什么类型的角色，然后在 character_profiles 中输出3-5个主要人物档案。

每个人物包括：
- 姓名（要有特色）
- 年龄
- 身份/职业
- 性格特点（优缺点都要有）
- 背景故事（简明扼要的前史）
- 核心动机（TA最想要什么？）
- 与其他角色的关系
- 成长弧线方向（TA在故事中将如何变化？）

人物之间要有化学反应——有盟友、有对手、有情感纠葛。""")

    msg2 = HumanMessage(content=f"用户需求：{user_story}\n\n请使用 CharacterProfilesTool 生成人物档案。")

    r2 = _safe_invoke(llm, CharacterProfilesTool, [sys2, msg2], "世界观Agent")
    if isinstance(r2, CharacterProfilesTool):
        character_profiles = r2.character_profiles
    else:
        character_profiles = str(r2)

    logger.log("世界观Agent", f"工具2完成: 人物档案 {len(character_profiles)}字")

    return {
        "world_setting": world_setting,
        "character_profiles": character_profiles,
        "current_step": "worldbuilding_agent",
    }
