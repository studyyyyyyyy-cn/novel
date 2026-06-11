"""
L3 分发层：读取 Plan 列表，找到下一个 pending 任务，路由到对应 Agent

分发规则：
- worldbuilding     → worldbuilding_agent
- outline           → outline_agent
- detailed_outline  → detailed_outline_agent
- chapter           → chapter_agent
"""

from state import NovelState
from logger import get_logger


def distribution_layer(state: NovelState) -> dict:
    """L3: 找到下一个 pending plan，不修改状态（路由由 graph 的条件边处理）"""
    logger = get_logger()
    plans = state.get("plans", [])

    # 找到第一个 pending 的 plan
    current = None
    for p in plans:
        if p.get("status") == "pending":
            current = p
            break

    if current:
        logger.log("L3-分发层", f"Plan#{current['id']}: {current['type']} → 对应Agent")
    else:
        logger.log("L3-分发层", "所有Plan已完成")

    return {
        "current_step": "distribution_layer",
    }
