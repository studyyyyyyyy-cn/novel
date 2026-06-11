"""
L4 卷纲生成 Agent

拥有工具：
- VolumeOutlineTool:  将大纲展开为分卷规划（大纲→卷纲→细纲→章节）
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from tools.schemas import VolumeOutlineTool
from logger import get_logger

_structured_output_supported = True


def _safe_invoke(llm, schema, messages, agent_name):
    global _structured_output_supported
    if _structured_output_supported:
        try:
            return llm.with_structured_output(schema).invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(agent_name, "结构化输出不支持，降级为普通调用")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_volume_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """卷纲Agent：使用 VolumeOutlineTool 生成分卷规划"""
    logger = get_logger()
    user_story = state["user_story"]
    outline = state.get("outline", "")
    world_setting = state.get("world_setting", "")
    character_profiles = state.get("character_profiles", "")

    logger.log("卷纲Agent", "使用 VolumeOutlineTool 生成分卷规划...")

    system = SystemMessage(content=f"""你是一位资深小说策划编辑，擅长将故事大纲划分为合理的分卷结构。

请使用你的【VolumeOutlineTool】工具：
1. 在 thinking 中分析大纲结构，确定最优的分卷方案
2. 在 volume_outline 中输出完整的卷纲规划

分卷原则：
- 每卷应有完整的叙事弧线（起承转合）
- 通常分为2-4卷，每卷包含3-5章
- 每卷要有明确的主题和核心事件
- 卷与卷之间要有自然的承接和升级

参考素材：
【世界观】{world_setting[:1000]}
【人物】{character_profiles[:1000]}
【大纲】{outline[:2000]}

每卷需要包含：
- 卷标题（要有吸引力）
- 本卷核心事件（这一卷主要讲什么）
- 包含的章节范围预估（如第1-3章）
- 人物发展重点（角色在这一卷的成长）
- 情感线推进（关系在这一卷的变化）
- 高潮和悬念设计

用户需求：{user_story}""")

    msg = HumanMessage(content="请使用 VolumeOutlineTool 生成卷纲。")

    result = _safe_invoke(llm, VolumeOutlineTool, [system, msg], "卷纲Agent")
    if isinstance(result, VolumeOutlineTool):
        volume_outline = result.volume_outline
    else:
        volume_outline = str(result)

    logger.log("卷纲Agent", f"完成: 卷纲 {len(volume_outline)}字")

    return {
        "volume_outline": volume_outline,
        "current_step": "volume_outline_agent",
    }
