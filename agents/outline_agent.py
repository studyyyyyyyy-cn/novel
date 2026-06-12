"""
L4 大纲生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import OutlineTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    logger.log("大纲Agent", "流式生成中...")

    world_setting = state.get("world_setting", "")
    ws_hint = f"\n【世界观设定，确保大纲与之一致】\n{world_setting[:800]}" if world_setting else ""
    old_content = state.get("outline", "")
    review_feedback = state.get("review_feedback", "")

    if review_feedback and old_content:
        system = SystemMessage(content=f"""你是资深小说作家。你需要在已有大纲基础上修改（而非重写）。

需要修改的原文：
---
{old_content[:2000]}
---

请根据以下修改意见直接修改：

{review_feedback}

用户需求：{state['user_story']}{ws_hint}""")
        state["review_feedback"] = ""
        human_msg = "请在原文基础上修改大纲，输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深小说作家。使用 OutlineTool 生成故事大纲。

按以下结构展开（可根据故事需要增删模块）：
- 主线情节：起承转合四个阶段的概要
- 核心冲突：主要矛盾及升级路径
- 情感线：关键关系的发展节点
- 高潮设计：最精彩部分的规划
- 结局方向：如何收尾
- （可选）支线储备：可随时插入的支线类型
- （可选）关键转折点：3-5个改变故事走向的事件

篇幅根据故事复杂度自行决定，后续可随时通过编辑模式扩写补充。

用户需求：{state['user_story']}{ws_hint}""")
        human_msg = "请生成故事大纲。"

    result, ok = safe_stream_invoke(llm, OutlineTool,
                                     [system, HumanMessage(content=human_msg)],
                                     "📋 大纲Agent 生成中...",
                                     fallback_key="outline")
    outline = result.outline if ok else str(result)
    logger.log("大纲Agent", f"完成: {len(outline)}字")
    return {"outline": outline, "current_step": "outline_agent"}
