"""
大纲/细纲/卷纲解析器

从卷纲和细纲中提取结构化的章节计划，
确保生成的章节数、卷数与大纲严格一致。
"""

import re


def parse_chapter_plan(volume_outline: str, detailed_outline: str, fallback_count: int = 5) -> list:
    """解析卷纲+细纲，返回结构化章节计划。

    返回: [
        {"index": 0, "title_hint": "初入江湖", "volume": 1,
         "volume_name": "卷一：潜龙在渊", "plan_text": "核心事件：...人物发展：..."},
        ...
    ]
    """
    # 1. 解析卷纲 → 卷边界
    volumes = _parse_volumes(volume_outline)

    # 2. 解析细纲 → 各章信息
    chapters = _parse_chapters(detailed_outline, volumes)

    # 3. 如果解析失败，用 fallback_count 创建默认计划
    if not chapters:
        chapters = _default_plan(fallback_count, volumes)

    return chapters


def _parse_volumes(text: str) -> list:
    """从卷纲解析卷结构，返回 [{"num":1, "name":"卷一：潜龙", "start_ch":1, "end_ch":3}, ...]"""
    if not text:
        return []
    volumes = []
    # 匹配: "卷X" 或 "第X卷" 或 "第X卷：标题"
    vol_pattern = re.compile(
        r'(?:第\s*([一二三四五六七八九十\d]+)\s*卷|卷\s*([一二三四五六七八九十\d]+))\s*[：:]\s*(.+)',
        re.MULTILINE
    )
    vol_headers = list(vol_pattern.finditer(text))

    if not vol_headers:
        # 尝试更宽松的匹配
        vol_headers = list(re.finditer(r'(?:第[一二三四五六七八九十\d]+卷|卷[一二三四五六七八九十\d]+)', text))

    for i, m in enumerate(vol_headers):
        num_str = m.group(1) or m.group(2) or str(i + 1)
        vol_num = _cn_to_int(num_str) if not num_str.isdigit() else int(num_str)
        name = m.group(3).strip() if m.lastindex and m.lastindex >= 3 and m.group(3) else m.group(0).strip()
        volumes.append({"num": vol_num, "name": name, "start_ch": 1, "end_ch": 999})

    # 提取每卷的章节范围
    for i, vol in enumerate(volumes):
        # 在卷文本中找 "第X-Y章" 或 "第X至Y章"
        start_pos = vol_headers[i].start()
        end_pos = vol_headers[i + 1].start() if i + 1 < len(vol_headers) else len(text)
        vol_text = text[start_pos:end_pos]

        range_match = re.findall(r'第\s*(\d+)\s*[至\-~到]\s*(\d+)\s*章', vol_text)
        if range_match:
            vol["start_ch"] = int(range_match[0][0])
            vol["end_ch"] = int(range_match[0][1])
        else:
            # 找所有章节号
            ch_nums = re.findall(r'第\s*(\d+)\s*章', vol_text)
            if ch_nums:
                nums = [int(n) for n in ch_nums]
                vol["start_ch"] = min(nums)
                vol["end_ch"] = max(nums)

    # 修正范围重叠
    for i in range(len(volumes)):
        if i > 0:
            volumes[i]["start_ch"] = max(volumes[i]["start_ch"], volumes[i - 1]["end_ch"] + 1)
        if i < len(volumes) - 1:
            volumes[i]["end_ch"] = min(volumes[i]["end_ch"], volumes[i + 1]["start_ch"] - 1)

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
