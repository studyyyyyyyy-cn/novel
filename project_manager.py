"""
项目管理模块

项目目录结构:
projects/《小说名》/
├── project.json
├── 世界观.md
├── 大纲.md
├── 人物卡/
│   ├── 主角_萧逸.md
│   └── 女主_苏婉清.md
├── 卷纲.md
├── 细纲.md
└── 正文/
    ├── 卷一/
    │   ├── 第01章 标题.txt
    │   └── 第02章 标题.txt
    └── 卷二/
        ├── 第03章 标题.txt
        └── ...
"""

import os, json, re
from datetime import datetime

PROJECTS_ROOT = os.path.join(os.path.dirname(__file__), "projects")

COMPONENTS = {
    "world_setting": "世界观.md",
    "outline": "大纲.md",
    "volume_outline": "卷纲.md",
    "event_memory": "事件记忆.md",
}

DETAILED_OUTLINE_PATTERN = re.compile(r'第([一二三四五六七八九十\d]+)卷细纲\.md$')


def list_projects() -> list:
    if not os.path.exists(PROJECTS_ROOT):
        return []
    projects = []
    for name in os.listdir(PROJECTS_ROOT):
        path = os.path.join(PROJECTS_ROOT, name)
        if os.path.isdir(path):
            projects.append((name, path, os.path.getmtime(path)))
    projects.sort(key=lambda x: x[2], reverse=True)
    return projects


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '', name).strip()[:50] or "未命名"


def extract_novel_name(user_story: str) -> str:
    m = re.search(r'《(.+?)》', user_story)
    return _safe_name(m.group(1)) if m else _safe_name(user_story[:20])


def create_project(project_name: str, user_story: str = "") -> str:
    name = _safe_name(project_name)
    project_dir = os.path.join(PROJECTS_ROOT, name)
    os.makedirs(project_dir, exist_ok=True)
    os.makedirs(os.path.join(project_dir, "人物卡"), exist_ok=True)
    os.makedirs(os.path.join(project_dir, "正文"), exist_ok=True)

    meta = {
        "project_name": name, "user_story": user_story,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_word_count": 0,
    }
    with open(os.path.join(project_dir, "project.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    for filename in COMPONENTS.values():
        fp = os.path.join(project_dir, filename)
        if not os.path.exists(fp):
            with open(fp, "w", encoding="utf-8") as f:
                f.write("")

    # 不再预建单文件细纲.md，改为按卷生成 第X卷细纲.md

    return project_dir


def load_project(project_dir: str) -> dict:
    data = {}
    meta_path = os.path.join(project_dir, "project.json")
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
            data["project_name"] = meta.get("project_name", "")
            data["user_story"] = meta.get("user_story", "")
            data["target_word_count"] = meta.get("target_word_count", 10000)

    for key, filename in COMPONENTS.items():
        fp = os.path.join(project_dir, filename)
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                data[key] = f.read().strip()

    # 加载人物卡
    cards_dir = os.path.join(project_dir, "人物卡")
    cards = []
    if os.path.exists(cards_dir):
        for fname in sorted(os.listdir(cards_dir)):
            if fname.endswith(".md"):
                fp = os.path.join(cards_dir, fname)
                with open(fp, "r", encoding="utf-8") as f:
                    content = f.read()
                # 解析文件名: 身份_姓名.md
                stem = fname.replace(".md", "")
                parts = stem.split("_", 1)
                identity, name = (parts[0], parts[1]) if len(parts) == 2 else ("角色", stem)
                cards.append({"name": name, "identity": identity, "content": content})
    if cards:
        data["character_cards"] = cards

    # 加载按卷细纲 (第一卷细纲.md, 第二卷细纲.md, ...)
    _load_detailed_outlines(project_dir, data)

    # 加载章节(支持分卷文件夹)
    chapters = []
    body_dir = os.path.join(project_dir, "正文")
    if os.path.exists(body_dir):
        # 先检查是否有分卷子文件夹
        vol_dirs = []
        for item in sorted(os.listdir(body_dir)):
            item_path = os.path.join(body_dir, item)
            if os.path.isdir(item_path):
                vol_dirs.append(item_path)
        if not vol_dirs:
            vol_dirs = [body_dir]  # 无分卷，直接用正文目录

        for vol_dir in sorted(vol_dirs):
            for fname in sorted(os.listdir(vol_dir)):
                if fname.endswith(".txt"):
                    fp = os.path.join(vol_dir, fname)
                    with open(fp, "r", encoding="utf-8") as f:
                        content = f.read()
                    m = re.match(r'第(\d+)章\s+(.+)\.txt$', fname)
                    if m:
                        idx = int(m.group(1)) - 1
                        title = m.group(2)
                    else:
                        idx = len(chapters)
                        title = fname.replace(".txt", "")
                    chapters.append({"index": idx, "volume": 1, "title": title, "content": content})

    if chapters:
        data["chapters"] = chapters

    data["project_dir"] = project_dir
    return data


# ── 按卷细纲读写 ──

_CN_NUM = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
           '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}


def _parse_vol_num_from_filename(fname: str) -> int:
    """从 '第一卷细纲.md' 提取 1"""
    m = DETAILED_OUTLINE_PATTERN.match(fname)
    if not m:
        return 0
    s = m.group(1)
    if s.isdigit():
        return int(s)
    return _CN_NUM.get(s, 0)


def _detailed_outline_filename(vol: int) -> str:
    """第X卷细纲.md"""
    cn = ['零', '一', '二', '三', '四', '五', '六', '七', '八', '九', '十']
    label = cn[vol] if 1 <= vol <= 10 else str(vol)
    return f"第{label}卷细纲.md"


def _load_detailed_outlines(project_dir: str, data: dict):
    """加载所有 第X卷细纲.md → data['detailed_outlines'] + data['detailed_outline']"""
    outlines = {}
    for fname in sorted(os.listdir(project_dir)):
        if fname.endswith(".md"):
            vol = _parse_vol_num_from_filename(fname)
            if vol > 0:
                fp = os.path.join(project_dir, fname)
                with open(fp, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    outlines[vol] = content
    if outlines:
        data["detailed_outlines"] = outlines
        # 拼接为完整细纲（向后兼容）
        parts = []
        for v in sorted(outlines.keys()):
            parts.append(f"## 第{v}卷细纲\n\n{outlines[v]}")
        data["detailed_outline"] = "\n\n".join(parts)


def save_detailed_outline(project_dir: str, vol: int, content: str):
    """保存单卷细纲"""
    fp = os.path.join(project_dir, _detailed_outline_filename(vol))
    with open(fp, "w", encoding="utf-8") as f:
        f.write(content)


def save_detailed_outlines(project_dir: str, outlines: dict):
    """保存所有卷细纲"""
    for vol, content in outlines.items():
        if content.strip():
            save_detailed_outline(project_dir, vol, content)


def save_component(project_dir: str, key: str, content: str):
    """保存单文件组件。detailed_outline 请用 save_detailed_outlines 代替。"""
    if key == "detailed_outline":
        # 单文件细纲已弃用 — 但为兼容仍保存
        fp = os.path.join(project_dir, "细纲.md")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(content)
        return
    if key in COMPONENTS:
        fp = os.path.join(project_dir, COMPONENTS[key])
        with open(fp, "w", encoding="utf-8") as f:
            f.write(content)


def save_character_cards(project_dir: str, cards: list):
    """保存人物卡片到 人物卡/ 文件夹"""
    cards_dir = os.path.join(project_dir, "人物卡")
    os.makedirs(cards_dir, exist_ok=True)
    # 清空旧卡片
    for old in os.listdir(cards_dir):
        if old.endswith(".md"):
            os.remove(os.path.join(cards_dir, old))
    for c in cards:
        name = c.get("name", "unknown")
        identity = c.get("identity", "角色")
        content = c.get("content", "")
        safe = f"{identity}_{name}".replace("/", "-").replace("\\", "-")[:60]
        fp = os.path.join(cards_dir, f"{safe}.md")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(content)


def save_chapter(project_dir: str, index: int, title: str, content: str, volume: int = 1):
    """保存章节到 正文/卷X/ 文件夹"""
    vol_dir = os.path.join(project_dir, "正文", f"卷{volume}")
    os.makedirs(vol_dir, exist_ok=True)
    safe_title = title.replace("/", "-").replace("\\", "-").replace(":", "-")[:30]
    fname = f"第{index+1:02d}章 {safe_title}.txt"
    with open(os.path.join(vol_dir, fname), "w", encoding="utf-8") as f:
        f.write(content)


def save_all(state: dict):
    """保存所有内容"""
    project_dir = state.get("project_dir", "")
    if not project_dir:
        return

    for key in COMPONENTS:
        content = state.get(key, "")
        if content:
            save_component(project_dir, key, content)

    # 按卷保存细纲
    outlines = state.get("detailed_outlines", {})
    if outlines:
        save_detailed_outlines(project_dir, outlines)
    elif state.get("detailed_outline"):
        # 兼容：只有拼接版无分卷版时也保存一份
        save_component(project_dir, "detailed_outline", state["detailed_outline"])

    cards = state.get("character_cards", [])
    if cards:
        save_character_cards(project_dir, cards)

    for ch in state.get("chapters", []):
        save_chapter(project_dir, ch["index"], ch.get("title", ""),
                     ch.get("content", ""), ch.get("volume", 1))

    # 更新元数据
    meta_path = os.path.join(project_dir, "project.json")
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    meta["user_story"] = state.get("user_story", meta.get("user_story", ""))
    meta["target_word_count"] = state.get("target_word_count", meta.get("target_word_count", 0))
    meta["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
