"""
L4 世界观生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import WorldSettingTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_worldbuilding_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    logger.log("世界观Agent", "流式生成中...")

    outline = state.get("outline", "")
    outline_hint = f"\n【已生成的大纲，确保世界观与之一致】\n{outline[:800]}" if outline else ""

    system = SystemMessage(content=f"""你是资深世界观架构师。使用 WorldSettingTool。
涵盖：时代背景、地理环境、社会结构、势力分布、特殊规则。约500-800字。
用户需求：{state['user_story']}{outline_hint}""")

    result, ok = safe_stream_invoke(llm, WorldSettingTool,
                                     [system, HumanMessage(content="请生成世界观设定。")],
                                     "🌍 世界观Agent 生成中...",
                                     fallback_key="world_setting")
    world_setting = result.world_setting if ok else str(result)
    logger.log("世界观Agent", f"完成: {len(world_setting)}字")
    return {"world_setting": world_setting, "current_step": "worldbuilding_agent"}
