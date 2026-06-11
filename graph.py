"""
LangGraph 状态图 — 六层架构

L1 输入层  → L2 规划层 → L3 分发层 → L4 Agents层 → L5 Replan层 → L6 输出层
                                            ↑                    │
                                            └──── 未完成循环 ─────┘

9 节点 + 2 条件路由
"""

from functools import partial
from typing import Literal
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from state import NovelState

# L1-L6 层
from layers import (
    input_layer,
    planning_layer,
    distribution_layer,
    replan_layer,
    output_layer,
)

# L4 Agents
from agents import (
    run_worldbuilding_agent,
    run_outline_agent,
    run_character_agent,
    run_volume_outline_agent,
    run_detailed_outline_agent,
    run_chapter_agent,
)


# ============================================================
# 条件路由函数
# ============================================================

def route_after_distribution(
    state: NovelState
) -> Literal["worldbuilding_agent", "outline_agent", "character_agent", "volume_outline_agent", "detailed_outline_agent", "chapter_agent"]:
    plans = state.get("plans", [])
    for p in plans:
        if p.get("status") == "pending":
            t = p.get("type", "")
            if t == "worldbuilding":    return "worldbuilding_agent"
            elif t == "outline":         return "outline_agent"
            elif t == "character":       return "character_agent"
            elif t == "volume_outline":  return "volume_outline_agent"
            elif t == "detailed_outline": return "detailed_outline_agent"
            elif t == "chapter":         return "chapter_agent"
    return "chapter_agent"


def route_after_replan(
    state: NovelState
) -> Literal["distribution_layer", "output_layer"]:
    """L5 Replan层后：判断是否还有未完成的 plan"""
    plans = state.get("plans", [])
    all_done = all(p.get("status") == "done" for p in plans)
    if all_done:
        return "output_layer"
    return "distribution_layer"


# ============================================================
# 图构建
# ============================================================

def build_novel_graph(llm):
    """构建六层架构的 LangGraph 状态图

    Args:
        llm: ChatOpenAI 实例
    """
    builder = StateGraph(NovelState)

    # ---- L1-L6 层节点 ----
    builder.add_node("input_layer", input_layer)
    builder.add_node("planning_layer", partial(planning_layer, llm=llm))
    builder.add_node("distribution_layer", distribution_layer)
    builder.add_node("replan_layer", replan_layer)
    builder.add_node("output_layer", output_layer)

    # ---- L4 Agent 节点（各有自己的工具） ----
    builder.add_node("worldbuilding_agent", partial(run_worldbuilding_agent, llm=llm))
    builder.add_node("outline_agent", partial(run_outline_agent, llm=llm))
    builder.add_node("character_agent", partial(run_character_agent, llm=llm))
    builder.add_node("volume_outline_agent", partial(run_volume_outline_agent, llm=llm))
    builder.add_node("detailed_outline_agent", partial(run_detailed_outline_agent, llm=llm))
    builder.add_node("chapter_agent", partial(run_chapter_agent, llm=llm))

    # ========================================================
    # 边：六层架构流水线
    # ========================================================

    # L1: START → input_layer
    builder.add_edge(START, "input_layer")

    # L1 → L2: input_layer → planning_layer
    builder.add_edge("input_layer", "planning_layer")

    # L2 → L3: planning_layer → distribution_layer
    builder.add_edge("planning_layer", "distribution_layer")

    # L3 → L4: distribution_layer → 条件路由到对应 Agent
    builder.add_conditional_edges(
        "distribution_layer",
        route_after_distribution,
        {
            "worldbuilding_agent": "worldbuilding_agent",
            "outline_agent": "outline_agent",
            "character_agent": "character_agent",
            "volume_outline_agent": "volume_outline_agent",
            "detailed_outline_agent": "detailed_outline_agent",
            "chapter_agent": "chapter_agent",
        }
    )

    # L4 → L5: 所有 Agent → replan_layer
    builder.add_edge("worldbuilding_agent", "replan_layer")
    builder.add_edge("outline_agent", "replan_layer")
    builder.add_edge("character_agent", "replan_layer")
    builder.add_edge("volume_outline_agent", "replan_layer")
    builder.add_edge("detailed_outline_agent", "replan_layer")
    builder.add_edge("chapter_agent", "replan_layer")

    # L5 → L3 (循环) 或 L6 (完成)
    builder.add_conditional_edges(
        "replan_layer",
        route_after_replan,
        {
            "distribution_layer": "distribution_layer",
            "output_layer": "output_layer",
        }
    )

    # L6 → END
    builder.add_edge("output_layer", END)

    # 编译
    checkpointer = MemorySaver()
    return builder.compile(checkpointer=checkpointer)
