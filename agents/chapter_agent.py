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

    # === 从章纲计划取本章信息（权威来源） ===
    chapter_plan = state.get("chapter_plan", [])
    chapter_count = len(chapter_plan) if chapter_plan else state.get("chapter_count", 5)

    # 取本章的规划
    my_plan = {}
    for p in chapter_plan:
        if p["index"] == chapter_idx:
            my_plan = p; break

    plan_text = my_plan.get("plan_text", "")
    title_hint = my_plan.get("title_hint", "")
    volume_num = my_plan.get("volume", 1)
    volume_name = my_plan.get("volume_name", f"卷{volume_num}")

    detailed_outline = state.get("detailed_outline", "")
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    event_memory = state.get("event_memory", "")
    cards = state.get("character_cards", [])
    chapters = state.get("chapters", [])

    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev: prev_content = prev[-1].get("content", "")[-400:]

    # 构建严格约束的提示词
    title_line = f"（建议标题：{title_hint}）" if title_hint and title_hint != f"第{chapter_idx+1}章" else ""
    plan_block = f"\n【本章细纲规划 — 必须严格遵循】\n{plan_text}\n" if plan_text else ""

    system = SystemMessage(content=f"""你是专业小说作家。创作第{chapter_idx+1}章(共{chapter_count}章)，属于{volume_name}。
{title_line}

使用 ChapterTool:
- thinking: 简要思考(1-2句)
- chapter_title: 章节标题
- chapter_content: 正文，3000字左右，文笔流畅

【世界观】{world_setting[:300]}
【大纲】{outline[:300]}
【人物】{chars_summary}
【事件记忆(全卷事件时序，确保连贯)】{event_memory[:800]}{plan_block}
用户需求: {state['user_story']}""")

    messages = [system]
    if prev_content:
        messages.append(HumanMessage(content=f"【上一章结尾】\n...{prev_content}"))

    # 获取上一版内容（用于修改而非重写）
    prev_version = ""
    prev_ch = next((c for c in chapters if c["index"] == chapter_idx), None)
    if prev_ch:
        prev_version = prev_ch.get("content", "")

    review_feedback = state.get("review_feedback", "")
    if review_feedback:
        if prev_version:
            # 有建议 + 有旧版 → 在旧版基础上修改
            messages.append(HumanMessage(content=f"""以下是需要修改的原文：

---
{prev_version[:3000]}
---

请根据以下修改意见，在原文基础上直接修改（保留好的部分，只改动需要改进的地方）：

{review_feedback}

请输出修改后的完整章节。"""))
        else:
            # 有建议但无旧版 → 按建议重写
            messages.append(HumanMessage(content=f"请根据以下要求撰写:\n\n{review_feedback}"))
        state["review_feedback"] = ""
        messages.append(HumanMessage(content=f"输出第{chapter_idx+1}章的完整内容，3000字左右。"))
    else:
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

    updated = [c for c in chapters if c.get("index") != chapter_idx]
    updated.append({"index": chapter_idx, "volume": volume_num,
                    "title": chapter_title, "content": chapter_content})

    logger.log("章节Agent", f"完成: 《{chapter_title}》{len(chapter_content)}字 ({volume_name})")
    return {"chapters": updated, "current_step": "chapter_agent"}
