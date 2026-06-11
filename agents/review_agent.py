"""
审查层 Agent

在正文生成后进入，参考世界观、细纲、人物卡，
以刻薄严厉的角度从6个维度打分。
平均分 < 8 → 退回重写（带回具体修改指令）。
"""

from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import ChapterReviewTool
from logger import get_logger


def run_review_agent(state: NovelState, llm=None) -> dict:
    """审查Agent: 6维度打分，平均<8分退回重写"""
    logger = get_logger()
    from config import create_llm
    review_llm = create_llm()  # 审查用标准LLM即可

    chapters = state.get("chapters", [])
    chapter_idx = state.get("chapter_index", 0)

    # 取当前章节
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
        f"- {c.get('identity','')}_{c.get('name','')}: {c.get('content','')[:100]}..."
        for c in cards
    )

    logger.log("审查Agent", f"审查《{chapter_title}》({len(chapter_content)}字)...")

    system = SystemMessage(content=f"""你是一位极其严苛的出版级小说编辑，以刻薄毒舌著称。你的任务是审查章节《{chapter_title}》，从6个维度打分(1-10)。

审查标准：

一、钩子-过程-落点闭环
- 开篇几百字有没有悬念/冲突/情绪引子让人"再看一眼"
- 过程是否紧紧围绕核心事件，有无游离注水
- 结尾断在哪里：给了爽感/答案，还是抛出更强悬念

二、信息增量与叙事效率
- 有效信息：推进剧情、揭示秘密、刻画人物新侧面、制造有效情绪
- 无用信息：大段回顾前情、重复设定、无关闲聊=水章
- 节奏密度：即便是过渡章也应塞满人物互动与信息

三、情绪曲线与即时爽感
- 微情绪单元：即便铺垫期也应有小趣味小互动小幽默
- 爽点兑现：打脸/升级/收获是否到位，压抑后的爆发是否给出明确情绪报偿
- 情绪基调：意图是笑/燃/甜/紧张/悬疑，最终效果是否达到

四、单章微戏剧结构
- 主角本章的小目标与具体阻力
- 行动逻辑与反应弧光
- 本章开始vs结束时，局势/关系/认知有无变化→无变化=无存在必要

五、细节与文笔
- 视点控制：是否清晰，有无随意跳转
- 画面呈现：关键场景是"演出来"还是"说出来"
- 密度：段落是否过长，形容词是否堆砌，比喻是否老套

六、一致性与人工率
- 人物动机是否经得起推敲，性格对不对
- 内容有无与世界观冲突
- 能否察觉不是人写的（AI味）

请使用 ChapterReviewTool 输出审查结果。如果平均分<8，improvement_suggestions必须逐项列出每项的具体修改指令。

参考：
【世界观】{world_setting[:600]}
【细纲】{detailed_outline[:800]}
【人物】{chars_summary}""")

    msg = HumanMessage(content=f"""请审查以下章节：

### {chapter_title}
{chapter_content[:5000]}

以刻薄严厉的角度打分。如果不好，直接指出问题。""")

    try:
        structured_llm = review_llm.with_structured_output(ChapterReviewTool)
        result = structured_llm.invoke([system, msg])
    except Exception:
        response = review_llm.invoke([system, msg])
        text = response.content if hasattr(response, "content") else str(response)
        # 解析文本
        return _parse_review_result(text)

    if isinstance(result, ChapterReviewTool):
        avg = (result.hook_score + result.info_score + result.emotion_score +
               result.structure_score + result.detail_score + result.consistency_score) / 6.0
        passed = avg >= 8.0

        logger.log("审查Agent",
                   f"得分: {result.hook_score}/{result.info_score}/{result.emotion_score}/"
                   f"{result.structure_score}/{result.detail_score}/{result.consistency_score} "
                   f"= {avg:.1f} → {'✓通过' if passed else '✗退回'}")

        return {
            "review_passed": passed,
            "review_avg_score": avg,
            "review_scores": {
                "hook": result.hook_score, "info": result.info_score,
                "emotion": result.emotion_score, "structure": result.structure_score,
                "detail": result.detail_score, "consistency": result.consistency_score,
            },
            "review_comment": result.overall_comment,
            "review_feedback": result.improvement_suggestions if not passed else "",
            "current_step": "review_agent",
        }
    else:
        return _parse_review_result(str(result))


def _parse_review_result(text: str) -> dict:
    """从文本中解析审查结果（降级方案）"""
    import re
    scores = []
    for label in ['hook', 'info', 'emotion', 'structure', 'detail', 'consistency']:
        m = re.search(rf'{label}[^\d]*(\d+)', text, re.IGNORECASE)
        scores.append(int(m.group(1)) if m else 6)
    avg = sum(scores) / 6.0
    return {
        "review_passed": avg >= 8.0,
        "review_avg_score": avg,
        "review_scores": dict(zip(['hook','info','emotion','structure','detail','consistency'], scores)),
        "review_comment": text[:200],
        "review_feedback": text if avg < 8 else "",
        "current_step": "review_agent",
    }
