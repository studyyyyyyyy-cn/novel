"""
中文执行日志模块

为小说生成 Agent 的每一次循环记录详细的中文日志，
包括时间、步骤、状态参数、思考过程、工具调用、反思结果等，
方便学习 Agent 的内部运行机制。
"""

from datetime import datetime
from typing import Any, Dict, List, Optional


class AgentLogger:
    """小说生成 Agent 的中文日志记录器

    记录每次 Agent 循环的完整状态和参数变化，
    在生成结束后将完整日志写入文件。
    """

    def __init__(self, user_story: str, target_word_count: int):
        self.user_story = user_story
        self.target_word_count = target_word_count
        self.entries: List[Dict[str, Any]] = []
        self.start_time = datetime.now()

    def log_step(
        self,
        step_name: str,
        action: str = "开始",
        iteration: int = 0,
        thinking: str = "",
        tool_name: str = "",
        tool_params: Optional[Dict] = None,
        result_summary: str = "",
        reflection_verdict: str = "",
        reflection_issues: str = "",
        reflection_suggestions: str = "",
        state_snapshot: Optional[Dict] = None,
        llm_params: Optional[Dict] = None,
    ):
        """记录一次 Agent 循环步骤

        Args:
            step_name: 步骤名称（如 generate_outline, reflect_outline）
            action: 动作（开始/完成/重试）
            iteration: 当前迭代次数
            thinking: LLM 的思考过程
            tool_name: 调用的工具名称
            tool_params: 工具调用参数
            result_summary: 生成结果的摘要（截取前200字）
            reflection_verdict: 反思判定（通过/不通过）
            reflection_issues: 反思发现的问题
            reflection_suggestions: 反思给出的改进建议
            state_snapshot: 当前状态的快照
            llm_params: LLM 调用参数（temperature, max_tokens等）
        """
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "step_name": step_name,
            "action": action,
            "iteration": iteration,
            "thinking": thinking,
            "tool_name": tool_name,
            "tool_params": tool_params or {},
            "result_summary": result_summary,
            "reflection_verdict": reflection_verdict,
            "reflection_issues": reflection_issues,
            "reflection_suggestions": reflection_suggestions,
            "state_snapshot": state_snapshot or {},
            "llm_params": llm_params or {},
        }
        self.entries.append(entry)

    def build_log_text(self) -> str:
        """将日志构建为格式化文本"""
        elapsed = datetime.now() - self.start_time
        lines = []

        lines.append("=" * 70)
        lines.append("        小说生成智能体 - 完整执行日志")
        lines.append("=" * 70)
        lines.append(f"生成开始时间 : {self.start_time.strftime('%Y年%m月%d日 %H:%M:%S')}")
        lines.append(f"总耗时       : {elapsed.total_seconds():.1f} 秒")
        lines.append(f"用户需求     : {self.user_story}")
        lines.append(f"目标字数     : {self.target_word_count} 字")
        lines.append(f"LLM 模型     : deepseek-v4-flash")
        lines.append(f"API 地址     : https://api.deepseek.com")
        lines.append("=" * 70)
        lines.append("")

        for i, entry in enumerate(self.entries, 1):
            lines.append(f"{'─' * 60}")
            lines.append(f"【循环 #{i}】 {entry['timestamp']}")
            lines.append(f"  步骤名称 : {entry['step_name']}")
            lines.append(f"  动作     : {entry['action']}")
            lines.append(f"  迭代次数 : 第 {entry['iteration']} 次")

            if entry["thinking"]:
                lines.append(f"  ┌─ 思考过程 ─────────────────────────────")
                for t_line in entry["thinking"].split("\n"):
                    lines.append(f"  │ {t_line}")
                lines.append(f"  └──────────────────────────────────────────")

            if entry["tool_name"]:
                lines.append(f"  调用工具 : {entry['tool_name']}")
                if entry["tool_params"]:
                    lines.append(f"  工具参数 :")
                    for k, v in entry["tool_params"].items():
                        v_str = str(v)
                        if len(v_str) > 200:
                            v_str = v_str[:200] + "...[截断]"
                        lines.append(f"      {k} = {v_str}")

            if entry["llm_params"]:
                lines.append(f"  LLM参数  : {entry['llm_params']}")

            if entry["result_summary"]:
                lines.append(f"  生成摘要 : {entry['result_summary'][:300]}")

            if entry["reflection_verdict"]:
                lines.append(f"  反思判定 : {entry['reflection_verdict']}")
            if entry["reflection_issues"]:
                lines.append(f"  发现问题 : {entry['reflection_issues'][:300]}")
            if entry["reflection_suggestions"]:
                lines.append(f"  改进建议 : {entry['reflection_suggestions'][:300]}")

            # 关键状态快照
            if entry["state_snapshot"]:
                snap = entry["state_snapshot"]
                lines.append(f"  状态快照 :")
                for k, v in snap.items():
                    v_str = str(v)
                    if len(v_str) > 150:
                        v_str = v_str[:150] + "..."
                    lines.append(f"      [{k}] = {v_str}")

            lines.append("")

        lines.append("=" * 70)
        lines.append("        日志记录完毕")
        lines.append("=" * 70)

        return "\n".join(lines)

    def write_to_file(self, filepath: str):
        """将日志写入文件"""
        log_text = self.build_log_text()
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(log_text)

    def make_snapshot(self, state: dict, fields: List[str]) -> dict:
        """提取指定字段的状态快照"""
        snapshot = {}
        for f in fields:
            if f in state:
                val = state[f]
                if isinstance(val, str) and len(val) > 200:
                    val = val[:200] + "..."
                elif isinstance(val, list) and len(val) > 3:
                    val = f"[列表: {len(val)} 项] {str(val[:3])}..."
                snapshot[f] = val
        return snapshot


# 全局 Logger 实例（在 main.py 中初始化）
_global_logger: Optional[AgentLogger] = None


def get_logger() -> AgentLogger:
    """获取全局日志实例"""
    global _global_logger
    if _global_logger is None:
        raise RuntimeError("Logger 尚未初始化，请先调用 init_logger()")
    return _global_logger


def init_logger(user_story: str, target_word_count: int) -> AgentLogger:
    """初始化全局日志实例"""
    global _global_logger
    _global_logger = AgentLogger(user_story, target_word_count)
    return _global_logger
