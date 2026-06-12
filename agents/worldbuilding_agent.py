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

    old_content = state.get("world_setting", "")
    edit_feedback = state.get("edit_feedback", "")

    if edit_feedback and old_content:
        system = SystemMessage(content=f"""你是资深世界观架构师。你需要在已有的世界观设定基础上进行修改（而非重写）。

注意：你只负责修改世界观的背景设定与历史，不负责主线剧情与后续发展规划。
世界观是静态的背景板，只描述"这个世界是什么样"，不描述"在这个世界里会发生什么故事"。

以下是需要修改的原文：
---
{old_content[:2000]}
---

请根据以下修改意见，在原文基础上直接修改（保留好的部分）：

{edit_feedback}

用户需求：{state['user_story']}""")
        state["edit_feedback"] = ""
        human_msg = "请在原文基础上修改世界观背景设定（不包含主线剧情与后续发展规划），输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深世界观架构师。使用 WorldSettingTool。
你只负责生成世界观的背景设定与历史，不负责主线剧情与后续发展规划。

必须涵盖：
- 时代背景（年代、文明阶段、科技/魔法水平）
- 地理环境（大陆/城市/关键地点）
- 历史沿革（重大历史事件、世界变迁）
- 社会结构（阶层、种族、职业体系）
- 势力分布（主要势力及其关系）
- 文化习俗（信仰、价值观、风俗）
- 特殊规则（力量体系、世界法则）

严禁生成：
- 主线剧情走向（主角会经历什么、故事如何发展）
- 主角成长路线（主角从弱到强的具体路径）
- 后续事件发展规划（未来会发生什么）
- 故事结局方向（最终走向何方）

世界观是静态的背景板，只描述"这个世界是什么样"，不描述"在这个世界里会发生什么故事"。

用户需求：{state['user_story']}""")
        human_msg = "请生成世界观背景设定与历史（不包含主线剧情与后续发展规划）。"

    result, ok = safe_stream_invoke(llm, WorldSettingTool,
                                     [system, HumanMessage(content=human_msg)],
                                     "🌍 世界观Agent 生成中...",
                                     fallback_key="world_setting")
    world_setting = result.world_setting if ok else str(result)
    logger.log("世界观Agent", f"完成: {len(world_setting)}字")
    return {"world_setting": world_setting, "current_step": "worldbuilding_agent"}
