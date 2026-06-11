"""
小说生成 Agent - 主入口

交互式菜单模式（默认）：
  python main.py

六层架构：
L1 输入层 → L2 规划层 → L3 分发层 → L4 Agents层 → L5 Replan层 → L6 输出层

Agent 列表：
  世界观Agent | 大纲Agent | 卷纲Agent | 细纲Agent | 章节Agent
  每个 Agent 拥有自己的专属工具

项目输出结构：
  projects/《小说名》/
    ├── 世界观.md
    ├── 大纲.md
    ├── 卷纲.md
    ├── 细纲.md
    └── 正文/
        ├── 第01章 标题.txt
        └── ...
"""

from menu import main_menu
from interrupt_handler import setup as setup_interrupt

if __name__ == "__main__":
    setup_interrupt()
    main_menu()
