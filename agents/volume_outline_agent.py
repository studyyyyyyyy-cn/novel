"""
L4 卷纲生成 Agent

依赖: world_setting + outline + character_cards
要求: 至少2卷
工具: VolumeOutlineTool
"""
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from state import NovelState
from tools.schemas import VolumeOutlineTool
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


def run_volume_outline_agent(state: NovelState, llm: ChatOpenAI) -> dict:
    """卷纲Agent: 根据世界观+大纲+人物生成分卷规划(≥2卷)"""
    logger = get_logger()
    user_story = state["user_story"]
    world_setting = state.get("world_setting", "")
    outline = state.get("outline", "")
    cards = state.get("character_cards", [])

    # 构建人物摘要
    chars_summary = ""
    for c in cards:
        chars_summary += f"- {c.get('identity','')}_{c.get('name','')}: {c.get('content','')[:200]}...\n"

    logger.log("卷纲Agent", "使用 VolumeOutlineTool 生成分卷规划(≥2卷)...")

    system = SystemMessage(content=f"""你是一位资深小说策划编辑。请将故事划分为至少2卷。

请使用你的【VolumeOutlineTool】工具输出分卷规划。

分卷原则：
- **至少2卷**，视故事规模2-4卷
- 每卷有完整的叙事弧线
- 卷与卷之间自然承接和升级

每卷必须包含：
- 卷标题
- 本卷核心事件
- 包含的章节范围(如第1-3章)
- 人物发展重点
- 情感线推进
- 悬念/高潮设计

参考素材：
【世界观】{world_setting[:1000]}
【大纲】{outline[:1500]}
【人物】{chars_summary}
用户需求：{user_story}""")

    result = _safe_invoke(llm, VolumeOutlineTool,
                          [system, HumanMessage(content="请生成分卷规划(至少2卷)。")],
                          "卷纲Agent")
    if isinstance(result, VolumeOutlineTool):
        volume_outline = result.volume_outline
    else:
        volume_outline = str(result)

    logger.log("卷纲Agent", f"完成: {len(volume_outline)}字")

    return {"volume_outline": volume_outline, "current_step": "volume_outline_agent"}
