"""
L4 章节生成 Agent

拥有工具：
- ChapterTool:  生成单个章节的完整内容
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from tools.schemas import ChapterTool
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


def run_chapter_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """章节Agent：使用 ChapterTool 生成当前计划的章节"""
    logger = get_logger()

    # 从 plan 或 state 获取章节索引
    plans = state.get("plans", [])
    chapter_idx = state.get("chapter_index", 0)  # 默认用 state
    for p in plans:
        if p.get("type") == "chapter" and p.get("status") == "pending":
            chapter_idx = p.get("chapter_index", chapter_idx)
            break

    chapter_count = state.get("chapter_count", 5)
    user_story = state["user_story"]
    detailed_outline = state.get("detailed_outline", "")
    chapters = state.get("chapters", [])

    # 前一章内容（连贯性）
    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev:
            prev_content = prev[-1].get("content", "")

    words_per_chapter = max(500, state.get("target_word_count", 5000) // max(chapter_count, 1))

    logger.log("章节Agent", f"使用 ChapterTool 生成第{chapter_idx+1}/{chapter_count}章...")

    system = SystemMessage(content=f"""你是一位专业小说作家，正在创作第 {chapter_idx+1} 章（共 {chapter_count} 章）。

请使用你的【ChapterTool】工具：
1. 在 thinking 中思考：本章核心事件、与前章的衔接、人物发展、情感推进
2. 在 chapter_title 中写出吸引人的章节标题
3. 在 chapter_content 中写出完整章节正文

写作要求：
- 目标字数：约 {words_per_chapter} 字
- 文笔流畅，对话自然，描写生动
- 推动主线和情感线发展
- 本章要有完整的起承转合

参考细纲：
{detailed_outline[:2000]}

用户原始需求：{user_story}""")

    messages = [system]

    if prev_content:
        messages.append(HumanMessage(
            content=f"【上一章结尾，请确保连贯】\n...{prev_content[-800:]}"
        ))

    messages.append(HumanMessage(content=f"请使用 ChapterTool 撰写第 {chapter_idx+1} 章。"))

    result = _safe_invoke(llm, ChapterTool, messages, "章节Agent")
    if isinstance(result, ChapterTool):
        chapter_title = result.chapter_title
        chapter_content = result.chapter_content
    else:
        text = str(result)
        chapter_title = f"第{chapter_idx+1}章"
        chapter_content = text

    # 更新章节列表
    updated = [c for c in chapters if c.get("index") != chapter_idx]
    updated.append({"index": chapter_idx, "title": chapter_title, "content": chapter_content})

    logger.log("章节Agent", f"完成: 《{chapter_title}》 {len(chapter_content)}字")

    return {
        "chapters": updated,
        "current_step": "chapter_agent",
    }
