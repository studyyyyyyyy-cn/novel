"""
LangGraph StateGraph 构建和路由逻辑

（已简化：移除所有 Reflection 节点和条件路由）

图结构（8个节点，1个条件路由）：
START
  → read_input
  → generate_outline
  → generate_detailed_outline
  → decide_chapter_count
  → generate_chapter → advance_chapter（循环直到所有章节完成）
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
    generate_detailed_outline,
    decide_chapter_count,
    generate_chapter,
    advance_chapter,
    assemble_novel,
    save_output,
)


# ============================================================
# 条件路由：章节循环
# ============================================================

def route_after_advance(
    state: NovelState
) -> Literal["generate_chapter", "assemble_novel"]:
    """advance_chapter 后的路由：
    - 还有未生成的章节 → 回到 generate_chapter
    - 所有章节完成 → 进入 assemble_novel
    """
    idx = state.get("chapter_index", 0)
    chapter_count = state.get("chapter_count", 5)

    if idx < chapter_count:
        return "generate_chapter"
    return "assemble_novel"


# ============================================================
# 图构建
# ============================================================

def build_novel_graph(llm):
    """构建并编译小说生成 Agent 的 LangGraph 状态图（简化版）"""

    builder = StateGraph(NovelState)

    # ---- 添加节点 ----
    builder.add_node("read_input", read_input)
    builder.add_node("generate_outline", partial(generate_outline, llm=llm))
    builder.add_node("generate_detailed_outline", partial(generate_detailed_outline, llm=llm))
    builder.add_node("decide_chapter_count", partial(decide_chapter_count, llm=llm))
    builder.add_node("generate_chapter", partial(generate_chapter, llm=llm))
    builder.add_node("advance_chapter", advance_chapter)
    builder.add_node("assemble_novel", assemble_novel)
    builder.add_node("save_output", save_output)

    # ---- 边 ----
    builder.add_edge(START, "read_input")
    builder.add_edge("read_input", "generate_outline")
    builder.add_edge("generate_outline", "generate_detailed_outline")
    builder.add_edge("generate_detailed_outline", "decide_chapter_count")
    builder.add_edge("decide_chapter_count", "generate_chapter")
    builder.add_edge("generate_chapter", "advance_chapter")

    # 唯一条件路由：章节循环
    builder.add_conditional_edges(
        "advance_chapter",
        route_after_advance,
        {
            "generate_chapter": "generate_chapter",
            "assemble_novel": "assemble_novel",
        }
    )

    builder.add_edge("assemble_novel", "save_output")
    builder.add_edge("save_output", END)

    # 编译
    checkpointer = MemorySaver()
    return builder.compile(checkpointer=checkpointer)
