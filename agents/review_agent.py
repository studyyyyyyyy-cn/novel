"""
审查 Agent

支持所有组件类型的动态审查：
- outline / worldbuilding / volume_outline / detailed_outline / chapter
- 自动从 review_criteria/ 加载对应评判标准
"""

from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from stream_utils import safe_stream_invoke
from review_criteria import load_criteria, get_label
from logger import get_logger


class ReviewResult:
    """审查结果封装"""
    def __init__(self, scores: dict, avg: float, passed: bool, comment: str, feedback: str):
        self.scores = scores
        self.avg = avg
        self.passed = passed
        self.comment = comment
        self.feedback = feedback

    def to_dict(self):
        return {
            "scores": self.scores, "avg": round(self.avg, 1),
            "passed": self.passed, "comment": self.comment, "feedback": self.feedback,
        }


def run_review_agent(state: NovelState, llm=None, review_type: str = "chapter") -> dict:
    """统一审查入口：根据 review_type 加载对应标准并审查

    Args:
        state: 项目状态
        review_type: 审查类型 (outline/worldbuilding/volume_outline/detailed_outline/chapter)
    """
    from config import create_llm
    review_llm = create_llm()
    logger = get_logger()
    label = get_label(review_type)

    # 1. 加载评判标准
    criteria = load_criteria(review_type)
    if not criteria:
        return {"review_passed": True, "review_comment": "无评判标准", "review_feedback": ""}

    # 2. 获取待审查内容
    content_key = _get_content_key(review_type)
    content = state.get(content_key, "")
    if not content:
        return {"review_passed": True, "review_comment": f"无{label}内容", "review_feedback": ""}

    logger.log("审查Agent", f"审查{label}({len(content)}字)...")

    # 3. 构建上下文
    context = _build_context(state, review_type)

    # 4. 动态构建审查 Schema
    ReviewSchema = _make_review_schema(review_type)

    system = SystemMessage(content=f"""你是极其严苛的出版级编辑，专精于{label}质量审查。

请严格按照以下评判标准进行审查：

{criteria}

{context}

请使用 ReviewTool 逐维度打分。

**关键要求 — improvement_suggestions 字段格式：**
- 必须以编号列表给出改进建议，格式为：1.xxx\n2.xxx\n3.xxx
- 优先级越高的建议排在越前面（第1条是最重要的）
- 每条建议一行，具体可执行，不要模糊描述
- 至少给出3条，最多8条""")

    msg = HumanMessage(content=f"审查以下{label}内容:\n\n{content[:5000]}\n\n刻薄严厉地逐维度打分。")

    result, ok = safe_stream_invoke(review_llm, ReviewSchema,
                                     [system, msg],
                                     f"🔍 审查{label}...",
                                     fallback_key="overall_comment")

    if ok:
        scores = _extract_scores(result, review_type)
        avg = sum(scores.values()) / max(len(scores), 1)
        passed = avg >= 8.0
        comment = getattr(result, "overall_comment", "") or ""
        feedback = getattr(result, "improvement_suggestions", "") or ""
        if not passed or not feedback:
            feedback = comment  # 回退
        logger.log("审查Agent",
                   f"{'/'.join(str(v) for v in scores.values())} = {avg:.1f} → {'✓' if passed else '✗'}")
        return {
            "review_passed": passed, "review_avg_score": avg,
            "review_scores": scores,
            "review_comment": comment, "review_feedback": feedback,
            "current_step": "review_agent",
        }
    else:
        text = str(result)
        return _parse_fallback(text, review_type)


def review_component(state, component_type, llm=None) -> dict:
    """便捷函数：审查指定组件并返回结果"""
    return run_review_agent(state, llm, component_type)


# ============================================================
# 内部辅助
# ============================================================

def _get_content_key(review_type: str) -> str:
    mapping = {
        "outline": "outline",
        "worldbuilding": "world_setting",
        "world_setting": "world_setting",
        "volume_outline": "volume_outline",
        "detailed_outline": "detailed_outline",
        "chapter": "chapters",  # 章节特殊处理
    }
    return mapping.get(review_type, review_type)


def _build_context(state: dict, review_type: str) -> str:
    """构建审查上下文"""
    parts = []
    if review_type != "worldbuilding" and review_type != "world_setting":
        ws = state.get("world_setting", "")
        if ws: parts.append(f"【世界观】{ws[:500]}")
    if review_type not in ("outline", "worldbuilding", "world_setting"):
        ol = state.get("outline", "")
        if ol: parts.append(f"【大纲】{ol[:500]}")
    if review_type not in ("volume_outline", "outline", "worldbuilding", "world_setting"):
        vo = state.get("volume_outline", "")
        if vo: parts.append(f"【卷纲】{vo[:500]}")
    if review_type not in ("detailed_outline", "volume_outline", "outline", "worldbuilding", "world_setting"):
        dl = state.get("detailed_outline", "")
        if dl: parts.append(f"【细纲】{dl[:500]}")
    return "\n".join(parts) if parts else ""


def _make_review_schema(review_type: str):
    """动态创建审查 Schema (pydantic v2 create_model)"""
    from pydantic import create_model, Field

    dims = _get_dimensions(review_type)
    fields = {
        "thinking": (str, Field(description="逐维度分析质量")),
        "overall_comment": (str, Field(description="总体评价")),
        "improvement_suggestions": (str, Field(description="具体改进建议，若不通过必须逐项列出")),
    }
    for key, label in dims:
        fields[key] = (int, Field(description=f"{label} (1-10)", ge=1, le=10))

    return create_model(f"Review_{review_type}", **fields)


def _get_dimensions(review_type: str) -> list:
    """获取各类型的评分维度"""
    dims = {
        "outline": [
            ("hierarchy", "阶层递进清晰度"), ("ceiling", "天花板与地板设计"),
            ("side_quests", "支线储备量"), ("anti_collapse", "防崩检查点"),
        ],
        "worldbuilding": [
            ("iceberg", "解谜式深度"), ("variety", "玩法多样性"),
            ("factions", "势力生态"), ("economy", "经济系统抗通胀"),
        ],
        "world_setting": [
            ("iceberg", "解谜式深度"), ("variety", "玩法多样性"),
            ("factions", "势力生态"), ("economy", "经济系统抗通胀"),
        ],
        "volume_outline": [
            ("rhythm", "卷内节奏密度"), ("hooks", "断章的艺术"),
            ("emotion_growth", "情感与成长绑定"), ("redundancy", "冗余检测"),
        ],
        "detailed_outline": [
            ("granularity", "可执行颗粒度"), ("continuity", "状态连续性记录"),
            ("flexibility", "弹性区间"), ("switching", "多线切换标记"),
        ],
        "chapter": [
            ("hook", "钩子-过程-落点"), ("info", "信息增量与效率"),
            ("emotion", "情绪曲线与爽感"), ("structure", "微戏剧结构"),
            ("detail", "细节与文笔"), ("consistency", "一致性与人工率"),
        ],
    }
    return dims.get(review_type, dims["chapter"])


def _extract_scores(result, review_type: str) -> dict:
    """从结构化结果提取评分字典"""
    dims = _get_dimensions(review_type)
    scores = {}
    for key, label in dims:
        try:
            val = getattr(result, key, 5)
            if isinstance(val, tuple):
                val = val[0] if val else 5
            scores[key] = int(val) if val else 5
        except (TypeError, ValueError):
            scores[key] = 5
    return scores


def _parse_fallback(text: str, review_type: str) -> dict:
    """文本解析回退"""
    import re
    dims = _get_dimensions(review_type)
    scores = {}
    for key, label in dims:
        m = re.search(rf'{label}[^\d]*(\d+)', text)
        scores[key] = int(m.group(1)) if m else 6
    avg = sum(scores.values()) / max(len(scores), 1)
    return {
        "review_passed": avg >= 8.0, "review_avg_score": avg,
        "review_scores": scores,
        "review_comment": text[:200], "review_feedback": text if avg < 8 else "",
        "current_step": "review_agent",
    }
