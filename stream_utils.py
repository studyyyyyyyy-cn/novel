"""
流式输出工具

为所有 LLM 调用提供实时流式打印 + 结构化解析。

线程安全：所有 LLM 调用受全局执行锁保护，确保同一时间只有一个调用在执行。
"""
import sys
from langchain_core.messages import SystemMessage, HumanMessage
from execution_lock import execution_lock


def stream_llm(llm, messages, label: str = "") -> str:
    """流式调用 LLM，实时打印，返回完整文本"""
    if label:
        print(f"\n{'─'*45}")
        print(f"  {label}")
        print(f"{'─'*45}\n", end="", flush=True)

    full = []
    try:
        for chunk in llm.stream(messages):
            content = ""
            if hasattr(chunk, "content") and chunk.content:
                content = chunk.content
            elif isinstance(chunk, str):
                content = chunk
            if content:
                full.append(content)
                sys.stdout.write(content)
                sys.stdout.flush()
    except Exception:
        # 降级: 非流式
        response = llm.invoke(messages)
        text = response.content if hasattr(response, "content") else str(response)
        full.append(text)
        sys.stdout.write(text)
        sys.stdout.flush()

    print()  # 结尾换行
    return "".join(full)


def stream_structured(llm, schema, messages, label: str = ""):
    """流式打印 + 返回结构化对象。

    先用流式获取全文（实时显示），再尝试解析为 Pydantic 模型。
    解析失败则返回 None。
    """
    text = stream_llm(llm, messages, label)
    return _parse_text_to_model(text, schema)


def _parse_text_to_model(text: str, schema):
    """从已有文本中尝试解析为 Pydantic 模型（不调用 LLM）"""
    try:
        import json
        # 尝试从文本中提取 JSON
        brace_start = text.find('{')
        brace_end = text.rfind('}') + 1

        if brace_start >= 0 and brace_end > brace_start:
            json_str = text[brace_start:brace_end]
            data = json.loads(json_str)
            if isinstance(data, dict):
                return schema(**data)
            elif isinstance(data, list) and len(data) > 0:
                return schema(**data[0])
        return None
    except Exception:
        return None


@execution_lock.guard("LLM调用")
def safe_stream_invoke(llm, schema, messages, label: str = "", fallback_key: str = ""):
    """安全流式调用: 先尝试结构化流式，失败则回退到纯文本流式。

    线程安全：受全局执行锁保护。同一时间只有一个 LLM 调用在执行。
    如果已有调用在进行中，新调用会被拒绝（抛出 RuntimeError）。

    返回: (result, is_structured)
    - 如果结构化成功: (PydanticModel, True)
    - 如果回退: (str, False)
    """
    import traceback

    # 方式1: 尝试 with_structured_output (非流式但结构化)
    try:
        structured_llm = llm.with_structured_output(schema)
        result = structured_llm.invoke(messages)
        if result is not None:
            # 结构化调用成功，但也流式打印结果内容
            print(f"\n{'─'*45}")
            print(f"  {label}")
            print(f"{'─'*45}")
            # 打印结构化结果的主要内容
            for field_name, field_value in result:
                if isinstance(field_value, str) and len(field_value) > 20:
                    print(f"\n[{field_name}]:")
                    print(field_value[:2000])
                    if len(field_value) > 2000:
                        print(f"... [共{len(field_value)}字]")
            print()
            return (result, True)
    except Exception as e:
        # 结构化失败，fall through 到流式
        pass

    # 方式2: 流式 + 事后从已获取文本解析（不重调 LLM）
    text = stream_llm(llm, messages, label)

    parsed = _parse_text_to_model(text, schema)
    if parsed is not None:
        return (parsed, True)

    # 完全回退: 返回原始文本 (由调用方从 Markdown 中提取评分)
    return (text, False)
