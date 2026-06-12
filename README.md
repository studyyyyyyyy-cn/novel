# 小说生成 Agent v1.1

基于 LangGraph 的多智能体小说生成系统。用户输入故事描述，系统通过 6 层架构、7 个专用智能体协作生成完整小说，支持交互式编辑、流式输出、多组件审查。

## 快速开始

```bash
pip install -r requirements.txt
python main.py
```

## 核心功能

- **7 个专用智能体**：世界观、大纲、人物、卷纲、细纲、章节、审查
- **6 层架构**：输入层→规划层→分发层→智能体层→重规划层→输出层
- **流式输出**：所有 LLM 调用实时逐字打印
- **多组件审查**：4 种独立评判标准，动态加载，编号建议 + 用户勾选
- **章节管理**：按卷生成、单章重写、新旧对比、Ctrl+C 中断
- **事件记忆**：自动生成全卷事件时序，确保章节连贯

## 智能体依赖链

```
user_story
  ├──→ 世界观Agent ──→ world_setting
  ├──→ 大纲Agent ──→ outline (依赖世界观)
  ├──→ 人物Agent ──→ character_cards (依赖世界观+大纲)
  ├──→ 卷纲Agent ──→ volume_outline (依赖世界观+大纲+人物)
  ├──→ 细纲Agent ──→ detailed_outline + chapter_count
  ├──→ 事件记忆 ──→ event_memory
  └──→ 章节Agent ──→ chapters (依赖以上所有)
            └──→ 审查Agent (任意组件，动态标准)
```

## 项目目录

```
NovelGenerationAgent/
├── main.py                # 主入口
├── config.py              # API 配置 (DeepSeek)
├── state.py               # 状态定义
├── graph.py               # LangGraph 流程图
├── menu.py                # CLI 交互菜单
├── logger.py              # 日志系统
├── project_manager.py     # 项目 CRUD
├── outline_parser.py      # 章纲解析器
├── stream_utils.py        # 流式输出工具
├── agents/                # 7 个智能体
├── layers/                # 6 层架构
├── tools/schemas.py       # Pydantic Schema
├── review_criteria/       # 审查标准 (动态加载)
└── requirements.txt
```

## 输出结构

```
projects/《小说名》/
├── 世界观.md
├── 大纲.md
├── 人物卡/
│   ├── 主角_姓名.md
│   └── 女主_姓名.md
├── 卷纲.md
├── 细纲.md
├── 事件记忆.md
├── 完整小说.txt
└── 正文/
    ├── 卷一/
    │   ├── 第01章 标题.txt
    │   └── 第02章 标题.txt
    └── 卷二/
        └── ...
```

## 环境变量 (`.env`)

```env
OPENAI_API_KEY=your-key
OPENAI_MODEL=deepseek-v4-flash
OPENAI_BASE_URL=https://api.deepseek.com
```

## License

MIT
