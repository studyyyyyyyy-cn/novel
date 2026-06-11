"""
L4 大纲生成 Agent

依赖: 仅 user_story
工具: OutlineTool
"""
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import OutlineTool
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


def run_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """大纲Agent: 仅根据用户需求生成故事大纲"""
    logger = get_logger()
    user_story = state["user_story"]

    logger.log("大纲Agent", "使用 OutlineTool 生成大纲...")

    system = SystemMessage(content=f"""你是一位资深小说作家。

请使用你的【OutlineTool】工具：
1. 在 thinking 中分析核心冲突、主线走向、结局设计
2. 在 outline 中输出完整故事大纲

大纲含：主线情节(起承转合)/核心冲突/情感线/高潮/结局，约500-800字。

用户需求：{user_story}""")

    result = _safe_invoke(llm, OutlineTool,
                          [system, HumanMessage(content="请生成故事大纲。")],
                          "大纲Agent")
    if isinstance(result, OutlineTool):
        outline = result.outline
    else:
        outline = str(result)

    logger.log("大纲Agent", f"完成: {len(outline)}字")

    return {"outline": outline, "current_step": "outline_agent"}
