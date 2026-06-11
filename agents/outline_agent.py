"""
L4 大纲生成 Agent

拥有工具：
- OutlineTool:  基于世界观和人物生成完整故事大纲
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
            get_logger().log(agent_name, "结构化输出不支持，降级为普通调用")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """大纲Agent：使用 OutlineTool 生成完整故事大纲"""
    logger = get_logger()
    user_story = state["user_story"]
    world_setting = state.get("world_setting", "")
    character_profiles = state.get("character_profiles", "")

    logger.log("大纲Agent", "使用 OutlineTool 生成故事大纲...")

    system = SystemMessage(content=f"""你是一位资深小说作家，擅长将世界观和人物编织成引人入胜的故事。

请使用你的【OutlineTool】工具：
1. 在 thinking 中分析：核心冲突、主线走向、情感线推进、高潮和结局设计
2. 在 outline 中输出完整大纲

你需要基于以下素材来创作大纲：

【世界观设定】
{world_setting[:1500]}

【人物档案】
{character_profiles[:1500]}

大纲要包含：
- 主线情节的起承转合（4个阶段的明确内容）
- 核心冲突的升级路径（冲突如何一步步加剧）
- 情感线的推进节奏（关系如何发展变化）
- 高潮场景设计（最精彩的部分是什么）
- 结局方向（如何收尾）

约500-800字，确保故事有爽文节奏，情感线自然推进到圆满结局。""")

    msg = HumanMessage(content=f"用户需求：{user_story}\n\n请使用 OutlineTool 生成故事大纲。")

    result = _safe_invoke(llm, OutlineTool, [system, msg], "大纲Agent")
    if isinstance(result, OutlineTool):
        outline = result.outline
    else:
        outline = str(result)

    logger.log("大纲Agent", f"完成: 大纲 {len(outline)}字")

    return {
        "outline": outline,
        "current_step": "outline_agent",
    }
