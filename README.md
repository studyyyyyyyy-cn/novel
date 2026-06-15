# NovelGenerationAgent v2.1

基于 LangChain + LangGraph 的长篇网文智能生成系统。支持交互式逐组件编辑审查和批处理全流程自动生成。

## 核心特性

| 特性 | 说明 |
|------|------|
| **7 Agent 生成管线** | 世界观 → 大纲 → 人物 → 卷纲 → 细纲（按卷） → 事件记忆 → 正文（逐章） |
| **交互式 CLI 菜单** | 每个组件可独立生成、编辑、查看、新旧对比 |
| **结构化审查系统** | 5 类审查标准（4-6 维度评分），建议多选 + 修改后重新审查 |
| **按卷细纲架构** *(v2.1)* | 细纲分卷存储为 `第X卷细纲.md`，按卷生成/编辑/审查 |
| **前卷上下文注入** *(v2.1)* | 非首卷自动注入前卷细纲作为参考，确保剧情连续性 |
| **章节级迭代** | 逐章 保存/审查/反馈重写/撤销，单章最多 10 轮修改 |
| **批处理模式** | LangGraph 状态图一键全流程，自动处理依赖顺序 |
| **执行锁 + 中断保护** | 全局线程锁防并发，Ctrl+C 优雅中断，已完成部分自动保存 |

## 快速开始

```bash
pip install -r requirements.txt
python main.py
```

进入主菜单后：
- **N** 新建项目 → 输入故事描述
- **1-9** 打开已有项目
- **B** 批处理（读取 `input.txt` 全自动生成）

## 项目结构

```
NovelGenerationAgent/
├── main.py                    # 入口
├── config.py                  # LLM 配置（标准 / 章节专用）
├── state.py                   # NovelState 全局状态定义
├── graph.py                   # LangGraph 批处理状态图
├── menu.py                    # 交互式 CLI 菜单（~1600行）
├── stream_utils.py            # 统一流式 LLM 调用封装
├── execution_lock.py          # 全局线程执行锁
├── interrupt_handler.py       # Ctrl+C 中断处理
├── outline_parser.py          # 卷纲/细纲解析器 → 结构化章节计划
├── project_manager.py         # 项目 CRUD + 按卷细纲读写
├── logger.py                  # 步骤日志
│
├── agents/                    # 生成 Agent + 审查 Agent
│   ├── worldbuilding_agent.py   # 世界观
│   ├── outline_agent.py         # 大纲
│   ├── character_agent.py       # 人物卡 + 单角色添加
│   ├── volume_outline_agent.py  # 卷纲（分卷计划）
│   ├── detailed_outline_agent.py# 细纲（按卷生成，前卷参考）
│   ├── chapter_agent.py         # 正文（~3000字/章，3次重试）
│   └── review_agent.py          # 审查（动态评分维度 + 5策略回退）
│
├── layers/                    # LangGraph 管线层
│   ├── input_layer.py           # L1: 读取 input.txt
│   ├── planning_layer.py        # L2: LLM 任务分解
│   ├── distribution_layer.py    # L3: 找待执行任务
│   ├── replan_layer.py          # L5: 标记任务完成
│   └── output_layer.py          # L6: 全部保存输出
│
├── review_criteria/           # 审查标准（Markdown，动态加载）
│   ├── worldbuilding_review.md
│   ├── outline_review.md
│   ├── volume_outline_review.md
│   ├── detailed_outline_review.md
│   └── chapter_review.md
│
├── tools/
│   └── schemas.py             # Pydantic 工具 Schema 定义
│
└── projects/                  # 项目输出
    └── 《小说名》/
        ├── project.json
        ├── 世界观.md
        ├── 大纲.md
        ├── 卷纲.md
        ├── 第一卷细纲.md        # v2.1 按卷细纲
        ├── 第二卷细纲.md
        ├── 事件记忆.md
        ├── 人物卡/
        │   ├── 主角_沈尘.md
        │   └── 女主_清玄.md
        └── 正文/
            ├── 卷1/
            │   ├── 第01章 小镇少年.txt
            │   └── ...
            └── 卷2/
                └── ...
```

## Agent 依赖链

```
user_story                                     # 用户故事描述
  │
  ├─→ 世界观 Agent ─────────── world_setting   # 仅依赖 user_story
  │
  ├─→ 大纲 Agent ───────────── outline         # 依赖 user_story + 世界观
  │
  ├─→ 人物 Agent ───────────── character_cards # 依赖 世界观 + 大纲
  │
  ├─→ 卷纲 Agent ───────────── volume_outline  # 依赖 世界观 + 大纲 + 人物
  │
  ├─→ 细纲 Agent (按卷) ───── detailed_outlines# 依赖 世界观 + 人物 + 卷纲
  │     ├─ 第1卷：独立生成
  │     └─ 第N卷：注入前 N-1 卷细纲作为参考
  │
  ├─→ 事件记忆 ─────────────── event_memory    # 依赖 世界观 + 大纲 + 细纲
  │
  └─→ 章节 Agent (逐章) ──── chapters          # 依赖以上全部 + 前章结尾
        ├─ 第1卷章节：使用第1卷细纲
        └─ 第N卷章节：注入前 N-1 卷细纲作上下文
```

## 交互式菜单

```
主菜单
├── N 新建     B 批处理     Q 退出
└── 1-9 打开项目
    └── 项目菜单
        ├── 1 世界观      2 大纲      3 人物      A 新增人物
        ├── 4 卷纲        5 细纲(按卷) 6 章节生成
        ├── 7 一键全流程  8 查看正文   9 审查章节
        ├── R 审查组件    E 事件记忆   S 全部保存
        └── 0 返回

审查流程: 选组件 → 评分展示 → [1]...[N] 多选建议 → 修改 → Y重新审查(最多10轮)

章节生成: 解析章纲 → 选模式(全部/缺失/按卷/指定) → 逐章菜单:
          [1保存] [2审查] [3反馈重写] [4撤销] [0跳过]
```

## 审查系统

每个组件有独立评判标准（`review_criteria/*.md`），运行时动态构建评分 Schema：

| 审查类型 | 维度 | 及格线 | 关注点 |
|----------|------|--------|--------|
| 世界观 | 4 | 8.0 | 谜题深度、玩法多样性、势力生态、经济体系 |
| 大纲 | 4 | 8.0 | 阶段递进、天花板设计、支线储备、防崩检查点 |
| 卷纲 | 4 | 8.0 | 节奏密度、断章钩子、情绪成长、冗余检测 |
| 细纲 | 4 | 8.0 | 颗粒度、状态连续性、弹性区间、多线切换 |
| 正文 | 6 | 8.0 | 钩子闭环、信息效率、情绪曲线、微戏剧、文笔、AI痕迹 |

审查流程：`load_criteria() → Pydantic create_model() 动态建 Schema → safe_stream_invoke() → 评分+建议 → 格式化展示`

## 配置

```env
# .env 或环境变量
OPENAI_API_KEY=sk-your-key
OPENAI_MODEL=deepseek-v4-flash
OPENAI_BASE_URL=https://api.deepseek.com
```

LLM 实例：
- **标准**: temperature=0.8, max_tokens=4096, timeout=120s
- **章节专用**: max_tokens=16384, timeout=300s, retries=3

## 更新日志

### v2.1
- **细纲按卷分文档**: `第X卷细纲.md` 替代单文件 `细纲.md`
- **按卷生成/编辑/审查细纲**: 菜单5细纲编辑、审查组件3均支持选择卷号
- **前卷上下文注入**: 第N卷细纲/章节生成时自动注入前N-1卷作为参考
- **审查改进**: 审查后支持重新审查（最多10轮）、建议编号统一 `[i]` 格式、去除LLM自带的编号前缀
- **解析器增强**: 支持三种章节区间格式（`第1-5章`/`（1-20章）`/`1-5章：`）、卷号去重、章节区间平移修正
- **细纲 Agent 精确指令**: 注入解析后的章节数量和起止编号

### v2.0
- 重写菜单逻辑 + 审查系统重构

### v1.1
- 初版发布

## License

MIT
