"""
小说生成 Agent 的所有节点函数

每个节点对应 LangGraph 状态图中的一个步骤。
使用 llm.with_structured_output() 实现 ReAct 模式的结构化输出。

（已简化：移除 reflect_outline / reflect_detailed_outline / reflect_chapter 节点）

节点列表：
1. read_input                — 读取用户需求
2. generate_outline          — 生成大纲 (ReAct: Think→Act)
3. generate_detailed_outline — 生成细纲 (ReAct)
4. decide_chapter_count      — 模型决定章节数量
5. generate_chapter          — 生成单个章节 (ReAct)
6. advance_chapter           — 推进章节游标 / 条件跳转
7. assemble_novel            — 拼接完整小说
8. save_output               — 保存所有输出文件到时间戳目录
"""

import os
import re
from datetime import datetime

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from tools import (
    OutlineOutput,
    DetailedOutlineOutput,
    ChapterOutput,
)
from logger import get_logger


# ============================================================
# 全局标志：检测 DeepSeek 是否支持 structured output
# ============================================================
_structured_output_supported = True


# ============================================================
# 工具函数
# ============================================================

def _safe_structured_invoke(llm, schema, messages, step_name):
    """安全的结构化输出调用，不支持时自动降级为普通调用"""
    global _structured_output_supported

    if _structured_output_supported:
        try:
            structured_llm = llm.with_structured_output(schema)
            return structured_llm.invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(step_name, "DeepSeek不支持structured output，已切换到普通LLM调用")

    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def _summarize(text: str, max_len: int = 150) -> str:
    """截取文本摘要"""
    if not text:
        return "(空)"
    if len(text) <= max_len:
        return text
    return text[:max_len] + f"... [共{len(text)}字]"


# ============================================================
# 节点1: read_input — 读取用户需求
# ============================================================
def read_input(state: NovelState) -> dict:
    """读取 input.txt 中的用户需求，初始化所有状态字段"""
    logger = get_logger()

    input_path = os.path.join(os.path.dirname(__file__), "input.txt")
    with open(input_path, "r", encoding="utf-8") as f:
        user_story = f.read().strip()

    if not user_story:
        raise ValueError("input.txt 为空，请提供故事描述！")

    logger.log("读取需求", user_story)

    return {
        "user_story": user_story,
        "target_word_count": 10000,
        "outline": "",
        "detailed_outline": "",
        "chapter_count": 0,
        "chapter_titles": [],
        "chapters": [],
        "chapter_index": 0,
        "complete_novel": "",
        "current_step": "read_input",
        "output_dir": "",
    }


# ============================================================
# 节点2: generate_outline — 生成大纲 (ReAct)
# ============================================================
def generate_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct】生成小说大纲"""
    logger = get_logger()

    system_prompt = """你是一位资深的小说作家，专精于都市类小说创作。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中先分析：
- 这是什么类型的故事？核心卖点是什么？
- 需要什么样的世界观和背景设定？
- 主角应该有什么样的性格和成长弧线？
- 核心冲突应该如何设计才能吸引读者？
- 情感线应该如何融入主线？
- 高潮和结局如何设计？

【Act - 行动】在 outline 字段中输出完整大纲：
- 包含完整的故事背景、人物设定(3-5个主要人物)、主线情节、核心冲突、高潮、结局
- 约500-800字
- 都市题材特点：爽文节奏，前期铺垫→中期爆发→后期巅峰
- 情感线自然推进，确保圆满结局
- 结构清晰，起承转合明确"""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"【用户需求】\n{state['user_story']}\n\n请开始【思考】然后【行动】生成大纲。"),
    ]

    logger.log("生成大纲", "开始调用LLM...")

    result = _safe_structured_invoke(llm, OutlineOutput, messages, "generate_outline")

    if isinstance(result, OutlineOutput):
        outline = result.outline
    else:
        outline = str(result)

    logger.log("生成大纲", f"完成，{len(outline)}字")

    return {
        "outline": outline,
        "current_step": "generate_outline",
    }


# ============================================================
# 节点3: generate_detailed_outline — 生成细纲 (ReAct)
# ============================================================
def generate_detailed_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct】基于大纲生成细纲"""
    logger = get_logger()
    outline = state.get("outline", "")

    system_prompt = f"""你是一位资深的小说策划编辑，擅长将故事大纲展开为详细的章节写作规划。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中分析：
- 这个大纲可以自然地分为几个章节？
- 每个章节的核心事件应该是什么？
- 人物的成长弧线如何在各章中体现？
- 情感线如何逐步推进？
- 每章大约分配多少字？（总目标10000字）

【Act - 行动】在 detailed_outline 字段中输出细纲：
- 按章节划分，每章包含：章节标题、核心事件、人物发展节点、情感线推进、字数分配
- 总字数规划约10000字
- 章节之间要有清晰的逻辑递进
- 情感线和主线情节有机融合

已确认的大纲：
{outline}

用户原始需求：{state['user_story']}"""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content="请开始【思考】然后【行动】生成细纲。"),
    ]

    logger.log("生成细纲", "开始调用LLM...")

    result = _safe_structured_invoke(llm, DetailedOutlineOutput, messages, "generate_detailed_outline")

    if isinstance(result, DetailedOutlineOutput):
        detailed_outline = result.detailed_outline
    else:
        detailed_outline = str(result)

    logger.log("生成细纲", f"完成，{len(detailed_outline)}字")

    return {
        "detailed_outline": detailed_outline,
        "current_step": "generate_detailed_outline",
    }


# ============================================================
# 节点4: decide_chapter_count — 模型决定章节数量
# ============================================================
def decide_chapter_count(state: NovelState, llm: ChatOpenAI) -> dict:
    """模型根据细纲自动决定最优章节数量（3-8章）"""
    logger = get_logger()
    detailed_outline = state.get("detailed_outline", "")

    prompt = f"""你是一位专业的小说策划编辑。请阅读以下细纲，决定最优的章节划分数量。

要求：
- 目标总字数约 {state['target_word_count']} 字（中文）
- 章节数量应在 3-8 章之间
- 每章应有完整的情节弧线和足够的篇幅

细纲：
{detailed_outline[:2000]}

请只输出一个数字（3-8之间的整数），不要输出其他任何内容。
最合适的章节数量是："""

    logger.log("决定章节数", "开始")

    response = llm.invoke([HumanMessage(content=prompt)])
    raw_output = response.content if hasattr(response, "content") else str(response)
    raw_output = raw_output.strip()

    numbers = re.findall(r'\d+', raw_output)
    chapter_count = 5
    if numbers:
        chapter_count = int(numbers[0])
    chapter_count = max(3, min(8, chapter_count))

    logger.log("决定章节数", f"共 {chapter_count} 章")

    return {
        "chapter_count": chapter_count,
        "current_step": "decide_chapter_count",
    }


# ============================================================
# 节点5: generate_chapter — 生成单个章节 (ReAct)
# ============================================================
def generate_chapter(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct】生成当前游标指向的章节"""
    logger = get_logger()
    idx = state.get("chapter_index", 0)
    chapter_count = state.get("chapter_count", 5)
    detailed_outline = state.get("detailed_outline", "")
    chapters = state.get("chapters", [])

    # 获取前一章内容（保持连贯性）
    prev_content = ""
    if idx > 0 and chapters:
        prev_chapters = [c for c in chapters if c.get("index") == idx - 1]
        if prev_chapters:
            prev_content = prev_chapters[-1].get("content", "")

    words_per_chapter = 10000 // chapter_count

    system_prompt = f"""你是一位小说作家，正在创作一部小说的第 {idx + 1} 章（共 {chapter_count} 章）。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中思考：
- 本章的核心事件是什么？如何展开？
- 本章在整体故事中的位置和作用？
- 如何与前章保持连贯？
- 人物情感和性格在本章如何发展？
- 如何设置悬念或收尾吸引读者继续？

【Act - 行动】在 chapter_title 和 chapter_content 字段中输出本章内容。

写作要求：
- 本章目标字数：约 {words_per_chapter} 字
- 文笔流畅，对话自然，描写生动
- 保持与前章的连贯性
- 推动主线情节和情感线发展
- 本章应有完整的起承转合

完整细纲（参考）：
{detailed_outline[:2000]}

用户原始需求：{state['user_story']}"""

    messages = [SystemMessage(content=system_prompt)]

    if prev_content:
        messages.append(HumanMessage(
            content=f"【上一章结尾（请确保连贯）】\n...{prev_content[-800:]}"
        ))

    messages.append(HumanMessage(content=f"请开始【思考】然后【行动】撰写第 {idx + 1} 章。"))

    logger.log(f"生成第{idx+1}章", f"开始，目标{words_per_chapter}字")

    result = _safe_structured_invoke(llm, ChapterOutput, messages, "generate_chapter")

    if isinstance(result, ChapterOutput):
        chapter_title = result.chapter_title
        chapter_content = result.chapter_content
    else:
        text = str(result)
        chapter_title = f"第{idx + 1}章"
        chapter_content = text

    # 构建新的章节列表（替换同一 index 的旧版本）
    updated_chapters = [c for c in chapters if c.get("index") != idx]
    updated_chapters.append({
        "index": idx,
        "title": chapter_title,
        "content": chapter_content,
    })

    logger.log(f"生成第{idx+1}章", f"完成，《{chapter_title}》，{len(chapter_content)}字")

    return {
        "chapters": updated_chapters,
        "current_step": "generate_chapter",
    }


# ============================================================
# 节点6: advance_chapter — 推进章节游标
# ============================================================
def advance_chapter(state: NovelState) -> dict:
    """将章节游标推进到下一章"""
    logger = get_logger()
    old_idx = state.get("chapter_index", 0)
    new_idx = old_idx + 1

    logger.log(f"章节推进", f"{old_idx+1}→{new_idx+1}")

    return {
        "chapter_index": new_idx,
        "current_step": "advance_chapter",
    }


# ============================================================
# 节点7: assemble_novel — 拼接完整小说
# ============================================================
def assemble_novel(state: NovelState) -> dict:
    """将所有章节按顺序拼接为完整小说"""
    logger = get_logger()
    chapters = state.get("chapters", [])
    sorted_chapters = sorted(chapters, key=lambda c: c.get("index", 0))

    parts = []
    parts.append(f"《{state['user_story'][:50]}》\n\n")
    parts.append("=" * 50 + "\n\n")

    for i, ch in enumerate(sorted_chapters):
        title = ch.get("title", f"第{i + 1}章")
        content = ch.get("content", "")
        parts.append(f"# {title}\n\n")
        parts.append(content)
        parts.append("\n\n" + "-" * 30 + "\n\n")

    complete_novel = "".join(parts)
    total_chars = len(complete_novel)

    logger.log("拼接小说", f"{len(sorted_chapters)}章，共{total_chars}字")

    return {
        "complete_novel": complete_novel,
        "current_step": "assemble_novel",
    }


# ============================================================
# 节点8: save_output — 保存所有输出到时间戳目录
# ============================================================
def save_output(state: NovelState) -> dict:
    """将生成结果保存到 output/YYYYMMDD_HHMMSS/ 目录

    输出结构：
    - 00_执行日志.txt
    - 01_大纲.txt
    - 02_细纲.txt
    - 03_第XX章_标题.txt
    - 04_完整小说.txt
    """
    logger = get_logger()

    # 创建时间戳输出目录
    output_base = os.path.join(os.path.dirname(__file__), "output")
    run_dir_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(output_base, run_dir_name)
    os.makedirs(run_dir, exist_ok=True)

    def write_file(filename: str, content: str):
        filepath = os.path.join(run_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

    # 保存各文件
    outline = state.get("outline", "")
    detailed_outline = state.get("detailed_outline", "")
    chapters = state.get("chapters", [])
    complete_novel = state.get("complete_novel", "")

    write_file("01_大纲.txt", outline or "（未生成）")
    write_file("02_细纲.txt", detailed_outline or "（未生成）")

    sorted_chapters = sorted(chapters, key=lambda c: c.get("index", 0))
    for ch in sorted_chapters:
        idx = ch.get("index", 0)
        title = ch.get("title", f"第{idx + 1}章")
        content = ch.get("content", "")
        safe_title = title.replace("/", "-").replace("\\", "-").replace(":", "-")[:30]
        write_file(f"03_第{idx + 1:02d}章_{safe_title}.txt", content)

    write_file("04_完整小说.txt", complete_novel or "（未生成）")

    # 保存执行日志
    log_path = os.path.join(run_dir, "00_执行日志.txt")
    logger.write_to_file(log_path)

    logger.log("保存完成", run_dir)

    return {
        "output_dir": run_dir,
        "current_step": "save_output",
    }
