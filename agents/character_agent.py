"""
L4 人物生成 Agent — 流式输出

依赖: world_setting + outline
必须严格遵循已有世界观和大纲设定，不得冲突。
"""
import re
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import CharacterCardTool
from stream_utils import safe_stream_invoke
from logger import get_logger


def run_character_agent(state: NovelState, llm) -> dict:
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")

    logger.log("人物Agent", "流式生成中...")

    # 构建依赖文档块（全文，不截断）
    ws_block = _build_doc_block("世界观设定", world_setting,
        "所有人物必须存在于上述世界观内。出生地、所属势力、能力体系、背景故事必须与世界观一致。")
    ol_block = _build_doc_block("故事大纲", outline,
        "人物设计必须服务于大纲中的故事走向和核心冲突。人物关系网和成长弧线必须与大纲匹配。")

    system = SystemMessage(content=f"""你是资深人物塑造专家。使用 CharacterCardTool。

{ws_block}

{ol_block}

用户需求：{state['user_story']}

══════════════════════════════════════
【生成规范 — 必须严格遵守】
══════════════════════════════════════

1. 每个人物以 '## 身份_姓名' 的二级标题开头
2. 不要生成无关路人角色
3. 每个人物卡片包含:
   - 基本信息（姓名/年龄/身份/所属势力/活动区域）
   - 性格特点（需与成长环境和所属势力相符）
   - 背景故事（必须发生在世界观已有的地点和历史框架内）
   - 核心动机（必须由世界观中的矛盾/冲突驱动）
   - 关系网（需利用世界观中已有的势力关系）
   - 成长弧线（需在大纲框架内）

4. 【严禁】:
   - 编造世界观中不存在的地点、势力、职业体系
   - 人物能力超越世界观设定的力量体系上限
   - 忽略世界观的历史事件设定（如人物年龄与历史时间线矛盾）
   - 脱离大纲主线设计无关人物""")

    result, ok = safe_stream_invoke(llm, CharacterCardTool,
                                     [system, HumanMessage(content="请根据世界观和大纲生成所有人物卡片。")],
                                     "👥 人物Agent 生成中...",
                                     fallback_key="character_cards")
    cards_text = result.character_cards if ok else str(result)
    cards = _parse_character_cards(cards_text)

    logger.log("人物Agent", f"完成: {len(cards)}人")
    return {"character_cards": cards, "current_step": "character_agent"}


def _build_doc_block(title: str, content: str, note: str) -> str:
    """构建引用文档块"""
    if not content:
        return f"⚠ 【{title}】尚未生成，请根据用户需求合理推断。"
    return f"""
══════════════════════════════════════
【{title} — 必须严格遵循，不得有任何冲突】
{content}
══════════════════════════════════════
注意：{note}"""


def run_add_character_agent(state: NovelState, llm, user_input: str = "") -> dict:
    """根据用户描述 + 世界观/大纲/已有角色，生成单个新人物卡"""
    from tools.schemas import SingleCharacterTool

    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])

    logger.log("新增人物Agent", f"根据描述生成新角色...")

    # 已有角色摘要
    existing_summary = "\n".join(
        f"- {c.get('identity','')}_{c.get('name','')}：{' '.join(c.get('content','').split(chr(10))[:3])[:200]}"
        for c in cards
    ) if cards else "（暂无已有角色）"

    ws_block = _build_doc_block("世界观设定", world_setting,
        "新角色必须存在于上述世界观内。出生地、所属势力、能力体系、背景故事必须与世界观一致。")
    ol_block = _build_doc_block("故事大纲", outline,
        "新角色的设计必须服务于大纲主线，不得脱离主线自创无关角色。")

    system = SystemMessage(content=f"""你是资深人物塑造专家。使用 SingleCharacterTool 生成单个人物卡片。

{ws_block}

{ol_block}

══════════════════════════════════════
【已有角色 — 新角色需与已有角色形成合理关系】
{existing_summary}
══════════════════════════════════════

用户需求：{state['user_story']}

══════════════════════════════════════
【生成规范 — 必须严格遵守】
══════════════════════════════════════

1. 以 '## 身份_姓名' 的二级标题开头
2. 包含：基本信息（姓名/年龄/身份/所属势力/活动区域）、性格特点、背景故事（必须在世界观已有的地点/历史框架内）、核心动机、关系网（与已有角色的关系）、成长弧线
3. 如用户指定了姓名和身份，请保留
4. 严禁编造世界观中不存在的地点、势力、职业体系
5. 人物能力不得超过世界观力量体系上限
6. 新角色必须对大纲主线有实质贡献""")

    human = HumanMessage(content=f"""请根据以下描述生成一个新角色：

---
{user_input}
---

要求：严格按照角色卡格式（## 身份_姓名），确保与世界观和大纲设定一致。""")

    result, ok = safe_stream_invoke(llm, SingleCharacterTool,
                                     [system, human],
                                     "👤 新增人物Agent 生成中...",
                                     fallback_key="character_card")
    card_text = result.character_card if ok else str(result)
    card = _parse_single_card(card_text, user_input)

    logger.log("新增人物Agent", f"完成: {card['identity']}_{card['name']}")
    return {"character_cards": [card], "current_step": "character_agent"}


def _parse_single_card(text: str, user_input: str = "") -> dict:
    """解析单个人物卡。从文本提取 ## 身份_姓名 格式的卡片"""
    # 尝试从文本中提取 ## heading
    m = re.search(r'##\s+(.+?)\n', text)
    if m:
        header = m.group(1).strip()
    else:
        # 从用户输入中猜测身份和姓名
        header = user_input.split('\n')[0].strip()[:40] or "角色_新角色"

    parts = header.split('_', 1)
    identity = parts[0].strip() if len(parts) >= 1 else "角色"
    name = parts[1].strip() if len(parts) >= 2 else header

    # 如果文本没有 ## 标题，补一个
    if not text.strip().startswith('## '):
        text = f"## {header}\n{text}"

    return {"name": name, "identity": identity, "content": text.strip()}


def _parse_character_cards(text: str) -> list:
    cards = []
    sections = re.split(r'\n(?=## )', text)
    for section in sections:
        section = section.strip()
        if not section or not section.startswith('## '):
            continue
        header = section.split('\n')[0].replace('## ', '').strip()
        parts = header.split('_', 1)
        identity, name = (parts[0], parts[1]) if len(parts) == 2 else ("角色", header)
        cards.append({"name": name.strip(), "identity": identity.strip(), "content": section})
    return cards
