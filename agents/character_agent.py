"""
L4 人物生成 Agent

依赖: world_setting + outline
产出: 人物卡片列表 → projects/《小说》/人物卡/身份_姓名.md
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import CharacterCardTool
from logger import get_logger

_structured_output_supported = True


def _safe_invoke(llm, schema, messages, agent_name):
    global _structured_output_supported
    if _structured_output_supported:
        try:
            return llm.with_structured_output(schema).invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(agent_name, "结构化输出不支持，降级")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def run_character_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """人物Agent: 根据世界观+大纲生成人物卡片"""
    logger = get_logger()
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    user_story = state["user_story"]

    logger.log("人物Agent", "使用 CharacterCardTool 生成人物卡片...")

    system = SystemMessage(content=f"""你是一位资深人物塑造专家，擅长为小说设计有深度、有魅力的角色。

请使用你的【CharacterCardTool】工具：
1. 在 thinking 中分析故事需要什么类型的角色
2. 在 character_cards 中输出完整的人物卡片文档

每个卡片格式（以 ## 身份_姓名 开头）:

## 主角_姓名
### 基本信息
- 姓名: xxx
- 年龄: xx
- 外貌: xxx
- 身份/职业: xxx

### 性格特点
- 核心性格、优缺点

### 背景故事
- 简明前史

### 核心动机
- TA最想要什么

### 关系网
- 与其他主要角色的关系

### 成长弧线
- 故事中的变化方向

---

你必须设计至少3个、至多8个主要人物，包括但不限于: 主角、女主/重要配角、反派/对手。
人物之间要有化学反应——盟友、对手、情感纠葛。

参考素材：
【世界观】
{world_setting[:1500] if world_setting else '（尚未生成世界观，请根据用户需求自行构建世界背景）'}

【大纲】
{outline[:1500] if outline else '（尚未生成大纲，请根据用户需求自行构思故事走向）'}

用户需求：{user_story}""")

    msg = HumanMessage(content="请使用 CharacterCardTool 生成所有人物卡片。")

    result = _safe_invoke(llm, CharacterCardTool, [system, msg], "人物Agent")
    if isinstance(result, CharacterCardTool):
        cards_text = result.character_cards
    else:
        cards_text = str(result)

    # 解析人物卡片: 按 ## 分割
    cards = _parse_character_cards(cards_text)

    logger.log("人物Agent", f"完成: {len(cards)} 个人物")

    return {
        "character_cards": cards,
        "current_step": "character_agent",
    }


def _parse_character_cards(text: str) -> list:
    """将 Markdown 文本解析为人物卡片列表"""
    import re
    cards = []
    # 按 ## 分割
    sections = re.split(r'\n(?=## )', text)
    for section in sections:
        section = section.strip()
        if not section or not section.startswith('## '):
            continue
        # 解析标题: ## 身份_姓名
        header = section.split('\n')[0]
        header = header.replace('## ', '').strip()
        parts = header.split('_', 1)
        if len(parts) == 2:
            identity, name = parts
        else:
            identity, name = "角色", header
        cards.append({
            "name": name.strip(),
            "identity": identity.strip(),
            "content": section,
        })
    return cards
