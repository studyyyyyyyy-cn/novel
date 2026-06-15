"""
大纲/细纲/卷纲解析器

从卷纲和细纲中提取结构化的章节计划，
确保生成的章节数、卷数与大纲严格一致。
"""

import re


def parse_chapter_plan(volume_outline: str, detailed_outline, fallback_count: int = 5) -> list:
    """解析卷纲+细纲，返回结构化章节计划。

    detailed_outline 可以是 str（完整/向后兼容）或 dict（{1: "第一卷...", 2: ...}）。

    返回: [
        {"index": 0, "title_hint": "初入江湖", "volume": 1,
         "volume_name": "卷一：潜龙在渊", "plan_text": "核心事件：...人物发展：..."},
        ...
    ]
    """
    # 统一为字符串（向后兼容）
    if isinstance(detailed_outline, dict):
        parts = []
        for v in sorted(detailed_outline.keys()):
            parts.append(detailed_outline[v])
        do_text = "\n\n".join(parts)
    else:
        do_text = detailed_outline or ""

    # 1. 解析卷纲 → 卷边界
    volumes = _parse_volumes(volume_outline)

    # 2. 解析细纲 → 各章信息
    chapters = _parse_chapters(do_text, volumes)

    # 3. 如果解析失败，用 fallback_count 创建默认计划
    if not chapters:
        chapters = _default_plan(fallback_count, volumes)

    return chapters


def get_volume_detailed_outline(detailed_outlines: dict, vol: int) -> str:
    """从分卷细纲字典中取指定卷的细纲"""
    if not detailed_outlines:
        return ""
    return detailed_outlines.get(vol, "")


def get_previous_volumes_outlines(detailed_outlines: dict, current_vol: int) -> str:
    """拼接当前卷之前的所有卷的细纲作为参考上下文。第1卷返回空字符串。"""
    if not detailed_outlines or current_vol <= 1:
        return ""
    parts = []
    for v in sorted(detailed_outlines.keys()):
        if v < current_vol:
            parts.append(
                f"══════════════════════════════════════\n"
                f"【第{v}卷细纲 — 已完成，仅供参考】\n"
                f"{detailed_outlines[v]}\n"
                f"══════════════════════════════════════"
            )
    return "\n\n".join(parts)


def parse_volume_count(volume_outline: str) -> int:
    """从卷纲中解析卷数"""
    if not volume_outline:
        return 1
    volumes = _parse_volumes(volume_outline)
    return max(1, len(volumes))


def _parse_volumes(text: str) -> list:
    """从卷纲解析卷结构，返回 [{"num":1, "name":"卷一：潜龙", "start_ch":1, "end_ch":3}, ...]"""
    if not text:
        return []
    volumes = []
    # 匹配 Markdown 标题行: "# 第一卷：xxx" 或 "## 第二卷：xxx"
    # 限制为标题行避免匹配到正文中 "第一卷：xxx" 的引用（如列表项、总览等）
    vol_pattern = re.compile(
        r'^#+\s*(?:第\s*([一二三四五六七八九十\d]+)\s*卷|卷\s*([一二三四五六七八九十\d]+))\s*[：:]\s*(.+)',
        re.MULTILINE
    )
    vol_headers = list(vol_pattern.finditer(text))

    if not vol_headers:
        # 尝试更宽松的匹配（不要求标题前缀）
        vol_pattern2 = re.compile(
            r'(?:第\s*([一二三四五六七八九十\d]+)\s*卷|卷\s*([一二三四五六七八九十\d]+))\s*[：:]\s*(.+)',
            re.MULTILINE
        )
        vol_headers = list(vol_pattern2.finditer(text))
        # 仍无匹配 → 最宽松匹配（有捕获组，兼容无标题无冒号的纯文本）
        if not vol_headers:
            vol_headers = list(re.finditer(
                r'第\s*([一二三四五六七八九十\d]+)\s*卷|卷\s*([一二三四五六七八九十\d]+)',
                text))

    seen_vol_nums = set()
    for i, m in enumerate(vol_headers):
        num_str = m.group(1) or m.group(2) or str(i + 1)
        vol_num = _cn_to_int(num_str) if not num_str.isdigit() else int(num_str)
        if vol_num in seen_vol_nums:
            continue  # 去重：同卷号只取第一次出现（标题行优先）
        seen_vol_nums.add(vol_num)
        name = m.group(3).strip() if m.lastindex and m.lastindex >= 3 and m.group(3) else m.group(0).strip()
        volumes.append({"num": vol_num, "name": name, "start_ch": 1, "end_ch": 999})

    # 提取每卷的章节范围
    for i, vol in enumerate(volumes):
        start_pos = vol_headers[i].start()
        end_pos = vol_headers[i + 1].start() if i + 1 < len(vol_headers) else len(text)
        vol_text = text[start_pos:end_pos]

        # 匹配多种章节区间格式:
        #   第1-20章  /  （1-20章） /  1-5章： /  第1至20章
        range_patterns = [
            r'第\s*(\d+)\s*[至\-~到]\s*(\d+)\s*章',   # 第1-20章 / 第1至20章
            r'[（(]\s*(\d+)\s*[-~]\s*(\d+)\s*章',        # (1-20章)
            r'(?:^|\n)\s*(\d+)\s*[-~]\s*(\d+)\s*章',     # 行首 1-5章
        ]
        all_ranges = []
        for pat in range_patterns:
            all_ranges.extend(re.findall(pat, vol_text, re.MULTILINE))

        if all_ranges:
            vol["start_ch"] = int(all_ranges[0][0])
            vol["end_ch"] = max(int(m[1]) for m in all_ranges)
        else:
            # 找所有 "第X章" 或独立章节号
            ch_nums = re.findall(r'第\s*(\d+)\s*章', vol_text)
            if not ch_nums:
                # 最宽松：匹配任意 "X章" 模式的行首数字
                ch_nums = re.findall(r'(?:^|\n)\s*(\d+)\s*章', vol_text)
                nums = [int(n) for n in ch_nums]
                vol["start_ch"] = min(nums)
                vol["end_ch"] = max(nums)

    # 修正范围重叠（每卷章节号从1开始，需累积偏移）
    # 例：Vol1=1-90章，Vol2原文=1-100章 → 修正为 Vol2=91-190章
    for i in range(1, len(volumes)):
        prev = volumes[i - 1]
        cur = volumes[i]
        if cur["start_ch"] <= prev["end_ch"]:
            # 当前卷章节号与上一卷重叠，需平移
            offset = prev["end_ch"] + 1 - cur["start_ch"]
            cur["start_ch"] += offset
            cur["end_ch"] += offset
        else:
            # 无重叠，但确保连续性
            cur["start_ch"] = max(cur["start_ch"], prev["end_ch"] + 1)
        # 确保 end ≥ start
        cur["end_ch"] = max(cur["end_ch"], cur["start_ch"])

    return volumes


def _parse_chapters(text: str, volumes: list) -> list:
    """从细纲解析各章信息"""
    if not text:
        return []

    chapters = []
    # 匹配 "第X章" 或 "第X章：标题" 或 "第X章 标题"
    pattern = re.compile(
        r'第\s*(\d+)\s*章\s*[：:\s]*([^\n]{0,40})',
        re.MULTILINE
    )
    matches = list(pattern.finditer(text))

    for i, m in enumerate(matches):
        ch_num = int(m.group(1))
        title_hint = m.group(2).strip() if m.group(2) else f"第{ch_num}章"

        # 提取本章的规划文本（到下一章或结束）
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else min(len(text), start + 2000)
        plan_text = text[start:end].strip()[:1500]

        # 确定所属卷
        vol_num = 1
        for v in volumes:
            if v["start_ch"] <= ch_num <= v["end_ch"]:
                vol_num = v["num"]
                break
        if not volumes and ch_num > 0:
            vol_num = 1

        chapters.append({
            "index": ch_num - 1,
            "title_hint": title_hint,
            "volume": vol_num,
            "volume_name": _vol_name(volumes, vol_num),
            "plan_text": plan_text,
        })

    return chapters


def _default_plan(count: int, volumes: list) -> list:
    """默认计划"""
    plan = []
    for i in range(count):
        vol_num = 1
        for v in volumes:
            if v["start_ch"] <= i + 1 <= v["end_ch"]:
                vol_num = v["num"]; break
        plan.append({
            "index": i, "title_hint": f"第{i+1}章", "volume": vol_num,
            "volume_name": _vol_name(volumes, vol_num),
            "plan_text": f"第{i+1}章内容",
        })
    return plan


def _vol_name(volumes: list, num: int) -> str:
    for v in volumes:
        if v["num"] == num:
            return v.get("name", f"卷{num}")
    return f"卷{num}"


def _cn_to_int(cn: str) -> int:
    """中文数字转整数"""
    mapping = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
               '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
    if cn in mapping:
        return mapping[cn]
    # 十一、十二...
    if '十' in cn:
        parts = cn.split('十')
        tens = mapping.get(parts[0], 1) if parts[0] else 1
        ones = mapping.get(parts[1], 0) if len(parts) > 1 and parts[1] else 0
        return tens * 10 + ones
    return 1
