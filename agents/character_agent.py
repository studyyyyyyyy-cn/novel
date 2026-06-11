"""
L4 人物生成 Agent — 流式输出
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

    system = SystemMessage(content=f"""你是资深人物塑造专家。使用 CharacterCardTool。
每个人物以'## 身份_姓名'开头，至少3人至多8人。
含：基本信息/性格特点/背景故事/核心动机/关系网/成长弧线。

【世界观】{world_setting[:1200] if world_setting else '根据用户需求自行构建'}
【大纲】{outline[:1200] if outline else '根据用户需求自行构思'}
用户需求：{state['user_story']}""")

    result, ok = safe_stream_invoke(llm, CharacterCardTool,
                                     [system, HumanMessage(content="请生成所有人物卡片。")],
                                     "👥 人物Agent 生成中...",
                                     fallback_key="character_cards")
    cards_text = result.character_cards if ok else str(result)
    cards = _parse_character_cards(cards_text)

    logger.log("人物Agent", f"完成: {len(cards)}人")
    return {"character_cards": cards, "current_step": "character_agent"}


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
