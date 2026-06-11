"""
L2 规划层：任务分解

LLM 分析用户需求，将其拆解为多个 Plan（message），包括：
- worldbuilding (1个)
- outline (1个)
- detailed_outline (1个)
- chapter (N个，N = 3~8)
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from state import NovelState
from tools.schemas import PlanningOutput
from logger import get_logger

_structured_output_supported = True


def _safe_invoke(llm, schema, messages, step_name):
    global _structured_output_supported
    if _structured_output_supported:
        try:
            return llm.with_structured_output(schema).invoke(messages)
        except Exception:
            _structured_output_supported = False
            get_logger().log(step_name, "结构化输出不支持，降级为普通调用")
    response = llm.invoke(messages)
    return response.content if hasattr(response, "content") else str(response)


def planning_layer(state: NovelState, llm: ChatOpenAI) -> dict:
    """L2: 将用户需求拆解为多个 Plan（message 形式）"""
    logger = get_logger()
    user_story = state["user_story"]

    logger.log("L2-规划层", "开始拆解任务...")

    system = SystemMessage(content="""你是一位资深的项目规划专家，擅长将复杂的写作任务拆解为清晰的执行步骤。

请使用 PlanningOutput 工具输出你的规划。

你需要将用户的小说需求拆解为以下类型的 Plan（按依赖顺序）：

1. **worldbuilding** (世界观构建) — 1个
2. **outline** (大纲生成) — 1个
3. **character** (人物卡片) — 1个
4. **volume_outline** (分卷规划 ≥2卷) — 1个
5. **detailed_outline** (细纲展开) — 1个
6. **chapter** (章节撰写) — N个（N = 4~10章，根据故事复杂度决定）

每个 Plan 必须包含：
- id: 从1开始的顺序编号
- type: 上述4种类型之一
- description: 该任务的具体描述（中文）
- chapter_index: chapter类型的从0开始编号，其他类型填-1

输出格式示例：
{
  "thinking": "分析用户需求...",
  "plans": [
    {"id": 1, "type": "worldbuilding", "description": "构建世界观", "chapter_index": -1},
    {"id": 2, "type": "outline", "description": "生成大纲", "chapter_index": -1},
    {"id": 3, "type": "character", "description": "生成人物卡片", "chapter_index": -1},
    {"id": 4, "type": "volume_outline", "description": "分卷规划(≥2卷)", "chapter_index": -1},
    {"id": 5, "type": "detailed_outline", "description": "展开细纲", "chapter_index": -1},
    {"id": 6, "type": "chapter", "description": "第1章", "chapter_index": 0},
    ...
  ]
}

规划原则：
- 章节数量要根据故事类型合理设定（如都市爽文5-7章，短篇爱情4-5章）
- tasks 必须是 list 类型，含多个 PlanItem 对象
- 确保计划完整覆盖从世界观到最终成稿的全流程""")

    msg = HumanMessage(content=f"用户需求：{user_story}\n\n请使用 PlanningOutput 工具输出完整任务计划。")

    result = _safe_invoke(llm, PlanningOutput, [system, msg], "L2-规划层")

    if isinstance(result, PlanningOutput):
        plans_raw = result.plans
        thinking = result.thinking
    else:
        # 降级：尝试从文本中解析
        thinking = ""
        plans_raw = _parse_plans_from_text(str(result))

    # 确保每个plan有正确格式
    plans = []
    for i, p in enumerate(plans_raw):
        if isinstance(p, dict):
            plans.append({
                "id": p.get("id", i + 1),
                "type": p.get("type", "chapter"),
                "description": p.get("description", ""),
                "status": "pending",
                "chapter_index": p.get("chapter_index", -1),
            })

    # 如果没有有效的plan，创建默认plan
    if not plans:
        plans = _default_plans(user_story)

    # 统计
    plan_types = {}
    for p in plans:
        t = p.get("type", "unknown")
        plan_types[t] = plan_types.get(t, 0) + 1

    logger.log("L2-规划层", f"完成: {len(plans)}个Plan ({', '.join(f'{k}:{v}' for k,v in plan_types.items())})")

    return {
        "plans": plans,
        "current_step": "planning_layer",
    }


def _default_plans(user_story: str) -> list:
    """规划层失败时的默认计划（按依赖链排序）"""
    return [
        {"id": 1, "type": "worldbuilding", "description": "构建故事世界观", "status": "pending", "chapter_index": -1},
        {"id": 2, "type": "outline", "description": "生成故事大纲", "status": "pending", "chapter_index": -1},
        {"id": 3, "type": "character", "description": "生成人物卡片", "status": "pending", "chapter_index": -1},
        {"id": 4, "type": "volume_outline", "description": "生成分卷规划(≥2卷)", "status": "pending", "chapter_index": -1},
        {"id": 5, "type": "detailed_outline", "description": "展开细纲", "status": "pending", "chapter_index": -1},
        {"id": 6, "type": "chapter", "description": "第1章", "status": "pending", "chapter_index": 0},
        {"id": 7, "type": "chapter", "description": "第2章", "status": "pending", "chapter_index": 1},
        {"id": 8, "type": "chapter", "description": "第3章", "status": "pending", "chapter_index": 2},
        {"id": 9, "type": "chapter", "description": "第4章", "status": "pending", "chapter_index": 3},
        {"id": 10, "type": "chapter", "description": "第5章", "status": "pending", "chapter_index": 4},
    ]


def _parse_plans_from_text(text: str) -> list:
    """从普通文本中解析plan列表（降级方案）"""
    import json
    import re
    # 尝试提取JSON数组
    json_match = re.search(r'\[.*\]', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass
    return []
