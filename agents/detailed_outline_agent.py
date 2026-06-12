"""
L4 细纲生成 Agent — 流式输出

依赖: world_setting + outline + volume_outline + character_cards
必须严格遵循已有设定，不得冲突。
"""
import re
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import DetailedOutlineTool, ChapterCountTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_detailed_outline_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    volume_outline = state.get("volume_outline", "")
    old_content = state.get("detailed_outline", "")
    edit_feedback = state.get("edit_feedback", "")
    cards = state.get("character_cards", [])
    chars_summary = "\n".join(f"- {c.get('identity','')}_{c.get('name','')}" for c in cards)

    # 构建依赖文档块（全文，不截断）
    ws_block = _doc("世界观设定", world_setting,
        "每章的地点/势力/规则使用必须与世界观一致。")
    ol_block = _doc("故事大纲", outline,
        "细纲展开必须忠于大纲主线，所有分支必须服务于核心冲突。")
    vo_block = _doc("卷纲", volume_outline,
        "细纲必须按卷纲规划的章节范围展开，不可偏离各卷主题。")
    ch_block = _doc("人物卡片", chars_summary,
        "每章的人物行为和发展必须基于已有角色设定。")

    # 工具1: 细纲
    logger.log("细纲Agent", "工具1/2: 流式生成细纲..." + (" (按反馈修改)" if edit_feedback else ""))

    if edit_feedback and old_content:
        system = SystemMessage(content=f"""你是资深小说策划编辑。在已有细纲基础上修改（而非重写）。

{ws_block}
{ol_block}
{vo_block}
{ch_block}

需要修改的原文：
---
{old_content[:4000]}
---

请根据以下修改意见直接修改（保留好的部分）：

{edit_feedback}

**修改时必须仍然遵守上述所有设定约束。**
用户需求：{state['user_story']}""")
        state["edit_feedback"] = ""
        human_msg = "请在原文基础上修改细纲，输出修改后的完整版本。"
    else:
        system = SystemMessage(content=f"""你是资深小说策划编辑。使用 DetailedOutlineTool。

{ws_block}

{ol_block}

{vo_block}

{ch_block}

用户需求：{state['user_story']}

══════════════════════════════════════
【生成规范 — 必须严格遵守】
══════════════════════════════════════
1. 按卷+章划分，每章包含:
   - 章节标题
   - 核心事件（地点/势力必须引用世界观中的真实名称）
   - 人物发展（只能使用已有角色）
   - 情感推进
2. 每章目标3000字左右
3. 各章之间逻辑连贯，符合大纲和卷纲的规划

4. 【严禁】:
   - 使用世界观中不存在的地名/势力名
   - 与大綱主线冲突的支线
   - 超出卷纲规划的章节范围
   - 引入未在人物卡片中定义的重要新角色""")
        human_msg = "请根据世界观、大纲、卷纲和人物设定展开细纲。"

    r1, ok1 = safe_stream_invoke(llm, DetailedOutlineTool,
                                  [system, HumanMessage(content=human_msg)],
                                  "📝 细纲Agent 生成中...",
                                  fallback_key="detailed_outline")
    detailed_outline = r1.detailed_outline if ok1 else str(r1)
    logger.log("细纲Agent", f"工具1完成: {len(detailed_outline)}字")

    # 工具2: 章节数（修改模式下复用已有章节数，不重新计算）
    chapter_count = state.get("chapter_count", 0)
    if edit_feedback and chapter_count >= 3:
        logger.log("细纲Agent", f"修改模式: 复用章节数 {chapter_count}")
    else:
        logger.log("细纲Agent", "工具2/2: 决定章节数...")
        prompt = f"使用 ChapterCountTool 决定章节数(3-15)。细纲: {detailed_outline[:1500]}"
        r2, ok2 = safe_stream_invoke(llm, ChapterCountTool,
                                      [HumanMessage(content=prompt)],
                                      "🔢 章节数决策...",
                                      fallback_key="chapter_count")
        if ok2:
            chapter_count = max(3, min(15, r2.chapter_count))
        else:
            nums = re.findall(r'\d+', str(r2))
            chapter_count = max(3, min(15, int(nums[0]) if nums else 8))
        logger.log("细纲Agent", f"工具2完成: {chapter_count}章")

    return {"detailed_outline": detailed_outline, "chapter_count": chapter_count,
            "current_step": "detailed_outline_agent"}


def _doc(title: str, content: str, note: str) -> str:
    if not content:
        return f"⚠ 【{title}】尚未生成，请根据已有信息合理推断。"
    return f"""
══════════════════════════════════════
【{title} — 必须严格遵循，不得有任何冲突】
{content}
══════════════════════════════════════
注意：{note}"""
