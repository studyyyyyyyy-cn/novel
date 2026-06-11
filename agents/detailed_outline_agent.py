"""
L4 细纲生成 Agent

拥有工具：
- DetailedOutlineTool:  展开章节写作规划
- ChapterCountTool:     决定最优章节数量（3-8章）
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
            get_logger().log(agent_name, "结构化输出不支持，降级为普通调用")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_detailed_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """细纲Agent：使用 DetailedOutlineTool + ChapterCountTool 生成细纲和章节数"""
    logger = get_logger()
    user_story = state["user_story"]
    outline = state.get("outline", "")
    world_setting = state.get("world_setting", "")
    character_profiles = state.get("character_profiles", "")
    target_words = state.get("target_word_count", 5000)

    # ---- 工具1: DetailedOutlineTool ----
    logger.log("细纲Agent", "工具1/2: 展开章节写作规划...")

    system = SystemMessage(content=f"""你是一位资深小说策划编辑，擅长将故事大纲展开为详细的章节写作规划。

请使用你的【DetailedOutlineTool】工具：
1. 在 thinking 中分析如何将大纲分解为最优的章节结构
2. 在 detailed_outline 中输出每章的详细规划

素材：
【世界观】{world_setting[:800]}
【人物】{character_profiles[:800]}
【大纲】{outline[:1500]}

细纲中每章需包含：
- 章节标题（有吸引力）
- 核心事件（本章发生什么）
- 人物发展节点（角色在本章的成长/变化）
- 情感线推进（关系如何发展）
- 预估字数分配（总目标{target_words}字）

章节划分要合理，每章有完整的情节弧线。""")

    msg1 = HumanMessage(content=f"用户需求：{user_story}\n\n请使用 DetailedOutlineTool 展开细纲。")

    r1 = _safe_invoke(llm, DetailedOutlineTool, [system, msg1], "细纲Agent")
    if isinstance(r1, DetailedOutlineTool):
        detailed_outline = r1.detailed_outline
    else:
        detailed_outline = str(r1)

    logger.log("细纲Agent", f"工具1完成: 细纲 {len(detailed_outline)}字")

    # ---- 工具2: ChapterCountTool ----
    logger.log("细纲Agent", "工具2/2: 决定章节数量...")

    prompt = f"""请使用你的【ChapterCountTool】工具，根据细纲决定最优章节数量（3-8章）。

细纲内容：
{detailed_outline[:2000]}

在 thinking 中分析章节划分的逻辑，然后在 chapter_count 中输出一个3-8之间的整数。"""

    r2 = _safe_invoke(llm, ChapterCountTool, [HumanMessage(content=prompt)], "细纲Agent")
    if isinstance(r2, ChapterCountTool):
        chapter_count = max(3, min(8, r2.chapter_count))
    else:
        # 从文本中提取数字
        import re
        nums = re.findall(r'\d+', str(r2))
        chapter_count = int(nums[0]) if nums else 5
        chapter_count = max(3, min(8, chapter_count))

    logger.log("细纲Agent", f"工具2完成: {chapter_count} 章")

    return {
        "detailed_outline": detailed_outline,
        "chapter_count": chapter_count,
        "current_step": "detailed_outline_agent",
    }
