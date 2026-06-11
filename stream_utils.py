"""
流式输出工具

为所有 LLM 调用提供实时流式打印 + 结构化解析。
"""
import sys
from langchain_core.messages import SystemMessage, HumanMessage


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
    解析失败则返回原始文本。
    """
    text = stream_llm(llm, messages, label)

    # 尝试解析为结构化输出
    try:
        import json
        # 尝试从文本中提取 JSON
        brace_start = text.find('{')
        brace_end = text.rfind('}') + 1
        bracket_start = text.find('[')
        bracket_end = text.rfind(']') + 1

        if brace_start >= 0 and brace_end > brace_start:
            json_str = text[brace_start:brace_end]
            data = json.loads(json_str)
            if isinstance(data, dict):
                return schema(**data)
            elif isinstance(data, list) and len(data) > 0:
                return schema(**data[0])

        # JSON解析失败时尝试 Pydantic 的 model_validate
        # 把整个文本当作一个字段的值
        return None  # 标记为需要回退
    except Exception:
        return None


def safe_stream_invoke(llm, schema, messages, label: str = "", fallback_key: str = ""):
    """安全流式调用: 先尝试结构化流式，失败则回退到纯文本流式。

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

    # 方式2: 流式 + 事后解析
    text = stream_llm(llm, messages, label)

    # 尝试从流式文本解析结构化对象
    parsed = stream_structured(llm, schema, messages, "")  # 不再重复流式
    if parsed is not None:
        return (parsed, True)

    # 完全回退: 返回原始文本
    return (text, False)
