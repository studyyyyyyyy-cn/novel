"""
API 配置文件

使用 DeepSeek API（OpenAI 兼容格式）
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# 自动加载项目根目录的 .env 文件
load_dotenv(Path(__file__).parent / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")


def create_llm() -> ChatOpenAI:
    """创建标准 LLM 实例（大纲/世界观等轻量任务）"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("请设置环境变量 OPENAI_API_KEY")
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=api_key,
        base_url=OPENAI_BASE_URL,
        temperature=0.8,
        max_tokens=4096,
        timeout=120,
        max_retries=2,
    )


def create_chapter_llm() -> ChatOpenAI:
    """创建章节专用 LLM 实例（大输出：每章3-4千字需16K tokens）"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("请设置环境变量 OPENAI_API_KEY")
    return ChatOpenAI(
        model=OPENAI_MODEL,
        api_key=api_key,
        base_url=OPENAI_BASE_URL,
        temperature=0.8,
        max_tokens=16384,
        timeout=300,
        max_retries=3,
    )
