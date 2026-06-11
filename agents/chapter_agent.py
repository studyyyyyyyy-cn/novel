"""
L4 章节生成 Agent

依赖: detailed_outline + character_cards + world_setting + outline
工具: ChapterTool
输出: 每章3-4千字，按卷分文件夹保存
"""

from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import ChapterTool
from config import create_chapter_llm
from logger import get_logger


def run_chapter_agent(state: NovelState, llm=None) -> dict:
    """章节Agent: 每章生成3-4千字正文。llm参数保留兼容性，内部使用大token LLM。"""
    logger = get_logger()
    chapter_llm = create_chapter_llm()

    # 章节索引
    plans = state.get("plans", [])
    chapter_idx = state.get("chapter_index", 0)
    for p in plans:
        if p.get("type") == "chapter" and p.get("status") == "pending":
            chapter_idx = p.get("chapter_index", chapter_idx)
            break

    chapter_count = state.get("chapter_count", 8)
    user_story = state["user_story"]
    detailed_outline = state.get("detailed_outline", "")
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])
    chapters = state.get("chapters", [])

    chars_summary = "\n".join(
        f"- {c.get('identity','')}_{c.get('name','')}" for c in cards
    )

    # 前一章结尾
    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev:
            prev_content = prev[-1].get("content", "")[-500:]

    logger.log("章节Agent", f"第{chapter_idx+1}/{chapter_count}章 生成中...")

    system = SystemMessage(content=f"""你是专业小说作家。创作第{chapter_idx+1}章(共{chapter_count}章)。

使用 ChapterTool 工具:
- thinking: 简要思考本章核心事件(1-2句话即可)
- chapter_title: 章节标题
- chapter_content: 完整正文，**3000字左右**，文笔流畅，推动主线和情感线

参考:
【世界观】{world_setting[:400]}
【大纲】{outline[:400]}
【人物】{chars_summary}
【细纲(本章规划)】{detailed_outline[:1200]}
用户需求: {user_story}""")

    # 如有审查反馈（重写轮），加入改进指令
    review_feedback = state.get("review_feedback", "")
    messages = [system]
    if prev_content:
        messages.append(HumanMessage(content=f"【上一章结尾】\n...{prev_content}"))
    if review_feedback:
        messages.append(HumanMessage(content=f"⚠ 上一版未通过审查，以下是编辑的具体修改要求，必须逐条改进：\n\n{review_feedback}\n\n请重新撰写，必须解决以上所有问题。"))
        # 清除已使用的反馈
        state["review_feedback"] = ""
    messages.append(HumanMessage(content=f"撰写第{chapter_idx+1}章，3000字左右。"))

    # 生成 + 空内容重试（最多3次）
    chapter_title = f"第{chapter_idx+1}章"
    chapter_content = ""

    for attempt in range(3):
        try:
            structured_llm = chapter_llm.with_structured_output(ChapterTool)
            result = structured_llm.invoke(messages)
        except Exception:
            # 降级: 普通调用
            response = chapter_llm.invoke(messages)
            text = response.content if hasattr(response, "content") else str(response)
            chapter_content = text
            chapter_title = f"第{chapter_idx+1}章"
        else:
            if isinstance(result, ChapterTool):
                chapter_title = result.chapter_title or chapter_title
                chapter_content = result.chapter_content or ""
            else:
                chapter_content = str(result)

        # 检查是否有效
        if chapter_content and len(chapter_content) >= 500:
            break
        else:
            logger.log("章节Agent", f"第{chapter_idx+1}章 重试{attempt+1}/3 (当前{len(chapter_content)}字)")
            if attempt < 2:
                messages.append(HumanMessage(content="上一轮生成的内容为空或过短，请重新生成完整章节，3000字。"))

    volume_num = _infer_volume(chapter_idx, state.get("volume_outline", ""),
                               state.get("chapter_count", 8))

    updated = [c for c in chapters if c.get("index") != chapter_idx]
    updated.append({
        "index": chapter_idx, "volume": volume_num,
        "title": chapter_title, "content": chapter_content,
    })

    logger.log("章节Agent", f"完成: 《{chapter_title}》{len(chapter_content)}字 (卷{volume_num})")

    return {"chapters": updated, "current_step": "chapter_agent"}


def _infer_volume(chapter_idx: int, volume_outline: str, chapter_count: int) -> int:
    """推断章节所属卷号"""
    if not volume_outline:
        return 1
    import re
    vol_count = len(re.findall(r'第[一二三四五六七八九十\d]+卷|卷[一二三四五六七八九十\d]+', volume_outline))
    if vol_count < 2:
        return 1
    per_vol = max(1, chapter_count // vol_count)
    return min(vol_count, (chapter_idx // per_vol) + 1)
