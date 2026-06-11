"""
L4 章节生成 Agent

依赖: detailed_outline + character_cards + world_setting + outline
工具: ChapterTool
输出: 按卷分文件夹保存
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
            get_logger().log(agent_name, "结构化输出不支持，降级")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_chapter_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """章节Agent: 根据细纲+人物+世界观+大纲生成章节"""
    logger = get_logger()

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

    # 前一章内容
    prev_content = ""
    if chapter_idx > 0 and chapters:
        prev = [c for c in chapters if c.get("index") == chapter_idx - 1]
        if prev:
            prev_content = prev[-1].get("content", "")

    words_per_chapter = max(500, state.get("target_word_count", 10000) // max(chapter_count, 1))

    logger.log("章节Agent", f"生成第{chapter_idx+1}/{chapter_count}章...")

    system = SystemMessage(content=f"""你是专业小说作家，创作第{chapter_idx+1}章(共{chapter_count}章)。

请使用【ChapterTool】:
1. thinking: 核心事件/前章衔接/人物发展/情感推进
2. chapter_title: 吸引人的标题
3. chapter_content: 完整正文

要求: ~{words_per_chapter}字，文笔流畅，推动主线和情感线，完整起承转合。

参考:
【世界观】{world_setting[:600]}
【大纲】{outline[:600]}
【人物】{chars_summary}
【细纲】{detailed_outline[:1500]}
用户需求: {user_story}""")

    messages = [system]
    if prev_content:
        messages.append(HumanMessage(content=f"【上一章结尾】\n...{prev_content[-600:]}"))
    messages.append(HumanMessage(content=f"请撰写第{chapter_idx+1}章。"))

    result = _safe_invoke(llm, ChapterTool, messages, "章节Agent")
    if isinstance(result, ChapterTool):
        chapter_title = result.chapter_title
        chapter_content = result.chapter_content
    else:
        text = str(result)
        chapter_title = f"第{chapter_idx+1}章"
        chapter_content = text

    # 推断当前章节所属卷号
    volume_num = _infer_volume(chapter_idx, state.get("volume_outline", ""))

    updated = [c for c in chapters if c.get("index") != chapter_idx]
    updated.append({
        "index": chapter_idx,
        "volume": volume_num,
        "title": chapter_title,
        "content": chapter_content,
    })

    logger.log("章节Agent", f"完成: 《{chapter_title}》{len(chapter_content)}字 (卷{volume_num})")

    return {"chapters": updated, "current_step": "chapter_agent"}


def _infer_volume(chapter_idx: int, volume_outline: str) -> int:
    """根据卷纲推断章节所属卷号（简单启发式）"""
    if not volume_outline:
        return 1
    import re
    vol_count = len(re.findall(r'第[一二三四五六七八九十\d]+卷|卷[一二三四五六七八九十\d]+', volume_outline))
    if vol_count < 2:
        return 1
    # 按章节平均分配
    return min(vol_count, (chapter_idx // 4) + 1)
