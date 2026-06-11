"""
L4 章节生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import ChapterTool
from stream_utils import safe_stream_invoke
from config import create_chapter_llm
from logger import get_logger


def run_chapter_agent(state: NovelState, llm=None) -> dict:
    logger = get_logger()
    chapter_llm = create_chapter_llm()

    plans = state.get("plans", [])
    chapter_idx = state.get("chapter_index", 0)
    for p in plans:
        if p.get("type") == "chapter" and p.get("status") == "pending":
            chapter_idx = p.get("chapter_index", chapter_idx); break

    chapter_count = state.get("chapter_count", 8)
    detailed_outline = state.get("detailed_outline", "")
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])
    chapters = state.get("chapters", [])

    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev: prev_content = prev[-1].get("content", "")[-400:]

    system = SystemMessage(content=f"""你是专业小说作家。创作第{chapter_idx+1}章(共{chapter_count}章)。

使用 ChapterTool:
- thinking: 简要思考(1-2句)
- chapter_title: 标题
- chapter_content: 正文，3000字左右，文笔流畅

【世界观】{world_setting[:300]}
【大纲】{outline[:300]}
【人物】{chars_summary}
【细纲】{detailed_outline[:1000]}
用户需求: {state['user_story']}""")

    messages = [system]
    if prev_content:
        messages.append(HumanMessage(content=f"【上一章结尾】\n...{prev_content}"))

    review_feedback = state.get("review_feedback", "")
    if review_feedback:
        messages.append(HumanMessage(content=f"⚠ 上一版未通过审查，必须逐条改进:\n\n{review_feedback}"))
        state["review_feedback"] = ""

    messages.append(HumanMessage(content=f"撰写第{chapter_idx+1}章，3000字左右。"))

    chapter_title = f"第{chapter_idx+1}章"
    chapter_content = ""

    for attempt in range(3):
        logger.log("章节Agent", f"第{chapter_idx+1}章 流式生成{' (重试)' if attempt>0 else ''}...")
        result, ok = safe_stream_invoke(chapter_llm, ChapterTool, messages,
                                         f"📖 第{chapter_idx+1}/{chapter_count}章 生成中...",
                                         fallback_key="chapter_content")
        if ok:
            chapter_title = result.chapter_title or chapter_title
            chapter_content = result.chapter_content or ""
        else:
            chapter_content = str(result)

        if chapter_content and len(chapter_content) >= 500:
            break
        else:
            logger.log("章节Agent", f"重试{attempt+1}/3 ({len(chapter_content)}字)")
            if attempt < 2:
                messages.append(HumanMessage(content="上一轮内容为空或过短，请重新生成完整章节，3000字左右。"))

    volume_num = _infer_volume(chapter_idx, state.get("volume_outline", ""),
                               state.get("chapter_count", 8))
    updated = [c for c in chapters if c.get("index") != chapter_idx]
    updated.append({"index": chapter_idx, "volume": volume_num,
                    "title": chapter_title, "content": chapter_content})

    logger.log("章节Agent", f"完成: 《{chapter_title}》{len(chapter_content)}字 (卷{volume_num})")
    return {"chapters": updated, "current_step": "chapter_agent"}


def _infer_volume(chapter_idx, volume_outline, chapter_count):
    if not volume_outline: return 1
    import re
    vol_count = len(re.findall(r'第[一二三四五六七八九十\d]+卷|卷[一二三四五六七八九十\d]+', volume_outline))
    if vol_count < 2: return 1
    per_vol = max(1, chapter_count // vol_count)
    return min(vol_count, (chapter_idx // per_vol) + 1)
