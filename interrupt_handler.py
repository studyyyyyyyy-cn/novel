"""
全局中断处理模块

支持：
- Ctrl+C 优雅中断
- 全局中断标志检查
- 支持嵌套的中断区域（with InterruptScope）
"""

import signal
import sys
from contextlib import contextmanager

_interrupted = False
_original_handler = None


def is_interrupted() -> bool:
    """检查是否已被中断"""
    return _interrupted


def set_interrupted():
    """设置中断标志"""
    global _interrupted
    _interrupted = True


def reset_interrupted():
    """重置中断标志"""
    global _interrupted
    _interrupted = False


def _signal_handler(sig, frame):
    """SIGINT (Ctrl+C) 处理"""
    global _interrupted
    if _interrupted:
        # 第二次 Ctrl+C 强制退出
        print("\n\n[强制退出] 再次收到中断信号，立即退出...")
        sys.exit(1)
    _interrupted = True
    print("\n\n⚠ [中断] 收到 Ctrl+C，正在优雅停止...")
    print("  (再次按 Ctrl+C 强制退出)\n")


def setup():
    """安装全局信号处理器（main.py 启动时调用一次）"""
    global _original_handler
    try:
        if threading.current_thread() is threading.main_thread():
            _original_handler = signal.signal(signal.SIGINT, _signal_handler)
    except Exception:
        pass  # 非主线程忽略


@contextmanager
def InterruptScope(description: str = ""):
    """中断作用域：进入时重置，退出时检查中断

    用法:
        with InterruptScope("生成大纲"):
            result = agent(state, llm)
        # 退出作用域时自动检查中断状态
    """
    reset_interrupted()
    try:
        yield
    except KeyboardInterrupt:
        set_interrupted()
    finally:
        if is_interrupted() and description:
            print(f"  ⏸ 已中断: {description}")


def check_interrupt(label: str = "") -> bool:
    """检查中断标志，如果被中断返回 True 并打印消息

    用法:
        if check_interrupt("大纲生成"):
            return  # 跳过后续步骤
    """
    if _interrupted:
        if label:
            print(f"  ⏸ 跳过: {label} (已被中断)")
        return True
    return False


import threading
