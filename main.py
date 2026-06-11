"""
小说生成 Agent - 主入口

六层架构：
L1 输入层 ── 读取用户需求
L2 规划层 ── 将任务拆解为多个 Plan（message）
L3 分发层 ── 按 Plan 类型分发给不同 Agent
L4 Agents层 ─ 世界观Agent / 大纲Agent / 细纲Agent / 章节Agent（各有自己的工具）
L5 Replan层 ─ 检查 Plan 完成状态，未完成则循环回 L3
L6 输出层 ── 保存日志+世界观+大纲+章节到时间戳目录

API: DeepSeek（OpenAI 兼容）
"""

import os
import sys
from config import create_llm, OPENAI_MODEL, OPENAI_BASE_URL
from graph import build_novel_graph
from logger import init_logger, get_logger


def main():
    """主函数：执行六层架构小说生成流水线"""
    print("=" * 60)
    print("  小说生成 Agent — 六层架构")
    print("  L1输入 → L2规划 → L3分发 → L4Agents → L5Replan → L6输出")
    print("=" * 60)
    print()

    # 1. 检查输入
    input_path = os.path.join(os.path.dirname(__file__), "input.txt")
    if not os.path.exists(input_path):
        print("[错误] 未找到 input.txt 文件，请创建并写入故事需求。")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        user_story = f.read().strip()

    if not user_story:
        print("[错误] input.txt 为空。")
        sys.exit(1)

    print(f"[L1-输入] {user_story}")
    print()

    # 2. 日志
    init_logger(user_story)
    print("[日志] 日志系统已初始化")

    # 3. LLM
    print("[LLM] 初始化 DeepSeek API...")
    llm = create_llm()
    print(f"  模型: {OPENAI_MODEL}")
    print(f"  地址: {OPENAI_BASE_URL}")
    print()

    # 4. 构建图
    print("[Graph] 构建六层架构 LangGraph...")
    graph = build_novel_graph(llm)
    print("  节点(9): input → planning → distribution → 4×Agents → replan → output")
    print("  条件: L3分发→Agent路由 / L5→循环or完成")
    print()

    # 5. 执行
    print("[执行] 开始流水线...")
    print("-" * 60)

    try:
        config = {"configurable": {"thread_id": "novel-gen-2"}, "recursion_limit": 200}
        final_state = graph.invoke({}, config)

        print("-" * 60)
        print("[完成] 流水线执行完毕!")
        print()

        # 6. 结果汇总
        print("=" * 60)
        print("  生成结果汇总")
        print("=" * 60)
        chapters = final_state.get("chapters", [])
        output_dir = final_state.get("output_dir", "")

        print(f"  世界观       : {len(final_state.get('world_setting', ''))} 字")
        print(f"  人物档案     : {len(final_state.get('character_profiles', ''))} 字")
        print(f"  大纲         : {len(final_state.get('outline', ''))} 字")
        print(f"  细纲         : {len(final_state.get('detailed_outline', ''))} 字")
        print(f"  章节数量     : {len(chapters)} 章")
        print(f"  小说总字数   : {len(final_state.get('complete_novel', ''))} 字")
        print(f"  Plan总数     : {len(final_state.get('plans', []))} 个")
        print()
        if output_dir:
            print(f"  [输出] {output_dir}")
            print(f"    ├── 00_执行日志.txt")
            print(f"    ├── 01_世界观设定.txt")
            print(f"    ├── 02_人物档案.txt")
            print(f"    ├── 03_大纲.txt")
            print(f"    ├── 04_细纲.txt")
            for i in range(len(chapters)):
                print(f"    ├── 05_第{i+1:02d}章_*.txt")
            print(f"    └── 06_完整小说.txt")
        print("=" * 60)

    except Exception as e:
        print(f"\n[异常] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
