"""
L5 Replan层：判断 Plan 执行状态

- 将当前完成的 plan 标记为 done
- 检查是否所有 plan 都已完成
- 未完成 → 回到 L3 分发层
- 全部完成 → 进入 L6 输出层
"""

from state import NovelState
from logger import get_logger


def replan_layer(state: NovelState) -> dict:
    """L5: 标记当前plan为done，判断是否全部完成"""
    logger = get_logger()
    plans = state.get("plans", [])

    # 找到第一个 pending plan，标记为 done
    current = None
    for p in plans:
        if p.get("status") == "pending":
            current = p
            break

    if current:
        current["status"] = "done"
        plan_type = current.get("type", "")
        if plan_type == "chapter":
            logger.log("L5-Replan", f"Plan#{current['id']} 第{current.get('chapter_index', 0)+1}章 完成 ✓")
        else:
            logger.log("L5-Replan", f"Plan#{current['id']} {plan_type} 完成 ✓")

    # 检查是否所有plan都done
    all_done = all(p.get("status") == "done" for p in plans)
    pending_count = sum(1 for p in plans if p.get("status") == "pending")

    if all_done:
        logger.log("L5-Replan", "所有Plan完成，进入输出层")
    else:
        logger.log("L5-Replan", f"剩余 {pending_count} 个Plan，返回分发层")

    return {
        "plans": plans,
        "current_step": "replan_layer",
    }
