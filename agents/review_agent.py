"""
审查 Agent — 根据 review_criteria/ 下的 MD 标准对各类组件进行评分与改进建议
"""
import re
from typing import List, Optional

from pydantic import BaseModel, Field, create_model
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from stream_utils import safe_stream_invoke
from review_criteria import load_criteria, parse_dimensions, REVIEW_TYPE_NAMES
from logger import get_logger

PASS_THRESHOLD = 8.0

_COMPONENT_KEYS = {
    "worldbuilding": "world_setting",
    "outline": "outline",
    "volume_outline": "volume_outline",
    "detailed_outline": "detailed_outline",
}


class _ReviewSuggestion(BaseModel):
    priority: int = Field(description="优先级1-10，数字越大越优先、越应先修改")
    content: str = Field(description="具体改进建议，一句话说清改什么、为什么")


def _safe_field_name(text: str) -> str:
    return re.sub(r"[^\w]", "_", text)[:30] or "dim"


def _make_review_schema(review_type: str):
    """根据评判标准动态创建 Pydantic 评分 Schema"""
    criteria = load_criteria(review_type)
    dimensions = parse_dimensions(criteria)

    fields = {
        "thinking": (str, Field(description="对照各维度分析内容优劣")),
        "overall_comment": (str, Field(description="总体评价，100字以内")),
    }
    for i, dim in enumerate(dimensions):
        key = f"score_{i + 1}_{_safe_field_name(dim)}"
        fields[key] = (int, Field(description=f"「{dim}」维度评分(1-10)", ge=1, le=10))

    fields["suggestions"] = (
        List[_ReviewSuggestion],
        Field(description="改进建议列表。priority 越大越优先，建议 3-8 条"),
    )

    model_name = f"{review_type.title().replace('_', '')}ReviewTool"
    return create_model(model_name, **fields), dimensions


def _strip_leading_number(text: str) -> str:
    """去除建议内容中 LLM 自带的编号前缀，避免与展示编号双重叠加。
    例如 "1. 修改xxx" → "修改xxx"、"[2] 调整yyy" → "调整yyy"。
    """
    return re.sub(r'^[\[（(]?\d+[\]）).,、:：\s]+', '', text).strip()


def _format_suggestions(suggestions: list) -> tuple[str, list[str]]:
    """按优先级排序，格式化为 1.xxx\\n2.xxx，返回 (文本, 建议列表)
    建议内容中的编号前缀会被自动去除，确保展示编号与建议文本不冲突。
    """
    sorted_s = sorted(suggestions, key=lambda s: getattr(s, "priority", 0), reverse=True)
    texts = [_strip_leading_number(s.content.strip()) for s in sorted_s if s.content.strip()]
    formatted = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    return formatted, texts


def _get_review_content(state: NovelState, review_type: str,
                        chapter_index: Optional[int] = None) -> str:
    if review_type == "chapter":
        idx = chapter_index if chapter_index is not None else state.get("chapter_index", 0)
        for ch in state.get("chapters", []):
            if ch.get("index") == idx:
                return ch.get("content", "")
        return ""

    key = _COMPONENT_KEYS.get(review_type)
    return state.get(key, "") if key else ""


def _build_context_block(state: NovelState, review_type: str) -> str:
    """为审查提供必要的参考上下文"""
    parts = []
    if review_type != "worldbuilding" and state.get("world_setting"):
        parts.append(f"【世界观参考】\n{state['world_setting'][:1500]}")
    if review_type in ("volume_outline", "detailed_outline", "chapter"):
        if state.get("outline"):
            parts.append(f"【大纲参考】\n{state['outline'][:1500]}")
    if review_type in ("detailed_outline", "chapter"):
        if state.get("volume_outline"):
            parts.append(f"【卷纲参考】\n{state['volume_outline'][:1500]}")
    if review_type == "chapter":
        if state.get("detailed_outline"):
            parts.append(f"【细纲参考】\n{state['detailed_outline'][:2000]}")
        chapter_plan = state.get("chapter_plan", [])
        idx = state.get("chapter_index", 0)
        for p in chapter_plan:
            if p.get("index") == idx:
                parts.append(f"【本章章纲】\n{p.get('plan_text', '')}")
                break
    return "\n\n".join(parts)


def _parse_review_from_text(text: str, dimensions: list[str]) -> tuple[dict, str, list]:
    """从 LLM 返回的 Markdown 审查报告中提取评分、总评和建议。
    当 Pydantic 结构化输出失败时用作降级解析。

    返回: (review_scores: dict, overall_comment: str, suggestions: list[_ReviewSuggestion])
    """
    # ── 1. 提取各维度评分 ──
    scores = {}
    for dim in dimensions:
        escaped = re.escape(dim)
        found = 0
        for pat in [
            rf'{escaped}\s*[：:]\s*(\d+)\s*/\s*10',
            rf'{escaped}\s*[：:]\s*(\d+)\s*分',
            rf'\*\*{escaped}\*\*\s*[：:]\s*(\d+)\s*/\s*10',
            rf'{escaped}.*?[：:]\s*(\d+)\s*/\s*10',
            rf'{escaped}\s*[：:]\s*(\d+)',
        ]:
            m = re.search(pat, text, re.MULTILINE)
            if m:
                val = int(m.group(1))
                if 1 <= val <= 10:
                    found = val; break
        scores[dim] = found

    # ── 2. 提取总体评价 ──
    overall = ""
    for pat in [
        r'#+\s*总体评价\s*\n+(.*?)(?=\n#+\s|\Z)',
        r'#+\s*最终结论\s*\n+(.*?)(?=\n#+\s|\Z)',
        r'#+\s*综合评价\s*\n+(.*?)(?=\n#+\s|\Z)',
    ]:
        m = re.search(pat, text, re.DOTALL)
        if m:
            overall = m.group(1).strip()[:800]; break
    if not overall:
        # 降级：取 "核心优势" 到 "最终结论" 之间的文本
        m = re.search(r'(?:核心优势|总体评价|综合评价).*?(?=\n#+\s|\Z)', text, re.DOTALL)
        if m:
            overall = m.group(0).strip()[:800]
        else:
            overall = text[:800]

    # ── 3. 提取建议 (多层降级策略) ──
    suggestions = _extract_suggestions_from_markdown(text)
    return scores, overall, suggestions


def _extract_suggestions_from_markdown(text: str) -> list:
    """从 Markdown 中用多种策略提取改进建议，按优先级排序并去重"""
    raw = []

    # ── 策略A: Markdown 表格 — 找所有表格行，提取 priority N + content ──
    for row in text.split('\n'):
        row = row.strip()
        if not row.startswith('|') or re.match(r'^\|[\s\-:|]+\|$', row):
            continue
        cells = [c.strip() for c in row.split('|')[1:-1]]
        if len(cells) < 2:
            continue
        # 找 priority 数字所在列
        prio = 0; prio_col = -1
        for ci, cell in enumerate(cells):
            m = re.match(r'^\*?\*?(\d+)\*?\*?$', cell)
            if m:
                prio = int(m.group(1)); prio_col = ci; break
        if not (1 <= prio <= 10):
            continue
        # 内容：优先取紧接 priority 后面的列（通常是"建议内容"列），
        # 其次取最长列，最后取最后一列
        content_cell = ''
        if prio_col + 1 < len(cells):
            content_cell = cells[prio_col + 1]
        if len(content_cell) < 8:
            # 找除 priority 列外最长的列
            others = [cells[i] for i in range(len(cells)) if i != prio_col]
            if others:
                content_cell = max(others, key=len)
        content = re.sub(r'\*+', '', content_cell).strip()
        if len(content) > 6:
            raw.append((prio, content[:300]))

    # ── 策略B: "改进建议" 段落中的编号列表 ──
    sug_section = re.search(
        r'(?:改进建议|建议|修改建议|优化建议).*?\n((?:(?:\d+\.\s*|[-•]\s*).+\n?)+)',
        text, re.DOTALL)
    if sug_section:
        items = re.split(r'\n(?=\d+\.\s|[-•]\s)', sug_section.group(1).strip())
        for i, item in enumerate(items):
            cleaned = re.sub(r'^\d+\.\s*|^[-•]\s*', '', item).strip()
            cleaned = re.sub(r'\*+', '', cleaned)  # 去 bold
            # 尝试从文本提取 priority
            prio_match = re.search(r'priority[：:\s]*(\d+)', cleaned, re.IGNORECASE)
            prio = int(prio_match.group(1)) if prio_match else (10 - min(i, 9))
            if 1 <= prio <= 10 and len(cleaned) > 8:
                raw.append((prio, cleaned[:300]))

    # ── 策略C: 全文中找 "priority: N" 邻近的句子 ──
    if not raw:
        for m in re.finditer(
            r'priority[：:\s]*(\d+)\s*[)）\n]?\s*(.+?)(?=\n\s*(?:priority|\d+\.\s|$))',
            text, re.IGNORECASE | re.DOTALL):
            prio = int(m.group(1))
            content = m.group(2).strip().replace('\n', ' ')[:300]
            if 1 <= prio <= 10 and len(content) > 8:
                raw.append((prio, content))

    # ── 策略D: 每项以 "**标题**：" 格式的建议 ──
    if not raw:
        bold_items = re.findall(r'\*\*(.+?)\*\*\s*[：:]\s*(.+?)(?=\n\*\*|\n\n|\Z)', text, re.DOTALL)
        for i, (title, detail) in enumerate(bold_items):
            combined = f"{title}：{detail.strip()[:200]}"
            combined = combined.replace('\n', ' ')
            prio_match = re.search(r'priority[：:\s]*(\d+)', combined, re.IGNORECASE)
            prio = int(prio_match.group(1)) if prio_match else (10 - min(i // 2, 9))
            if len(combined) > 10 and 1 <= prio <= 10:
                raw.append((prio, combined[:300]))

    # ── 策略E: 最低降级——找所有编号列表项 ──
    if not raw:
        for m in re.finditer(r'^\d+\.\s+\*?\*?(.+?)\*?\*?\s*[：:\n]', text, re.MULTILINE):
            content = m.group(1).strip()[:300]
            if len(content) > 8:
                raw.append((5, content))  # 默认优先级5

    # ── 去重 + 排序 ──
    seen = set()
    result = []
    for prio, content in sorted(raw, key=lambda x: -x[0]):
        key = content[:60]  # 前60字作去重键
        if key not in seen:
            seen.add(key)
            result.append(_ReviewSuggestion(priority=prio, content=content))
    return result


def run_review_agent(state: NovelState, llm, review_type: str = "chapter",
                     chapter_index: Optional[int] = None) -> dict:
    """
    审查指定组件，返回评分与改进建议。

    review_type: worldbuilding | outline | volume_outline | detailed_outline | chapter
    """
    logger = get_logger()
    type_name = REVIEW_TYPE_NAMES.get(review_type, review_type)
    logger.log("审查Agent", f"审查{type_name}...")

    content = _get_review_content(state, review_type, chapter_index)
    if not content or len(content.strip()) < 50:
        return {
            "review_passed": False,
            "review_avg_score": 0.0,
            "review_scores": {},
            "review_comment": f"{type_name}内容为空或过短，无法审查",
            "review_feedback": "",
            "review_suggestions": [],
            "current_step": "review_agent",
        }

    criteria = load_criteria(review_type)
    schema, dimensions = _make_review_schema(review_type)
    context = _build_context_block(state, review_type)

    if review_type == "chapter" and chapter_index is not None:
        title_info = f"第{chapter_index + 1}章"
    else:
        title_info = type_name

    system = SystemMessage(content=f"""你是资深小说编辑与审稿人。请严格依据以下评判标准，对「{title_info}」进行审查打分。

══════════════════════════════════════
【评判标准 — 必须逐条对照】
{criteria}
══════════════════════════════════════

审查要求：
1. 对每个维度给出 1-10 分（严苛打分，8分及以上才算优秀）
2. suggestions 中每条建议必须具体可执行，priority 越大表示越 urgent、越应先改
3. 建议按优先级从高到低排列（priority 10 最优先）

{f"【参考上下文】{chr(10)}{context}" if context else ""}""")

    human = HumanMessage(content=f"""请审查以下{type_name}内容：

---
{content[:8000]}
---

请给出各维度评分和改进建议。""")

    result, ok = safe_stream_invoke(
        llm, schema, [system, human],
        f"🔍 审查{type_name}...",
        fallback_key="overall_comment",
    )

    review_scores = {}
    suggestions_raw = []

    if ok:
        for i, dim in enumerate(dimensions):
            key = f"score_{i + 1}_{_safe_field_name(dim)}"
            score = getattr(result, key, 0)
            review_scores[dim] = score
        overall_comment = result.overall_comment or ""
        suggestions_raw = result.suggestions or []
    else:
        # 结构化解析失败 → 从 Markdown 文本中提取评分和建议
        raw_text = str(result)
        review_scores, overall_comment, suggestions_raw = _parse_review_from_text(
            raw_text, dimensions)

    scores_vals = [v for v in review_scores.values() if v > 0]
    avg_score = sum(scores_vals) / len(scores_vals) if scores_vals else 0.0
    review_passed = avg_score >= PASS_THRESHOLD

    review_feedback, suggestion_texts = _format_suggestions(suggestions_raw)

    logger.log("审查Agent", f"{type_name} 均分{avg_score:.1f} {'通过' if review_passed else '未通过'}")

    return {
        "review_passed": review_passed,
        "review_avg_score": round(avg_score, 1),
        "review_scores": review_scores,
        "review_comment": overall_comment,
        "review_feedback": review_feedback,
        "review_suggestions": suggestion_texts,
        "current_step": "review_agent",
    }
