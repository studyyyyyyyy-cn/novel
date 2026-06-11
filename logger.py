"""
简易执行日志模块

为小说生成 Agent 的每一步记录简要日志，
生成结束后写入文件。
（已简化：精简参数和输出格式）
"""

from datetime import datetime
from typing import Any, Dict, List, Optional


class AgentLogger:
    """小说生成 Agent 的简易日志记录器"""

    def __init__(self, user_story: str):
        self.user_story = user_story
        self.entries: List[Dict[str, Any]] = []
        self.start_time = datetime.now()

    def log(self, step_name: str, result: str = ""):
        """记录一步操作

        Args:
            step_name: 步骤名称
            result: 结果简述（可选）
        """
        self.entries.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "step": step_name,
            "result": result,
        })

    def build_text(self) -> str:
        """构建日志文本"""
        elapsed = (datetime.now() - self.start_time).total_seconds()
        lines = []
        lines.append(f"执行日志")
        lines.append(f"时间: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"需求: {self.user_story}")
        lines.append(f"耗时: {elapsed:.1f}s")
        lines.append("─" * 40)
        for e in self.entries:
            lines.append(f"[{e['time']}] {e['step']}")
            if e["result"]:
                lines.append(f"  → {e['result']}")
        lines.append("─" * 40)
        return "\n".join(lines)

    def write_to_file(self, filepath: str):
        """将日志写入文件"""
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(self.build_text())


# 全局 Logger 实例
_global_logger: Optional[AgentLogger] = None


def get_logger() -> AgentLogger:
    global _global_logger
    if _global_logger is None:
        raise RuntimeError("Logger 尚未初始化，请先调用 init_logger()")
    return _global_logger


def init_logger(user_story: str) -> AgentLogger:
    global _global_logger
    _global_logger = AgentLogger(user_story)
    return _global_logger
