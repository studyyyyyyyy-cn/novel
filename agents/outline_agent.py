"""
L4 大纲生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import OutlineTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    logger.log("大纲Agent", "流式生成中...")

    system = SystemMessage(content=f"""你是资深小说作家。使用 OutlineTool。
含：主线情节(起承转合)/核心冲突/情感线/高潮/结局。约500-800字。
用户需求：{state['user_story']}""")

    result, ok = safe_stream_invoke(llm, OutlineTool,
                                     [system, HumanMessage(content="请生成故事大纲。")],
                                     "📋 大纲Agent 生成中...",
                                     fallback_key="outline")
    outline = result.outline if ok else str(result)
    logger.log("大纲Agent", f"完成: {len(outline)}字")
    return {"outline": outline, "current_step": "outline_agent"}
