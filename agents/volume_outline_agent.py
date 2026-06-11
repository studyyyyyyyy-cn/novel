"""
L4 卷纲生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import VolumeOutlineTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_volume_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])

    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    logger.log("卷纲Agent", "流式生成中...")

    system = SystemMessage(content=f"""你是资深小说策划编辑。使用 VolumeOutlineTool。至少2卷。
每卷含：卷标题/核心事件/章节范围/人物发展/情感推进/悬念设计。

【世界观】{world_setting[:800]}
【大纲】{outline[:1200]}
【人物】{chars_summary}
用户需求：{state['user_story']}""")

    result, ok = safe_stream_invoke(llm, VolumeOutlineTool,
                                     [system, HumanMessage(content="请生成分卷规划(至少2卷)。")],
                                     "📚 卷纲Agent 生成中...",
                                     fallback_key="volume_outline")
    volume_outline = result.volume_outline if ok else str(result)
    logger.log("卷纲Agent", f"完成: {len(volume_outline)}字")
    return {"volume_outline": volume_outline, "current_step": "volume_outline_agent"}
