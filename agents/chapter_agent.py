"""
L4 章节生成 Agent — 流式输出

依赖: detailed_outline + character_cards + world_setting + outline
必须严格遵循所有已有文档，不得有任何冲突。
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

    my_plan = {}
    for p in chapter_plan:
        if p["index"] == chapter_idx:
            my_plan = p; break

    plan_text = my_plan.get("plan_text", "")
    title_hint = my_plan.get("title_hint", "")
    volume_num = my_plan.get("volume", 1)
    volume_name = my_plan.get("volume_name", f"卷{volume_num}")

    # === 所有依赖文档（全文，不截断） ===
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])
    chapters = state.get("chapters", [])
    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}"
                              for c in cards)

    # 按卷细纲：优先取当前卷，回退到拼接版
    detailed_outlines = state.get("detailed_outlines", {})
    vol_outline = detailed_outlines.get(volume_num, "") if detailed_outlines else ""
    if not vol_outline:
        vol_outline = state.get("detailed_outline", "")

    # 前卷细纲参考（第2卷及以后才需要）
    from outline_parser import get_previous_volumes_outlines
    prev_vol_outlines = get_previous_volumes_outlines(detailed_outlines, volume_num)

    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev: prev_content = prev[-1].get("content", "")[-500:]

    # 构建严格约束的提示词
    title_line = f"（建议标题：{title_hint}）" if title_hint and title_hint != f"第{chapter_idx+1}章" else ""
    plan_block = f"\n【本章细纲规划 — 必须严格遵循】\n{plan_text}\n" if plan_text else ""

    # 依赖文档块
    ws_block = _doc("世界观设定", world_setting,
        "本章中出现的所有地点、势力、规则必须与世界观一致。")
    ol_block = _doc("故事大纲", outline,
        "本章必须在大纲主线框架内推进剧情。")
    dl_block = _doc(f"细纲（第{volume_num}卷）", vol_outline,
        "本章内容必须严格遵循当前卷细纲规划。")
    ch_block = _doc("人物", chars_summary,
        "只能使用以上已有角色，不可新增重要角色。")

    # 前卷细纲作为参考（告知已完成剧情，避免重复/矛盾）
    prev_block = ""
    if prev_vol_outlines:
        prev_block = f"""
══════════════════════════════════════
【前卷细纲参考 — 已完成剧情，避免重复、矛盾，确保衔接】
{prev_vol_outlines}
══════════════════════════════════════
注意：前卷已写完。本章不能重复前卷情节，必须承接已有状态。"""

    system = SystemMessage(content=f"""你是专业小说作家。创作第{chapter_idx+1}章(共{chapter_count}章)，属于{volume_name}。
{title_line}

使用 ChapterTool:
- thinking: 简要构思本章（1-2句，确认与所有设定一致）
- chapter_title: 章节标题
- chapter_content: 正文，3000字左右，文笔流畅

{ws_block}

{ol_block}

{dl_block}
{prev_block}

{ch_block}
{plan_block}

用户需求: {state['user_story']}

══════════════════════════════════════
【严禁 — 以下行为将导致重写】
══════════════════════════════════════
1. 使用世界观中不存在的地名、势力名、物品名
2. 人物能力超越世界观力量体系设定的上限
3. 与细纲规划的事件走向矛盾
4. 与前面章节已发生的事实冲突（时间线、人物状态等）
5. 未经人物卡片定义擅自引入重要新角色
6. 偏离大纲主线的无关情节""")

    messages = [system]
    if prev_content:
        messages.append(HumanMessage(content=f"【上一章结尾（确保衔接）】\n...{prev_content}"))

    # 获取上一版内容（用于修改而非重写）
    prev_version = ""
    prev_ch = next((c for c in chapters if c["index"] == chapter_idx), None)
    if prev_ch:
        prev_version = prev_ch.get("content", "")

    edit_feedback = state.get("edit_feedback", "")
    review_feedback = state.get("review_feedback", "")
    combined_feedback = edit_feedback
    if review_feedback and not edit_feedback:
        combined_feedback = review_feedback
    elif review_feedback and edit_feedback:
        combined_feedback = f"{edit_feedback}\n\n【审查意见】\n{review_feedback}"

    if combined_feedback:
        edit_feedback = combined_feedback
    if edit_feedback:
        if prev_version:
            messages.append(HumanMessage(content=f"""以下是需要修改的原文：

---
{prev_version[:3000]}
---

请根据以下修改意见，在原文基础上直接修改（保留好的部分，只改动需要改进的地方）：

{edit_feedback}

【重要】修改时仍然必须遵守上述所有设定约束。输出修改后的完整章节。"""))
        else:
            messages.append(HumanMessage(content=f"请根据以下要求和所有设定约束撰写:\n\n{edit_feedback}"))
        state.pop("edit_feedback", None)
        state.pop("review_feedback", None)
        messages.append(HumanMessage(content=f"输出第{chapter_idx+1}章的完整内容，3000字左右。"))
    else:
        messages.append(HumanMessage(content=f"撰写第{chapter_idx+1}章，3000字左右。确保与所有设定文档一致。"))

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


def _doc(title: str, content: str, note: str) -> str:
    if not content:
        return f"⚠ 【{title}】尚未生成，请根据已有信息合理推断。"
    return f"""
══════════════════════════════════════
【{title} — 必须严格遵循，不得有任何冲突】
{content}
══════════════════════════════════════
注意：{note}"""
