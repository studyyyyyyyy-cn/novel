"""
审查层 Agent — 流式输出

6维度严苛打分，平均<8退回重写。
"""
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import ChapterReviewTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_review_agent(state: NovelState, llm=None) -> dict:
    logger = get_logger()
    from config import create_llm
    review_llm = create_llm()

    chapters = state.get("chapters", [])
    chapter_idx = state.get("chapter_index", 0)
    current = [c for c in chapters if c.get("index") == chapter_idx]
    if not current:
        return {"review_passed": True, "review_feedback": ""}

    ch = current[-1]
    chapter_content = ch.get("content", "")
    chapter_title = ch.get("title", "")
    world_setting = state.get("world_setting", "")
    detailed_outline = state.get("detailed_outline", "")
    cards = state.get("character_cards", [])

    chars_summary = "\n".join(
        f"- {c.get('identity','')}_{c.get('name','')}" for c in cards
    )

    logger.log("审查Agent", f"审查《{chapter_title}》({len(chapter_content)}字)...")

    system = SystemMessage(content=f"""你是极其严苛的出版级编辑。审查《{chapter_title}》，6维度1-10打分。

一、钩子-过程-落点: 开篇悬念/过程紧凑/结尾下钩
二、信息增量与效率: 有效推进/无注水/节奏密度
三、情绪曲线与爽感: 微情绪单元/爽点兑现/情绪到位
四、微戏剧结构: 目标冲突/行动反应/局势变化
五、细节与文笔: 视点清晰/场景演示/无水分
六、一致性与人工率: 动机合理/无世界观冲突/不似AI所写

平均<8则 improvement_suggestions 逐项列出修改指令。

【世界观】{world_setting[:400]}
【细纲】{detailed_outline[:600]}
【人物】{chars_summary}""")

    msg = HumanMessage(content=f"审查以下章节:\n\n### {chapter_title}\n{chapter_content[:4000]}\n\n刻薄严厉地打分。")

    result, ok = safe_stream_invoke(review_llm, ChapterReviewTool,
                                     [system, msg],
                                     f"🔍 审查《{chapter_title}》...",
                                     fallback_key="overall_comment")

    if ok:
        scores = [result.hook_score, result.info_score, result.emotion_score,
                  result.structure_score, result.detail_score, result.consistency_score]
        avg = sum(scores) / 6.0
        passed = avg >= 8.0
        logger.log("审查Agent",
                   f"{'/'.join(str(s) for s in scores)} = {avg:.1f} → {'✓' if passed else '✗退回'}")
        return {
            "review_passed": passed, "review_avg_score": avg,
            "review_scores": {"hook": scores[0], "info": scores[1], "emotion": scores[2],
                              "structure": scores[3], "detail": scores[4], "consistency": scores[5]},
            "review_comment": result.overall_comment,
            "review_feedback": result.improvement_suggestions if not passed else "",
            "current_step": "review_agent",
        }
    else:
        return _parse_review_result(str(result))


def _parse_review_result(text: str) -> dict:
    import re
    scores = []
    for label in ['hook', 'info', 'emotion', 'structure', 'detail', 'consistency']:
        m = re.search(rf'{label}[^\d]*(\d+)', text, re.IGNORECASE)
        scores.append(int(m.group(1)) if m else 6)
    avg = sum(scores) / 6.0
    return {
        "review_passed": avg >= 8.0, "review_avg_score": avg,
        "review_scores": dict(zip(['hook','info','emotion','structure','detail','consistency'], scores)),
        "review_comment": text[:200],
        "review_feedback": text if avg < 8 else "",
        "current_step": "review_agent",
    }
