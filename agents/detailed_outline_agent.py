"""
L4 细纲生成 Agent — 流式输出，按卷生成

依赖: world_setting + outline + volume_outline + character_cards
必须严格遵循已有设定，不得冲突。

v2: 按卷分为多个文件（第一卷细纲.md, 第二卷细纲.md...）
    第1卷原逻辑；后续卷注入前卷细纲作为参考。
"""
import re
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import DetailedOutlineTool, ChapterCountTool
from stream_utils import safe_stream_invoke
from logger import get_logger
from outline_parser import parse_volume_count, get_previous_volumes_outlines, _parse_volumes


def run_detailed_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    volume_outline = state.get("volume_outline", "")
    edit_feedback = state.get("edit_feedback", "")
    cards = state.get("character_cards", [])
    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    # ── 确定卷数与各卷章节范围 ──
    total_volumes = max(1, parse_volume_count(volume_outline))
    all_vol_info = _parse_volumes(volume_outline)  # [{num, name, start_ch, end_ch}, ...]
    # 建立卷号→章节范围映射
    vol_range_map = {v["num"]: v for v in all_vol_info}
    existing_outlines = state.get("detailed_outlines", {})

    # 如果 edit_feedback 指定了卷号，只修改那卷
    target_volume = _parse_feedback_volume(edit_feedback)
    if target_volume and edit_feedback:
        return _modify_single_volume(
            state, llm, target_volume, total_volumes,
            world_setting, outline, volume_outline, chars_summary,
            edit_feedback, existing_outlines)

    # ── 全量生成：逐卷生成细纲 ──
    logger.log("细纲Agent", f"按卷生成细纲，共 {total_volumes} 卷")
    new_outlines = {}

    for vol in range(1, total_volumes + 1):
        if edit_feedback and not _volume_in_feedback(vol, edit_feedback):
            # 非目标卷，保留已有
            if vol in existing_outlines:
                new_outlines[vol] = existing_outlines[vol]
            continue

        prev_context = get_previous_volumes_outlines(
            {**existing_outlines, **new_outlines}, vol)

        vol_label = f"第{vol}卷"
        logger.log("细纲Agent", f"生成 {vol_label}细纲...")

        vol_info = vol_range_map.get(vol, {})
        detailed = _generate_volume_outline(
            llm, vol, total_volumes, world_setting, outline,
            volume_outline, chars_summary, prev_context,
            state.get("user_story", ""),
            vol_info.get("start_ch", 1), vol_info.get("end_ch", 10))

        if detailed:
            new_outlines[vol] = detailed
        elif vol in existing_outlines:
            new_outlines[vol] = existing_outlines[vol]  # fallback

    # ── 统计章节数 ──
    chapter_count = _decide_chapter_count(llm, new_outlines, state)

    # ── 拼接完整细纲（向后兼容） ──
    full_text = _concat_outlines(new_outlines)

    logger.log("细纲Agent", f"完成: {len(new_outlines)}卷细纲, {chapter_count}章")

    return {
        "detailed_outline": full_text,
        "detailed_outlines": new_outlines,
        "chapter_count": chapter_count,
        "current_step": "detailed_outline_agent",
    }


# ═══════════════════════════════════════
# 内部函数
# ═══════════════════════════════════════

def _generate_volume_outline(llm, vol: int, total: int,
                              world_setting, outline, volume_outline,
                              chars_summary, prev_context, user_story,
                              ch_start: int = 1, ch_end: int = 10) -> str:
    """生成单卷细纲"""
    ch_count = ch_end - ch_start + 1
    ws_block = _doc("世界观设定", world_setting,
        "每章的地点/势力/规则使用必须与世界观一致。")
    ol_block = _doc("故事大纲", outline,
        "细纲展开必须忠于大纲主线，所有分支必须服务于核心冲突。")
    vo_block = _doc("卷纲", volume_outline,
        "细纲必须按卷纲规划的章节范围展开，不可偏离各卷主题。")
    ch_block = _doc("人物卡片", chars_summary,
        "每章的人物行为和发展必须基于已有角色设定。")

    vol_note = (
        f"你正在生成的是第{vol}卷（共{total}卷）的细纲。\n\n"
        f"【章节范围 — 硬性指标】\n"
        f"本卷共 {ch_count} 章，章节编号从 第{ch_start}章 到 第{ch_end}章。\n"
        f"你必须精确生成 {ch_count} 章，一章不少，一章不多。"
    )
    if vol > 1:
        vol_note += (
            f"\n\n下面提供了前{vol-1}卷的完整细纲作为参考。"
            f"请确保：\n"
            f"1. 本章节号从第{ch_start}章开始（不是从第1章开始）\n"
            f"2. 人物状态、情节线索与前卷无缝衔接\n"
            f"3. 不要重复前卷已写完的情节\n"
            f"4. 承接前卷遗留的伏笔和冲突"
        )
    if prev_context:
        vol_note += f"\n\n{prev_context}"

    system = SystemMessage(content=f"""你是资深小说策划编辑。使用 DetailedOutlineTool。

{ws_block}

{ol_block}

{vo_block}

{ch_block}

用户需求：{user_story}

══════════════════════════════════════
【生成规范 — 必须严格遵守】
══════════════════════════════════════
{vol_note}

1. 按章划分，每章包含:
   - 章节标题
   - 核心事件（地点/势力必须引用世界观中的真实名称）
   - 人物发展（只能使用已有角色和临时NPC）
   - 情感推进
2. 每章目标3000字左右
3. 各章之间逻辑连贯，符合大纲和卷纲的规划
4. 必须精确生成{ch_count}章（从第{ch_start}章到第{ch_end}章），一章不少、一章不多。
5. 每章编号必须连续，从第{ch_start}章开始依次递增。
6. 完成本卷卷纲指定的所有内容。
7. 自行填充npc小事件确保每几章都有完整的故事，每几章都应该有起承转合。

8. 【严禁】:
   - 使用世界观中不存在的地名/势力名
   - 与大纲主线冲突的支线
   - 超出卷纲规划的本卷章节范围
   - 引入未在人物卡片中定义的重要新角色
   - 一章只有一个情节""")

    human_msg = HumanMessage(content=f"请为第{vol}卷生成细纲。")
    r1, ok1 = safe_stream_invoke(llm, DetailedOutlineTool,
                                  [system, human_msg],
                                  f"📝 细纲Agent 第{vol}卷...",
                                  fallback_key="detailed_outline")
    return r1.detailed_outline if ok1 else str(r1)


def _modify_single_volume(state, llm, vol, total_volumes,
                           world_setting, outline, volume_outline,
                           chars_summary, edit_feedback, existing_outlines):
    """按反馈修改单卷细纲"""
    logger = get_logger()
    old_content = existing_outlines.get(vol, state.get("detailed_outline", ""))
    prev_context = get_previous_volumes_outlines(existing_outlines, vol)

    ws_block = _doc("世界观设定", world_setting,
        "每章的地点/势力/规则使用必须与世界观一致。")
    ol_block = _doc("故事大纲", outline,
        "细纲展开必须忠于大纲主线。")
    vo_block = _doc("卷纲", volume_outline,
        "细纲必须按卷纲规划的章节范围展开。")
    ch_block = _doc("人物卡片", chars_summary,
        "每章的人物行为和发展必须基于已有角色设定。")

    system = SystemMessage(content=f"""你是资深小说策划编辑。请在已有第{vol}卷细纲基础上修改（而非重写）。

{ws_block}
{ol_block}
{vo_block}
{ch_block}

{prev_context}

需要修改的第{vol}卷细纲原文：
---
{old_content[:4000]}
---

请根据以下修改意见直接修改（保留好的部分）：

{edit_feedback}

**修改时必须仍然遵守上述所有设定约束。**
用户需求：{state['user_story']}""")
    state["edit_feedback"] = ""

    human_msg = HumanMessage(content=f"请修改第{vol}卷细纲，输出修改后的完整版本。")
    r1, ok1 = safe_stream_invoke(llm, DetailedOutlineTool,
                                  [system, human_msg],
                                  f"📝 细纲Agent 修改第{vol}卷...",
                                  fallback_key="detailed_outline")
    new_content = r1.detailed_outline if ok1 else str(r1)

    new_outlines = dict(existing_outlines)
    new_outlines[vol] = new_content
    full_text = _concat_outlines(new_outlines)
    chapter_count = _decide_chapter_count(llm, new_outlines, state)

    return {
        "detailed_outline": full_text,
        "detailed_outlines": new_outlines,
        "chapter_count": chapter_count,
        "current_step": "detailed_outline_agent",
    }


def _decide_chapter_count(llm, outlines: dict, state) -> int:
    """根据全部细纲决定章节数"""
    logger = get_logger()
    full = _concat_outlines(outlines)
    chapter_count = state.get("chapter_count", 0)
    if chapter_count >= 3 and state.get("edit_feedback"):
        logger.log("细纲Agent", f"修改模式: 复用章节数 {chapter_count}")
        return chapter_count

    logger.log("细纲Agent", "统计章节数...")
    prompt = f"使用 ChapterCountTool 决定章节数(3-30)。细纲: {full[:2000]}"
    r2, ok2 = safe_stream_invoke(llm, ChapterCountTool,
                                  [HumanMessage(content=prompt)],
                                  "🔢 章节数决策...",
                                  fallback_key="chapter_count")
    if ok2:
        return max(3, min(30, r2.chapter_count))
    nums = re.findall(r'\d+', str(r2))
    return max(3, min(30, int(nums[0]) if nums else 8))


def _concat_outlines(outlines: dict) -> str:
    """拼接所有卷细纲为完整文本"""
    parts = []
    for v in sorted(outlines.keys()):
        parts.append(f"## 第{v}卷细纲\n\n{outlines[v]}")
    return "\n\n".join(parts)


def _parse_feedback_volume(feedback: str) -> int:
    """从 edit_feedback 中解析目标卷号，如 '修改第2卷'→2，未指定→0"""
    if not feedback:
        return 0
    m = re.search(r'第\s*(\d+)\s*卷', feedback)
    if m:
        return int(m.group(1))
    m = re.search(r'[Vv]ol(?:ume)?\s*(\d+)', feedback)
    if m:
        return int(m.group(1))
    return 0


def _volume_in_feedback(vol: int, feedback: str) -> bool:
    """检查 feedback 是否涉及指定卷"""
    target = _parse_feedback_volume(feedback)
    if target:
        return target == vol
    return True  # 未指定卷号则适用全部


def _doc(title: str, content: str, note: str) -> str:
    if not content:
        return f"⚠ 【{title}】尚未生成，请根据已有信息合理推断。"
    return f"""
══════════════════════════════════════
【{title} — 必须严格遵循，不得有任何冲突】
{content}
══════════════════════════════════════
注意：{note}"""
