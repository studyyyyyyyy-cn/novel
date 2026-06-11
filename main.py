"""
小说生成 Agent - 主入口

基于 LangGraph + ReAct 模式的小说生成系统（简化版，无 Reflection）。

工作流：
1. 从 input.txt 读取用户故事需求
2. ReAct 模式生成大纲
3. ReAct 模式生成细纲
4. 模型自动决定章节数量（3-8章）
5. 逐章生成（ReAct 模式，每章带思考）
6. 拼接完整小说
7. 保存到 output/YYYYMMDD_HHMMSS/ 目录

API 配置：使用 DeepSeek API（OpenAI 兼容格式）
"""

import os
import sys

from langchain_openai import ChatOpenAI

from graph import build_novel_graph
from logger import init_logger, get_logger


# ============================================================
# API 配置
# ============================================================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("请设置环境变量 OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")


def create_llm() -> ChatOpenAI:
    """创建并配置 LLM 实例"""
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=OPENAI_API_KEY,
        base_url=OPENAI_BASE_URL,
        temperature=0.8,
        max_tokens=4096,
        timeout=120,
        max_retries=2,
    )


def main():
    """主函数：执行小说生成流水线"""
    print("=" * 60)
    print("  小说生成 Agent - 基于 ReAct (简化版)")
    print("  LangGraph + DeepSeek API")
    print("=" * 60)
    print()

    # 1. 检查输入文件
    input_path = os.path.join(os.path.dirname(__file__), "input.txt")
    if not os.path.exists(input_path):
        print("[错误] 未找到 input.txt 文件，请创建并写入故事需求。")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        user_story = f.read().strip()

    if not user_story:
        print("[错误] input.txt 为空，请提供故事描述。")
        sys.exit(1)

    print(f"[输入] 用户需求: {user_story}")
    print()

    # 2. 初始化日志
    init_logger(user_story)
    logger = get_logger()
    print("[日志] 日志系统已初始化")

    # 3. 创建 LLM
    print("[LLM] 初始化 DeepSeek API...")
    llm = create_llm()
    print(f"  模型: {OPENAI_MODEL}")
    print(f"  地址: {OPENAI_BASE_URL}")
    print()

    # 4. 构建图
    print("[Graph] 构建 LangGraph 状态图（简化版，8 节点）...")
    graph = build_novel_graph(llm)
    print(f"  节点: read_input → outline → detailed_outline → chapter_loop → assemble → save")
    print()

    # 5. 执行
    print("[执行] 开始小说生成流水线...")
    print("-" * 60)
    print("  正在运行中，请耐心等待...")
    print()

    initial_state = {}

    try:
        config = {"configurable": {"thread_id": "novel-gen-1"}, "recursion_limit": 100}
        final_state = graph.invoke(initial_state, config)

        print("-" * 60)
        print("[完成] 小说生成流水线执行完毕!")
        print()

        # 6. 结果汇总
        print("=" * 60)
        print("  生成结果汇总")
        print("=" * 60)
        chapters = final_state.get("chapters", [])
        chapter_count = len(chapters)
        complete_novel = final_state.get("complete_novel", "")
        total_chars = len(complete_novel)
        output_dir = final_state.get("output_dir", "")

        print(f"  大纲字数     : {len(final_state.get('outline', ''))} 字")
        print(f"  细纲字数     : {len(final_state.get('detailed_outline', ''))} 字")
        print(f"  章节数量     : {chapter_count} 章")
        print(f"  小说总字数   : {total_chars} 字")
        print()
        if output_dir:
            print(f"  [输出] {output_dir}")
            print(f"    ├── 00_执行日志.txt")
            print(f"    ├── 01_大纲.txt")
            print(f"    ├── 02_细纲.txt")
            for i in range(chapter_count):
                print(f"    ├── 03_第{i+1:02d}章_*.txt")
            print(f"    └── 04_完整小说.txt")
        print("=" * 60)

    except Exception as e:
        print(f"\n[异常] 执行过程中出现错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
