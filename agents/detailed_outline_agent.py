"""
L4 细纲生成 Agent

依赖: world_setting + character_cards + volume_outline
工具: DetailedOutlineTool, ChapterCountTool
"""
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import DetailedOutlineTool, ChapterCountTool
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


def run_detailed_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """细纲Agent: 根据世界观+人物+卷纲展开章节规划"""
    logger = get_logger()
    user_story = state["user_story"]
    world_setting = state.get("world_setting", "")
    volume_outline = state.get("volume_outline", "")
    cards = state.get("character_cards", [])
    target_words = state.get("target_word_count", 10000)

    chars_summary = "\n".join(
        f"- {c.get('identity','')}_{c.get('name','')}" for c in cards
    )

    # 工具1: 生成细纲
    logger.log("细纲Agent", "工具1/2: 展开章节写作规划...")

    system = SystemMessage(content=f"""你是一位资深小说策划编辑。

请使用你的【DetailedOutlineTool】工具展开细纲。

每章需包含：章节标题/核心事件/人物发展/情感推进/预估字数。

参考：
【世界观】{world_setting[:800]}
【人物】{chars_summary}
【卷纲】{volume_outline[:1500]}
目标总字数: {target_words}。用户需求：{user_story}""")

    r1 = _safe_invoke(llm, DetailedOutlineTool,
                      [system, HumanMessage(content="请展开细纲。")], "细纲Agent")
    if isinstance(r1, DetailedOutlineTool):
        detailed_outline = r1.detailed_outline
    else:
        detailed_outline = str(r1)

    logger.log("细纲Agent", f"工具1完成: {len(detailed_outline)}字")

    # 工具2: 决定章节数
    logger.log("细纲Agent", "工具2/2: 决定章节数...")
    prompt = f"""请使用【ChapterCountTool】决定章节数量(3-15)。

细纲: {detailed_outline[:2000]}"""
    r2 = _safe_invoke(llm, ChapterCountTool, [HumanMessage(content=prompt)], "细纲Agent")
    if isinstance(r2, ChapterCountTool):
        chapter_count = max(3, min(15, r2.chapter_count))
    else:
        import re
        nums = re.findall(r'\d+', str(r2))
        chapter_count = max(3, min(15, int(nums[0]) if nums else 8))

    logger.log("细纲Agent", f"工具2完成: {chapter_count}章")

    return {
        "detailed_outline": detailed_outline,
        "chapter_count": chapter_count,
        "current_step": "detailed_outline_agent",
    }
