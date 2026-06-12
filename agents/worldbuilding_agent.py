"""
L4 世界观生成 Agent — 流式输出
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import WorldSettingTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_worldbuilding_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    logger.log("世界观Agent", "流式生成中...")

    outline = state.get("outline", "")
    outline_hint = f"\n【已生成的大纲，确保世界观与之一致】\n{outline[:800]}" if outline else ""
    old_content = state.get("world_setting", "")
    review_feedback = state.get("review_feedback", "")

    if review_feedback and old_content:
        # 修改模式：在旧版基础上修改
        system = SystemMessage(content=f"""你是资深世界观架构师。你需要在已有的世界观设定基础上进行修改（而非重写）。

以下是需要修改的原文：
---
{old_content[:2000]}
---

请根据以下修改意见，在原文基础上直接修改（保留好的部分）：

{review_feedback}

用户需求：{state['user_story']}{outline_hint}""")
        state["review_feedback"] = ""
        human_msg = "请在原文基础上修改世界观设定，输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深世界观架构师。使用 WorldSettingTool。
涵盖：时代背景、地理环境、社会结构、势力分布、特殊规则。篇幅根据故事复杂度自行决定。
用户需求：{state['user_story']}{outline_hint}""")
        human_msg = "请生成世界观设定。"

    result, ok = safe_stream_invoke(llm, WorldSettingTool,
                                     [system, HumanMessage(content=human_msg)],
                                     "🌍 世界观Agent 生成中...",
                                     fallback_key="world_setting")
    world_setting = result.world_setting if ok else str(result)
    logger.log("世界观Agent", f"完成: {len(world_setting)}字")
    return {"world_setting": world_setting, "current_step": "worldbuilding_agent"}
