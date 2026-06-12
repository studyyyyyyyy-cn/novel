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
    old_content = state.get("outline", "")
    edit_feedback = state.get("edit_feedback", "")

    # 构建世界观约束（全文，不截断 — 世界观已限定为背景/历史，不包含剧情）
    ws_block = ""
    if world_setting:
        ws_block = f"""
══════════════════════════════════════
【世界观设定 — 必须严格遵循，不得有任何冲突】
{world_setting}
══════════════════════════════════════
注意：大纲中的所有地点、势力、历史事件、社会规则、力量体系等，必须与上述世界观设定完全一致。不得编造与世界观矛盾的新设定。"""
    else:
        # 没有世界观时提醒先生成
        ws_block = "\n⚠ 注意：尚未生成世界观设定。建议先生成世界观，以确保设定一致。如有用户提供的世界观信息，请自行提取并遵循。"

    if edit_feedback and old_content:
        system = SystemMessage(content=f"""你是资深小说作家。你需要在已有大纲基础上修改（而非重写）。

需要修改的原文：
---
{old_content[:2000]}
---

请根据以下修改意见直接修改：

{edit_feedback}

{ws_block}

**核心要求（修改时同样遵守）：**
- 修改后的大纲必须仍然与世界观设定保持一致
- 如果修改意见与世界观冲突，以世界观为准，委婉注明无法执行的部分

用户需求：{state['user_story']}""")
        state["edit_feedback"] = ""
        human_msg = "请在原文基础上修改大纲（确保与世界观一致），输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深小说作家。使用 OutlineTool 生成故事大纲。

{ws_block}

**核心要求：**
- 大纲中的所有设定必须与上述世界观严格一致，不得有任何冲突
- 只写故事走向和核心冲突，不要重述世界观设定
- 保持概括性，给后续细纲和章节留出拓展空间
- 不要过于具体地限制每章内容
- 不要给出章节划分，只给阶段走向

**建议包含：**
- 故事主线：大致的走向和阶段划分（确保发生在地图/势力/历史框架内）
- 核心冲突：主要矛盾是什么，如何演变（利用世界观中已有的势力关系）
- 关键转折：改变故事方向的重要节点（受世界规则约束）
- 结局方向：大致的收尾方式，留续写空间（在世界观框架内）

**严禁：**
- 编造世界观中不存在的地点、势力、规则
- 忽略或违反世界观中已明确的历史事件和社会结构
- 让角色行为超越世界观限定的能力/规则边界

篇幅适中即可，后续可通过编辑模式补充细节。

用户需求：{state['user_story']}""")
        human_msg = "请根据世界观设定生成故事大纲（确保大纲与世界观完全一致，不得有任何冲突）。"

    result, ok = safe_stream_invoke(llm, OutlineTool,
                                     [system, HumanMessage(content=human_msg)],
                                     "📋 大纲Agent 生成中...",
                                     fallback_key="outline")
    outline = result.outline if ok else str(result)
    logger.log("大纲Agent", f"完成: {len(outline)}字")
    return {"outline": outline, "current_step": "outline_agent"}
