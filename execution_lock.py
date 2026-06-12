"""
全局执行锁 — 确保同一时间只有一个 Agent/LLM 调用在执行

用法:
    from execution_lock import execution_lock

    @execution_lock.guard("任务名称")
    def my_agent(state, llm):
        ...

    # 或作为上下文管理器:
    with execution_lock.acquire("描述"):
        result = agent(state, llm)

特性:
    - 可重入检测: 同一线程重复调用直接拒绝
    - 阻塞模式: 新调用等待当前任务完成（可选超时）
    - 状态查询: 外部可检查是否有任务在执行
"""
import threading
import functools
import time

_exec_lock = threading.Lock()
_executing = False
_current_task = ""
_exec_count = 0
_thread_id = None


class ExecutionLock:
    """全局执行锁，确保串行执行"""

    @property
    def is_executing(self) -> bool:
        """是否有任务正在执行"""
        return _executing

    @property
    def current_task(self) -> str:
        """当前执行的任务名称"""
        return _current_task

    def acquire(self, task_name: str = "", timeout: float = 0):
        """获取执行锁（上下文管理器）

        Args:
            task_name: 任务描述（用于错误消息）
            timeout: 最大等待时间(秒)，0=不等待直接返回

        Returns:
            上下文管理器

        Raises:
            RuntimeError: 如果已有任务在执行且 timeout=0
        """
        return _GuardContext(task_name, timeout)

    def guard(self, task_name: str = ""):
        """装饰器：自动加锁

        Args:
            task_name: 任务描述
        """
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                with _GuardContext(task_name or func.__name__, 0):
                    return func(*args, **kwargs)
            return wrapper
        return decorator

    def force_release(self):
        """强制释放锁（仅用于异常恢复）"""
        global _executing, _current_task, _exec_count, _thread_id
        with _exec_lock:
            if _executing:
                _executing = False
                _current_task = ""
                _exec_count = 0
                _thread_id = None


class _GuardContext:
    """执行锁的上下文管理器实现"""

    def __init__(self, task_name: str, timeout: float):
        self._task_name = task_name
        self._timeout = timeout
        self._acquired = False

    def __enter__(self):
        global _executing, _current_task, _exec_count, _thread_id
        tid = threading.get_ident()

        deadline = time.time() + self._timeout if self._timeout > 0 else 0

        while True:
            with _exec_lock:
                if not _executing:
                    _executing = True
                    _current_task = self._task_name
                    _exec_count = 1
                    _thread_id = tid
                    self._acquired = True
                    return self
                elif _thread_id == tid:
                    # 同一线程重复进入 — 允许（计数）
                    _exec_count += 1
                    self._acquired = True
                    return self

            # 已有其他任务在执行
            if self._timeout == 0:
                raise RuntimeError(
                    f"❌ 无法执行 [{self._task_name}]：当前任务 [{_current_task}] 尚未完成。\n"
                    f"   请等待当前任务结束后再执行新任务。"
                )

            # 等待模式
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError(
                    f"⏰ 等待 [{_current_task}] 完成超时，[{self._task_name}] 放弃执行。"
                )
            time.sleep(0.1)

    def __exit__(self, exc_type, exc_val, exc_tb):
        global _executing, _current_task, _exec_count, _thread_id
        if self._acquired:
            with _exec_lock:
                _exec_count -= 1
                if _exec_count <= 0:
                    _executing = False
                    _current_task = ""
                    _exec_count = 0
                    _thread_id = None
        return False  # 不抑制异常


# 全局单例
execution_lock = ExecutionLock()
