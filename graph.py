"""
LangGraph StateGraph 构建和路由逻辑

图结构（11个节点，含条件边实现 ReAct + Reflection 循环）：

START
  → read_input
  → generate_outline ⇄ reflect_outline（反思不过且未超重试→回退）
  → generate_detailed_outline ⇄ reflect_detailed_outline
  → decide_chapter_count
  → generate_chapter ⇄ reflect_chapter（反思不过→重试当前章节）
  → advance_chapter → generate_chapter（还有章节→下一章）
  → assemble_novel
  → save_output
  → END
"""

from functools import partial
from typing import Literal
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from state import NovelState
from nodes import (
    read_input,
    generate_outline,
    reflect_outline,
    generate_detailed_outline,
    reflect_detailed_outline,
    decide_chapter_count,
    generate_chapter,
    reflect_chapter,
    advance_chapter,
    assemble_novel,
    save_output,
)


# ============================================================
# 条件路由函数
# ============================================================

def route_after_reflect_outline(
    state: NovelState
) -> Literal["generate_outline", "generate_detailed_outline"]:
    """大纲反思后的路由决策

    - 不通过 且 迭代次数 < 2 → 回退重新生成大纲
    - 通过 或 已达最大重试 → 进入细纲生成
    """
    approved = state.get("outline_approved", False)
    iterations = state.get("outline_iterations", 0)
    max_retries = 2

    if not approved and iterations < max_retries:
        return "generate_outline"
    return "generate_detailed_outline"


def route_after_reflect_detailed_outline(
    state: NovelState
) -> Literal["generate_detailed_outline", "decide_chapter_count"]:
    """细纲反思后的路由决策

    - 不通过 且 迭代次数 < 2 → 回退重新生成细纲
    - 通过 或 已达最大重试 → 进入章节数量决策
    """
    approved = state.get("detailed_outline_approved", False)
    iterations = state.get("detailed_outline_iterations", 0)
    max_retries = 2

    if not approved and iterations < max_retries:
        return "generate_detailed_outline"
    return "decide_chapter_count"


def route_after_reflect_chapter(
    state: NovelState
) -> Literal["generate_chapter", "advance_chapter", "assemble_novel"]:
    """章节反思后的路由决策

    三种可能：
    1. 当前章节不通过 且 迭代次数 < 2 → 重试当前章节
    2. 通过（或达上限） 且 还有剩余章节 → 推进到下一章
    3. 通过（或达上限） 且 所有章节完成 → 进入拼接
    """
    idx = state.get("chapter_index", 0)
    chapter_count = state.get("chapter_count", 5)
    approved = state.get("chapter_approved", False)
    it_map = state.get("chapter_iteration_map", {})
    iteration = it_map.get(str(idx), 0)
    max_retries = 2

    if not approved and iteration < max_retries:
        return "generate_chapter"
    elif idx + 1 < chapter_count:
        return "advance_chapter"
    else:
        return "assemble_novel"


# ============================================================
# 图构建
# ============================================================

def build_novel_graph(llm):
    """构建并编译小说生成 Agent 的 LangGraph 状态图

    Args:
        llm: ChatOpenAI 实例，通过 partial 绑定到需要 LLM 的节点
    """

    builder = StateGraph(NovelState)

    # ---- 添加节点 ----
    # 不需要 LLM 的节点直接使用
    builder.add_node("read_input", read_input)
    # 需要 LLM 的节点通过 partial 绑定
    builder.add_node("generate_outline", partial(generate_outline, llm=llm))
    builder.add_node("reflect_outline", partial(reflect_outline, llm=llm))
    builder.add_node("generate_detailed_outline", partial(generate_detailed_outline, llm=llm))
    builder.add_node("reflect_detailed_outline", partial(reflect_detailed_outline, llm=llm))
    builder.add_node("decide_chapter_count", partial(decide_chapter_count, llm=llm))
    builder.add_node("generate_chapter", partial(generate_chapter, llm=llm))
    builder.add_node("reflect_chapter", partial(reflect_chapter, llm=llm))
    builder.add_node("advance_chapter", advance_chapter)
    builder.add_node("assemble_novel", assemble_novel)
    builder.add_node("save_output", save_output)

    # ---- 边 ----

    # START → read_input
    builder.add_edge(START, "read_input")

    # read_input → generate_outline
    builder.add_edge("read_input", "generate_outline")

    # generate_outline → reflect_outline
    builder.add_edge("generate_outline", "reflect_outline")

    # reflect_outline → generate_outline (重试) 或 generate_detailed_outline (继续)
    builder.add_conditional_edges(
        "reflect_outline",
        route_after_reflect_outline,
        {
            "generate_outline": "generate_outline",
            "generate_detailed_outline": "generate_detailed_outline",
        }
    )

    # generate_detailed_outline → reflect_detailed_outline
    builder.add_edge("generate_detailed_outline", "reflect_detailed_outline")

    # reflect_detailed_outline → generate_detailed_outline (重试) 或 decide_chapter_count (继续)
    builder.add_conditional_edges(
        "reflect_detailed_outline",
        route_after_reflect_detailed_outline,
        {
            "generate_detailed_outline": "generate_detailed_outline",
            "decide_chapter_count": "decide_chapter_count",
        }
    )

    # decide_chapter_count → generate_chapter
    builder.add_edge("decide_chapter_count", "generate_chapter")

    # generate_chapter → reflect_chapter
    builder.add_edge("generate_chapter", "reflect_chapter")

    # reflect_chapter → generate_chapter (重试) / advance_chapter (下一章) / assemble_novel (完成)
    builder.add_conditional_edges(
        "reflect_chapter",
        route_after_reflect_chapter,
        {
            "generate_chapter": "generate_chapter",
            "advance_chapter": "advance_chapter",
            "assemble_novel": "assemble_novel",
        }
    )

    # advance_chapter → generate_chapter
    builder.add_edge("advance_chapter", "generate_chapter")

    # assemble_novel → save_output
    builder.add_edge("assemble_novel", "save_output")

    # save_output → END
    builder.add_edge("save_output", END)

    # 编译（带内存检查点，支持重放和调试）
    checkpointer = MemorySaver()
    return builder.compile(checkpointer=checkpointer)
