"""
小说生成 Agent 的所有节点函数

每个节点对应 LangGraph 状态图中的一个步骤。
使用 llm.with_structured_output() 实现 ReAct 模式的结构化输出，
避免 Pydantic validate_arguments 兼容性问题。

节点列表：
1. read_input                  — 读取用户需求
2. generate_outline            — 生成大纲 (ReAct: Think→Act via structured output)
3. reflect_outline             — 反思大纲 (Reflection)
4. generate_detailed_outline   — 生成细纲 (ReAct)
5. reflect_detailed_outline    — 反思细纲 (Reflection)
6. decide_chapter_count        — 模型决定章节数量
7. generate_chapter            — 生成单个章节 (ReAct)
8. reflect_chapter             — 反思章节 (Reflection)
9. advance_chapter             — 推进章节游标
10. assemble_novel             — 拼接完整小说
11. save_output                — 保存所有输出文件
"""

import os
import re
from datetime import datetime
from typing import Literal, Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from state import NovelState
from tools import (
    OutlineOutput,
    DetailedOutlineOutput,
    ChapterOutput,
    ReflectionOutput,
)
from logger import get_logger, AgentLogger


# ============================================================
# 全局标志：检测 DeepSeek 是否支持 structured output
# ============================================================
_structured_output_supported = True  # 乐观假设，首次失败后设为 False


# ============================================================
# 工具函数
# ============================================================

def _safe_structured_invoke(llm, schema, messages, logger, step_name):
    """安全的结构化输出调用，支持自动降级

    DeepSeek API 当前不支持 response_format (structured output)，
    首次检测到不支持后自动切换到普通 LLM 调用模式。

    Args:
        llm: ChatOpenAI 实例
        schema: Pydantic BaseModel schema
        messages: 消息列表
        logger: AgentLogger 实例
        step_name: 当前步骤名称（用于日志）

    Returns:
        LLM 响应文本
    """
    global _structured_output_supported

    if _structured_output_supported:
        try:
            structured_llm = llm.with_structured_output(schema)
            return structured_llm.invoke(messages)  # 返回结构化对象
        except Exception as e:
            _structured_output_supported = False
            logger.log_step(
                step_name=step_name,
                action="降级(DeepSeek不支持structured output)",
                result_summary=f"自动切换到普通LLM调用模式，后续节点将直接使用普通调用",
            )

    # 普通调用
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)

def _build_llm_params_str() -> dict:
    """返回当前 LLM 调用参数（用于日志）"""
    return {
        "model": "deepseek-v4-flash",
        "temperature": 0.8,
        "max_tokens": 4096,
        "base_url": "https://api.deepseek.com",
    }


def _summarize(text: str, max_len: int = 200) -> str:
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

    logger.log_step(
        step_name="read_input",
        action="完成",
        result_summary=f"成功读取 input.txt，用户需求：{user_story}",
        state_snapshot={"user_story": user_story, "target_word_count": 10000},
        llm_params=_build_llm_params_str(),
    )

    return {
        "user_story": user_story,
        "target_word_count": 10000,
        "outline": "",
        "outline_reflection": "",
        "outline_approved": False,
        "outline_iterations": 0,
        "detailed_outline": "",
        "detailed_outline_reflection": "",
        "detailed_outline_approved": False,
        "detailed_outline_iterations": 0,
        "chapter_count": 0,
        "chapter_titles": [],
        "chapters": [],
        "chapter_reflections": [],
        "chapter_iteration_map": {},
        "chapter_index": 0,
        "chapter_approved": False,
        "complete_novel": "",
        "current_step": "read_input",
        "output_dir": "",
    }


# ============================================================
# 节点2: generate_outline — 生成大纲 (ReAct: Think→Act)
# ============================================================
def generate_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct-行动】使用结构化输出生成小说大纲

    ReAct 流程:
    - Think: LLM 在 thinking 字段中进行推理
    - Act: LLM 在 outline 字段中输出大纲内容
    - Observe: 节点提取并存储结果
    """
    logger = get_logger()
    iteration = state.get("outline_iterations", 0) + 1

    system_prompt = """你是一位资深的小说作家，专精于都市类小说创作。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中先认真分析：
- 这是什么类型的故事？核心卖点是什么？
- 需要什么样的世界观和背景设定？
- 主角应该有什么样的性格和成长弧线？
- 核心冲突应该如何设计才能吸引读者？
- 情感线（"抱得美人归"）应该如何融入主线？
- 高潮和结局如何设计才能让读者满意？

【Act - 行动】在 outline 字段中输出完整大纲，要求：
- 包含完整的故事背景、人物设定(3-5个主要人物)、主线情节、核心冲突、高潮、结局
- 约500-800字
- 都市龙王题材特点：前期隐忍→中期崛起→后期巅峰，爽文节奏
- 必须有明确的情感线推进，确保"抱得美人归"
- 结构清晰，有明确的起承转合"""

    messages = [SystemMessage(content=system_prompt)]

    # 如果有反思意见，加入改进要求
    prev_reflection = state.get("outline_reflection", "")
    if prev_reflection and iteration > 1:
        messages.append(HumanMessage(
            content=f"【上一轮反思意见，请针对性改进】\n{prev_reflection}\n\n请重新生成大纲，必须解决反思中指出的所有问题。"
        ))
    else:
        messages.append(HumanMessage(
            content=f"【用户需求】\n{state['user_story']}\n\n请开始【思考】然后【行动】生成大纲。"
        ))

    logger.log_step(
        step_name="generate_outline",
        action="开始",
        iteration=iteration,
        tool_name="OutlineOutput",
        tool_params={"user_story": state["user_story"], "target_word_count": 10000},
        state_snapshot={
            "outline_iterations": iteration,
            "has_previous_reflection": bool(prev_reflection),
        },
        llm_params=_build_llm_params_str(),
    )

    result = _safe_structured_invoke(llm, OutlineOutput, messages, logger, "generate_outline")

    if isinstance(result, OutlineOutput):
        thinking = result.thinking
        outline = result.outline
    else:
        # 文本响应，使用全部内容作为大纲（LLM已经按prompt格式输出）
        thinking = ""
        outline = str(result)

    logger.log_step(
        step_name="generate_outline",
        action="完成",
        iteration=iteration,
        thinking=thinking,
        tool_name="OutlineOutput",
        result_summary=_summarize(outline),
    )

    return {
        "outline": outline,
        "outline_iterations": iteration,
        "current_step": "generate_outline",
    }


# ============================================================
# 节点3: reflect_outline — 反思大纲 (Reflection)
# ============================================================
def reflect_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【Reflection-反思】使用结构化输出审查大纲质量

    审查维度：需求匹配、故事逻辑、人物塑造、情节吸引、情感线、结构完整
    """
    logger = get_logger()
    iteration = state.get("outline_iterations", 0)
    outline = state.get("outline", "")

    critique_prompt = f"""你是一位严格的小说编辑，请审查以下大纲的质量。

【审查对象】小说大纲
【原始需求】{state['user_story']}
【目标字数】{state['target_word_count']} 字

【待审查大纲】
{outline}

请从以下维度严格评估：
1. 需求匹配度：是否符合用户给定的故事类型和结局要求？
2. 故事逻辑：主线情节是否合理？因果关系是否成立？
3. 人物塑造：主要人物是否鲜明？成长弧线是否清晰？
4. 情节吸引度：核心冲突是否有张力？高潮是否足够精彩？
5. 情感线质量：情感发展是否自然？"抱得美人归"是否有充分铺垫？
6. 结构完整性：是否有明确的起承转合？各部分比例是否合理？

请给出 verdict(通过/不通过)、issues(问题)、suggestions(改进建议)。
如果通过，issues和suggestions都填入"无"。"""

    logger.log_step(
        step_name="reflect_outline",
        action="开始",
        iteration=iteration,
        state_snapshot={"outline_length": len(outline)},
        llm_params=_build_llm_params_str(),
    )

    result = _safe_structured_invoke(llm, ReflectionOutput, [HumanMessage(content=critique_prompt)], logger, "reflect_outline")

    if isinstance(result, ReflectionOutput):
        verdict = result.verdict
        issues = result.issues
        suggestions = result.suggestions
    else:
        verdict, issues, suggestions = _parse_critique(str(result))

    approved = verdict == "通过"

    logger.log_step(
        step_name="reflect_outline",
        action="完成",
        iteration=iteration,
        reflection_verdict=verdict,
        reflection_issues=issues,
        reflection_suggestions=suggestions,
        state_snapshot={
            "outline_approved": approved,
            "outline_iterations": iteration,
        },
    )

    return {
        "outline_reflection": f"判定: {verdict}\n问题: {issues}\n改进建议: {suggestions}",
        "outline_approved": approved,
        "current_step": "reflect_outline",
    }


# ============================================================
# 节点4: generate_detailed_outline — 生成细纲 (ReAct)
# ============================================================
def generate_detailed_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct-行动】基于确认的大纲生成细纲"""
    logger = get_logger()
    iteration = state.get("detailed_outline_iterations", 0) + 1
    outline = state.get("outline", "")

    system_prompt = f"""你是一位资深的小说策划编辑，擅长将故事大纲展开为详细的章节写作规划。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中先分析大纲：
- 这个大纲可以自然地分为几个章节？（建议4-7章）
- 每个章节的核心事件应该是什么？
- 人物的成长弧线如何在各章中体现？
- 情感线如何逐步推进？
- 每章大约分配多少字？（总目标10000字）

【Act - 行动】在 detailed_outline 字段中输出细纲：
- 按章节划分，每章必须包含：章节标题、核心事件、人物发展节点、情感线推进、字数分配
- 总字数规划约为10000字
- 章节之间要有清晰的逻辑递进
- 情感线和主线情节要有机融合
- 确保高潮章节和结局章节的设计到位

已确认的大纲：
{outline}

用户原始需求：{state['user_story']}"""

    messages = [SystemMessage(content=system_prompt)]

    prev_reflection = state.get("detailed_outline_reflection", "")
    if prev_reflection and iteration > 1:
        messages.append(HumanMessage(
            content=f"【上一轮反思意见，请针对性改进】\n{prev_reflection}\n\n请重新生成细纲。"
        ))
    else:
        messages.append(HumanMessage(content="请开始【思考】然后【行动】生成细纲。"))

    logger.log_step(
        step_name="generate_detailed_outline",
        action="开始",
        iteration=iteration,
        tool_name="DetailedOutlineOutput",
        state_snapshot={
            "detailed_outline_iterations": iteration,
            "outline_length": len(outline),
        },
        llm_params=_build_llm_params_str(),
    )

    result = _safe_structured_invoke(llm, DetailedOutlineOutput, messages, logger, "generate_detailed_outline")

    if isinstance(result, DetailedOutlineOutput):
        thinking = result.thinking
        detailed_outline = result.detailed_outline
    else:
        thinking = ""
        detailed_outline = str(result)

    logger.log_step(
        step_name="generate_detailed_outline",
        action="完成",
        iteration=iteration,
        thinking=thinking,
        tool_name="DetailedOutlineOutput",
        result_summary=_summarize(detailed_outline, 300),
    )

    return {
        "detailed_outline": detailed_outline,
        "detailed_outline_iterations": iteration,
        "current_step": "generate_detailed_outline",
    }


# ============================================================
# 节点5: reflect_detailed_outline — 反思细纲 (Reflection)
# ============================================================
def reflect_detailed_outline(state: NovelState, llm: ChatOpenAI) -> dict:
    """【Reflection-反思】审查细纲质量"""
    logger = get_logger()
    iteration = state.get("detailed_outline_iterations", 0)
    detailed_outline = state.get("detailed_outline", "")

    critique_prompt = f"""你是一位严格的小说策划编辑，请审查以下细纲的质量。

【审查对象】小说细纲（章节写作规划）
【原始需求】{state['user_story']}
【原始大纲】{state.get('outline', '')[:500]}

【待审查细纲】
{detailed_outline}

请从以下维度严格评估：
1. 章节划分是否合理？每章是否有完整的情节弧线？
2. 每章的核心事件是否明确？是否有具体的写作抓手？
3. 人物发展在各章是否有清晰的递进？
4. 情感线推进是否与主线有机融合？
5. 字数分配是否合理（总计约10000字）？
6. 高潮和结局章节是否有足够的空间展开？

请给出 verdict(通过/不通过)、issues(问题)、suggestions(改进建议)。"""

    result = _safe_structured_invoke(llm, ReflectionOutput, [HumanMessage(content=critique_prompt)], logger, "reflect_detailed_outline")

    if isinstance(result, ReflectionOutput):
        verdict = result.verdict
        issues = result.issues
        suggestions = result.suggestions
    else:
        verdict, issues, suggestions = _parse_critique(str(result))

    approved = verdict == "通过"

    logger.log_step(
        step_name="reflect_detailed_outline",
        action="完成",
        iteration=iteration,
        reflection_verdict=verdict,
        reflection_issues=issues,
        reflection_suggestions=suggestions,
        state_snapshot={"detailed_outline_approved": approved},
    )

    return {
        "detailed_outline_reflection": f"判定: {verdict}\n问题: {issues}\n改进建议: {suggestions}",
        "detailed_outline_approved": approved,
        "current_step": "reflect_detailed_outline",
    }


# ============================================================
# 节点6: decide_chapter_count — 模型决定章节数量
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
- 考虑故事的起承转合节奏

细纲：
{detailed_outline[:2000]}

请只输出一个数字（3-8之间的整数），不要输出其他任何内容。
最合适的章节数量是："""

    logger.log_step(
        step_name="decide_chapter_count",
        action="开始",
        llm_params=_build_llm_params_str(),
    )

    response = llm.invoke([HumanMessage(content=prompt)])
    raw_output = response.content if hasattr(response, "content") else str(response)
    raw_output = raw_output.strip()

    # 提取数字
    numbers = re.findall(r'\d+', raw_output)
    chapter_count = 5  # 默认5章
    if numbers:
        chapter_count = int(numbers[0])

    # 限制在3-8之间
    chapter_count = max(3, min(8, chapter_count))

    logger.log_step(
        step_name="decide_chapter_count",
        action="完成",
        result_summary=f"模型决定章节数量为 {chapter_count} 章（原始输出: {raw_output}）",
        state_snapshot={"chapter_count": chapter_count},
    )

    return {
        "chapter_count": chapter_count,
        "current_step": "decide_chapter_count",
    }


# ============================================================
# 节点7: generate_chapter — 生成单个章节 (ReAct)
# ============================================================
def generate_chapter(state: NovelState, llm: ChatOpenAI) -> dict:
    """【ReAct-行动】生成当前游标指向的章节

    使用 chapter_index 确定生成第几章，传入前一章内容以保持连贯性。
    """
    logger = get_logger()
    idx = state.get("chapter_index", 0)
    chapter_count = state.get("chapter_count", 5)
    detailed_outline = state.get("detailed_outline", "")
    chapters = state.get("chapters", [])

    # 计算迭代次数
    it_map = state.get("chapter_iteration_map", {})
    ref_key = str(idx)
    iteration = it_map.get(ref_key, 0) + 1

    # 获取前一章内容（保持连贯性）
    prev_content = ""
    if idx > 0 and chapters:
        prev_chapters = [c for c in chapters if c.get("index") == idx - 1]
        if prev_chapters:
            prev_content = prev_chapters[-1].get("content", "")

    words_per_chapter = 10000 // chapter_count

    system_prompt = f"""你是一位小说作家，正在创作一部小说的第 {idx + 1} 章（共 {chapter_count} 章）。

请严格按照 ReAct 模式工作：

【Think - 推理】在 thinking 字段中先思考：
- 本章的核心事件是什么？如何展开？
- 本章在整体故事中的位置和作用？
- 如何与前章保持连贯？
- 人物的情感和性格发展在本章如何体现？
- 如何设置本章的悬念或收尾以吸引读者继续阅读？

【Act - 行动】在 chapter_title 和 chapter_content 字段中输出本章内容。

写作要求：
- 本章目标字数：约 {words_per_chapter} 字
- 文笔流畅，对话自然，描写生动
- 保持与前章的连贯性
- 推动主线情节和情感线发展
- 本章应有完整的起承转合

完整细纲（参考其中的章节规划）：
{detailed_outline[:2000]}

用户原始需求：{state['user_story']}"""

    messages = [SystemMessage(content=system_prompt)]

    if prev_content:
        messages.append(HumanMessage(
            content=f"【上一章结尾内容（请确保连贯）】\n...{prev_content[-800:]}"
        ))

    # 如有本章反思意见，加入改进要求
    chapter_reflections = state.get("chapter_reflections", [])
    if iteration > 1 and len(chapter_reflections) > 0:
        last_reflection = chapter_reflections[-1]
        messages.append(HumanMessage(
            content=f"【上一轮反思意见，请针对性改进】\n{last_reflection}\n\n请重新撰写第 {idx + 1} 章。"
        ))
    else:
        messages.append(HumanMessage(
            content=f"请开始【思考】然后【行动】撰写第 {idx + 1} 章。"
        ))

    logger.log_step(
        step_name="generate_chapter",
        action="开始",
        iteration=iteration,
        tool_name="ChapterOutput",
        tool_params={
            "chapter_index": idx + 1,
            "chapter_count": chapter_count,
            "target_words": words_per_chapter,
            "has_prev_chapter": bool(prev_content),
        },
        state_snapshot={"chapter_index": idx, "iteration": iteration},
        llm_params=_build_llm_params_str(),
    )

    result = _safe_structured_invoke(llm, ChapterOutput, messages, logger, "generate_chapter")

    if isinstance(result, ChapterOutput):
        thinking = result.thinking
        chapter_title = result.chapter_title
        chapter_content = result.chapter_content
    else:
        thinking = ""
        text = str(result)
        chapter_title = f"第{idx + 1}章"
        chapter_content = text

    # 更新迭代计数
    it_map[ref_key] = iteration

    # 构建新的章节列表（替换同一 index 的旧版本）
    updated_chapters = [c for c in chapters if c.get("index") != idx]
    updated_chapters.append({
        "index": idx,
        "title": chapter_title,
        "content": chapter_content,
    })

    logger.log_step(
        step_name="generate_chapter",
        action="完成",
        iteration=iteration,
        thinking=thinking,
        tool_name="ChapterOutput",
        result_summary=_summarize(chapter_content, 300),
    )

    return {
        "chapters": updated_chapters,
        "chapter_iteration_map": it_map,
        "current_step": "generate_chapter",
    }


# ============================================================
# 节点8: reflect_chapter — 反思章节 (Reflection)
# ============================================================
def reflect_chapter(state: NovelState, llm: ChatOpenAI) -> dict:
    """【Reflection-反思】审查当前章节质量"""
    logger = get_logger()
    idx = state.get("chapter_index", 0)
    chapter_count = state.get("chapter_count", 5)
    chapters = state.get("chapters", [])

    # 获取当前章节
    current_chapters = [c for c in chapters if c.get("index") == idx]
    if not current_chapters:
        return {
            "chapter_approved": True,
            "current_step": "reflect_chapter",
        }
    current_chapter = current_chapters[-1]
    chapter_content = current_chapter.get("content", "")
    chapter_title = current_chapter.get("title", f"第{idx + 1}章")

    critique_prompt = f"""你是一位严格的小说编辑，请审查第 {idx + 1}/{chapter_count} 章「{chapter_title}」的质量。

【原始需求】{state['user_story']}
【本章内容】
{chapter_content[:3000]}

请从以下维度严格评估：
1. 是否符合细纲中本章的规划？是否偏离了主线？
2. 情节推进是否有力？是否有实质性的进展？
3. 人物表现是否符合设定？对话是否自然？
4. 文笔是否流畅？描写是否生动？
5. 与前章的连贯性如何？是否有矛盾或断层？
6. 本章是否有完整的起承转合？
7. 字数是否接近规划要求？

请给出 verdict(通过/不通过)、issues(问题)、suggestions(改进建议)。"""

    logger.log_step(
        step_name="reflect_chapter",
        action="开始",
        state_snapshot={
            "chapter_index": idx,
            "chapter_title": chapter_title,
            "content_length": len(chapter_content),
        },
        llm_params=_build_llm_params_str(),
    )

    result = _safe_structured_invoke(llm, ReflectionOutput, [HumanMessage(content=critique_prompt)], logger, "reflect_chapter")

    if isinstance(result, ReflectionOutput):
        verdict = result.verdict
        issues = result.issues
        suggestions = result.suggestions
    else:
        verdict, issues, suggestions = _parse_critique(str(result))

    approved = verdict == "通过"

    # 记录反思
    chapter_reflections = state.get("chapter_reflections", [])
    chapter_reflections.append(f"[第{idx + 1}章] 判定: {verdict}\n问题: {issues}\n改进建议: {suggestions}")

    logger.log_step(
        step_name="reflect_chapter",
        action="完成",
        reflection_verdict=verdict,
        reflection_issues=issues,
        reflection_suggestions=suggestions,
        state_snapshot={
            "chapter_index": idx,
            "chapter_approved": approved,
        },
    )

    return {
        "chapter_reflections": chapter_reflections,
        "chapter_approved": approved,
        "current_step": "reflect_chapter",
    }


# ============================================================
# 节点9: advance_chapter — 推进章节游标
# ============================================================
def advance_chapter(state: NovelState) -> dict:
    """将章节游标推进到下一章"""
    logger = get_logger()
    old_idx = state.get("chapter_index", 0)
    new_idx = old_idx + 1

    logger.log_step(
        step_name="advance_chapter",
        action="完成",
        result_summary=f"章节游标推进: {old_idx} → {new_idx}",
        state_snapshot={"from": old_idx, "to": new_idx},
    )

    return {
        "chapter_index": new_idx,
        "chapter_approved": False,
        "current_step": "advance_chapter",
    }


# ============================================================
# 节点10: assemble_novel — 拼接完整小说
# ============================================================
def assemble_novel(state: NovelState) -> dict:
    """将所有章节按顺序拼接为完整小说"""
    logger = get_logger()
    chapters = state.get("chapters", [])

    # 按 index 排序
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

    logger.log_step(
        step_name="assemble_novel",
        action="完成",
        result_summary=f"小说拼接完成：{len(sorted_chapters)} 章，总字数 {total_chars} 字",
        state_snapshot={
            "chapter_count_actual": len(sorted_chapters),
            "total_characters": total_chars,
        },
    )

    return {
        "complete_novel": complete_novel,
        "current_step": "assemble_novel",
    }


# ============================================================
# 节点11: save_output — 保存所有输出文件
# ============================================================
def save_output(state: NovelState) -> dict:
    """将生成结果分层级保存到 output/YYYYMMDD_HHMMSS/ 目录

    输出结构：
    - 00_执行日志.txt     : 完整的中文执行日志
    - 01_大纲.txt         : 最终确认的小说大纲
    - 02_细纲.txt         : 最终确认的细纲
    - 03_第XX章_标题.txt  : 各章节内容
    - 04_完整小说.txt     : 拼接后的完整小说
    """
    logger = get_logger()

    # 创建输出目录
    output_base = os.path.join(os.path.dirname(__file__), "output")
    run_dir_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(output_base, run_dir_name)
    os.makedirs(run_dir, exist_ok=True)

    def write_file(filename: str, content: str):
        filepath = os.path.join(run_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

    # 保存大纲
    write_file("01_大纲.txt", state.get("outline", "（未生成）"))

    # 保存细纲
    write_file("02_细纲.txt", state.get("detailed_outline", "（未生成）"))

    # 保存各章节
    chapters = state.get("chapters", [])
    sorted_chapters = sorted(chapters, key=lambda c: c.get("index", 0))
    for ch in sorted_chapters:
        idx = ch.get("index", 0)
        title = ch.get("title", f"第{idx + 1}章")
        content = ch.get("content", "（未生成）")
        # 文件名安全处理
        safe_title = title.replace("/", "-").replace("\\", "-").replace(":", "-")[:30]
        write_file(f"03_第{idx + 1:02d}章_{safe_title}.txt", content)

    # 保存完整小说
    write_file("04_完整小说.txt", state.get("complete_novel", "（未生成）"))

    # 保存执行日志
    log_path = os.path.join(run_dir, "00_执行日志.txt")
    logger.write_to_file(log_path)

    logger.log_step(
        step_name="save_output",
        action="完成",
        result_summary=f"所有文件已保存到目录: {run_dir}",
        state_snapshot={
            "output_dir": run_dir,
            "files_count": 4 + len(sorted_chapters),
        },
    )

    return {
        "output_dir": run_dir,
        "current_step": "save_output",
    }


# ============================================================
# 辅助函数: 文本解析
# ============================================================

def _parse_critique(text: str) -> tuple:
    """从普通文本中解析反思结果（用于结构化输出失败的降级场景）

    Args:
        text: LLM 响应文本

    Returns:
        (verdict, issues, suggestions) 三元组
    """
    verdict = "不通过"
    issues = ""
    suggestions = ""

    verdict_match = re.search(r'(?:判定|verdict)[:：]\s*(通过|不通过)', text)
    if verdict_match:
        verdict = verdict_match.group(1)

    issues_match = re.search(r'(?:问题|issues)[:：]\s*(.+?)(?:\n\s*(?:改进建议|suggestions|$))', text, re.DOTALL)
    if issues_match:
        issues = issues_match.group(1).strip()
        if issues == "无":
            issues = ""

    suggestions_match = re.search(r'(?:改进建议|suggestions)[:：]\s*(.+?)(?:\n\s*(?:判定|verdict|$))', text, re.DOTALL)
    if suggestions_match:
        suggestions = suggestions_match.group(1).strip()
        if suggestions == "无":
            suggestions = ""

    return verdict, issues, suggestions
