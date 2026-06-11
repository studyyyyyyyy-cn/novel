"""
L4 细纲生成 Agent — 流式输出
"""
import re
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import DetailedOutlineTool, ChapterCountTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_detailed_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    volume_outline = state.get("volume_outline", "")
    cards = state.get("character_cards", [])
    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    # 工具1: 细纲
    logger.log("细纲Agent", "工具1/2: 流式生成细纲...")
    system = SystemMessage(content=f"""你是资深小说策划编辑。使用 DetailedOutlineTool。
每章含：标题/核心事件/人物发展/情感推进。每章目标3000字。

【世界观】{world_setting[:600]}
【人物】{chars_summary}
【卷纲】{volume_outline[:1200]}
用户需求：{state['user_story']}""")

    r1, ok1 = safe_stream_invoke(llm, DetailedOutlineTool,
                                  [system, HumanMessage(content="请展开细纲。")],
                                  "📝 细纲Agent 生成中...",
                                  fallback_key="detailed_outline")
    detailed_outline = r1.detailed_outline if ok1 else str(r1)
    logger.log("细纲Agent", f"工具1完成: {len(detailed_outline)}字")

    # 工具2: 章节数
    logger.log("细纲Agent", "工具2/2: 决定章节数...")
    prompt = f"使用 ChapterCountTool 决定章节数(3-15)。细纲: {detailed_outline[:1500]}"
    r2, ok2 = safe_stream_invoke(llm, ChapterCountTool,
                                  [HumanMessage(content=prompt)],
                                  "🔢 章节数决策...",
                                  fallback_key="chapter_count")
    if ok2:
        chapter_count = max(3, min(15, r2.chapter_count))
    else:
        nums = re.findall(r'\d+', str(r2))
        chapter_count = max(3, min(15, int(nums[0]) if nums else 8))
    logger.log("细纲Agent", f"工具2完成: {chapter_count}章")

    return {"detailed_outline": detailed_outline, "chapter_count": chapter_count,
            "current_step": "detailed_outline_agent"}
