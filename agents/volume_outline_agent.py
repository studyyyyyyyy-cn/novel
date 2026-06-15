"""
L4 卷纲生成 Agent — 流式输出

依赖: world_setting + outline + character_cards
必须严格遵循已有设定，不得冲突。
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import VolumeOutlineTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_volume_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])
    old_content = state.get("volume_outline", "")
    edit_feedback = state.get("edit_feedback", "")

    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    # 构建依赖文档块（全文，不截断）
    ws_block = _doc("世界观设定", world_setting,
        "每卷的地点、势力互动、规则使用必须与世界观一致。")
    ol_block = _doc("故事大纲", outline,
        "分卷必须服务于大纲的主线走向和核心冲突，不得偏离。")
    ch_block = _doc("人物卡片", chars_summary,
        "每卷的人物发展和情感推进必须以上述人物为基础，不可凭空添加重要人物，可以添加临时NPC。")

    logger.log("卷纲Agent", "流式生成中..." + (" (按反馈修改)" if edit_feedback else ""))

    # 修改模式
    if edit_feedback and old_content:
        system = SystemMessage(content=f"""你是资深小说策划编辑。在已有卷纲基础上修改（而非重写）。

{ws_block}
{ol_block}
{ch_block}

需要修改的原文：
---
{old_content[:3000]}
---

请根据以下修改意见直接修改（保留好的部分）：

{edit_feedback}

**修改时必须仍然遵守上述所有设定约束。**
用户需求：{state['user_story']}""")
        state["edit_feedback"] = ""
        human_msg = "请在原文基础上修改卷纲，输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深小说策划编辑。使用 VolumeOutlineTool。

{ws_block}

{ol_block}

{ch_block}

用户需求：{state['user_story']}

══════════════════════════════════════
【生成规范 — 必须严格遵守】
══════════════════════════════════════
1. 至少分为2卷，每卷100章左右，包含大纲所有内容
2. 每卷必须包含:
   - 卷标题（精炼有吸引力）
   - 核心事件（发生在大纲框架内，地点/势力与世界观一致）
   - 大事件 （将卷内容拆分为若干事件，表明每个事件篇幅）
   - 人物发展（基于已有角色卡片，不可随意添加重要新角色）
   - 情感推进（符合角色性格和成长弧线）
   - 悬念设计（利用世界观中的未知/冲突）

3. 【严禁】:
   - 编造世界观中不存在的新地点/新势力作为主要场景
   - 人物行为超出世界观力量体系限制
   - 忽略大纲既定的主线走向自创分支
   - 各卷之间设定矛盾""")
        human_msg = "请根据世界观、大纲和人物设定生成分卷规划(至少2卷)。"

    result, ok = safe_stream_invoke(llm, VolumeOutlineTool,
                                     [system, HumanMessage(content=human_msg)],
                                     "📚 卷纲Agent 生成中...",
                                     fallback_key="volume_outline")
    volume_outline = result.volume_outline if ok else str(result)
    logger.log("卷纲Agent", f"完成: {len(volume_outline)}字")
    return {"volume_outline": volume_outline, "current_step": "volume_outline_agent"}


def _doc(title: str, content: str, note: str) -> str:
    if not content:
        return f"⚠ 【{title}】尚未生成，请根据已有信息合理推断。"
    return f"""
══════════════════════════════════════
【{title} — 必须严格遵循，不得有任何冲突】
{content}
══════════════════════════════════════
注意：{note}"""
