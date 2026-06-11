"""
项目管理模块

支持：
- 列出已有项目
- 创建新项目（以小说名命名的文件夹）
- 加载项目（自动读取已有内容）
- 保存各个组件

项目目录结构：
projects/
  《小说名》/
    project.json            # 元数据
    world_setting.md        # 世界观
    character_profiles.md   # 人物档案
    outline.md              # 大纲
    volume_outline.md       # 卷纲
    detailed_outline.md     # 细纲
    正文/                    # 章节
      第01章 标题.txt
      ...
"""

import os
import json
import re
from datetime import datetime
from pathlib import Path


PROJECTS_ROOT = os.path.join(os.path.dirname(__file__), "projects")

COMPONENTS = {
    "world_setting": "world_setting.md",
    "character_profiles": "character_profiles.md",
    "outline": "outline.md",
    "volume_outline": "volume_outline.md",
    "detailed_outline": "detailed_outline.md",
}


def list_projects() -> list:
    """列出所有已有项目，返回 [(项目名, 路径, 最后修改时间), ...]"""
    if not os.path.exists(PROJECTS_ROOT):
        return []
    projects = []
    for name in os.listdir(PROJECTS_ROOT):
        path = os.path.join(PROJECTS_ROOT, name)
        if os.path.isdir(path):
            mtime = os.path.getmtime(path)
            projects.append((name, path, mtime))
    projects.sort(key=lambda x: x[2], reverse=True)
    return projects


def _safe_name(name: str) -> str:
    """清理项目名，移除非法字符"""
    name = re.sub(r'[\\/:*?"<>|]', '', name)
    return name.strip()[:50] or "未命名项目"


def extract_novel_name(user_story: str) -> str:
    """从用户需求中提取小说名（简单启发式）"""
    # 尝试匹配《》中的内容
    m = re.search(r'《(.+?)》', user_story)
    if m:
        return _safe_name(m.group(1))
    # 取前20字做项目名
    return _safe_name(user_story[:20])


def create_project(project_name: str, user_story: str = "") -> str:
    """创建新项目，返回项目目录路径"""
    name = _safe_name(project_name)
    project_dir = os.path.join(PROJECTS_ROOT, name)
    os.makedirs(project_dir, exist_ok=True)
    os.makedirs(os.path.join(project_dir, "正文"), exist_ok=True)

    # 写元数据
    meta = {
        "project_name": name,
        "user_story": user_story,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_word_count": 5000,
    }
    with open(os.path.join(project_dir, "project.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    # 创建空组件文件
    for filename in COMPONENTS.values():
        filepath = os.path.join(project_dir, filename)
        if not os.path.exists(filepath):
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("")

    return project_dir


def load_project(project_dir: str) -> dict:
    """加载项目所有内容到 dict"""
    data = {}

    # 加载元数据
    meta_path = os.path.join(project_dir, "project.json")
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
            data["project_name"] = meta.get("project_name", "")
            data["user_story"] = meta.get("user_story", "")
            data["target_word_count"] = meta.get("target_word_count", 5000)

    # 加载组件
    for key, filename in COMPONENTS.items():
        filepath = os.path.join(project_dir, filename)
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data[key] = content

    # 加载章节
    chapters_dir = os.path.join(project_dir, "正文")
    chapters = []
    if os.path.exists(chapters_dir):
        for fname in sorted(os.listdir(chapters_dir)):
            if fname.endswith(".txt"):
                fpath = os.path.join(chapters_dir, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    content = f.read()
                # 解析章节号和标题
                m = re.match(r'第(\d+)章\s+(.+)\.txt$', fname)
                if m:
                    idx = int(m.group(1)) - 1
                    title = m.group(2)
                else:
                    idx = len(chapters)
                    title = fname.replace(".txt", "")
                chapters.append({"index": idx, "title": title, "content": content})

    if chapters:
        data["chapters"] = chapters

    data["project_dir"] = project_dir
    return data


def save_component(project_dir: str, key: str, content: str):
    """保存单个组件到文件"""
    if key == "chapters":
        return  # 章节单独处理
    if key in COMPONENTS:
        filepath = os.path.join(project_dir, COMPONENTS[key])
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)


def save_chapter(project_dir: str, index: int, title: str, content: str):
    """保存单个章节"""
    chapters_dir = os.path.join(project_dir, "正文")
    os.makedirs(chapters_dir, exist_ok=True)
    safe_title = title.replace("/", "-").replace("\\", "-").replace(":", "-")[:30]
    fname = f"第{index+1:02d}章 {safe_title}.txt"
    filepath = os.path.join(chapters_dir, fname)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)


def save_all(state: dict):
    """根据 state 保存所有内容到项目目录"""
    project_dir = state.get("project_dir", "")
    if not project_dir:
        return

    for key in COMPONENTS:
        content = state.get(key, "")
        if content:
            save_component(project_dir, key, content)

    # 保存章节
    for ch in state.get("chapters", []):
        save_chapter(project_dir, ch["index"], ch.get("title", ""), ch.get("content", ""))

    # 更新元数据
    meta_path = os.path.join(project_dir, "project.json")
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    meta["user_story"] = state.get("user_story", meta.get("user_story", ""))
    meta["target_word_count"] = state.get("target_word_count", meta.get("target_word_count", 5000))
    meta["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
