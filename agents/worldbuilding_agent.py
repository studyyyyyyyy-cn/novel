"""
L4 世界观生成 Agent

依赖: 仅 user_story
工具: WorldSettingTool
"""
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import WorldSettingTool
from logger import get_logger

_structured_output_supported = True


def _safe_invoke(llm, schema, messages, agent_name):
    global _structured_output_supported
    if _structured_output_supported:
        try:
            return llm.with_structured_output(schema).invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(agent_name, "结构化输出不支持，降级")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_worldbuilding_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """世界观Agent: 仅根据用户需求生成世界观设定"""
    logger = get_logger()
    user_story = state["user_story"]

    logger.log("世界观Agent", "使用 WorldSettingTool 生成世界观...")

    system = SystemMessage(content=f"""你是一位资深世界观架构师。

请使用你的【WorldSettingTool】工具：
1. 在 thinking 中分析故事需要的世界观元素
2. 在 world_setting 中输出完整世界观设定

设定应涵盖：时代背景、地理环境、社会结构、势力分布、特殊规则/力量体系。约500-800字。

用户需求：{user_story}""")

    result = _safe_invoke(llm, WorldSettingTool,
                          [system, HumanMessage(content="请生成世界观设定。")],
                          "世界观Agent")
    if isinstance(result, WorldSettingTool):
        world_setting = result.world_setting
    else:
        world_setting = str(result)

    logger.log("世界观Agent", f"完成: {len(world_setting)}字")

    return {
        "world_setting": world_setting,
        "current_step": "worldbuilding_agent",
    }
