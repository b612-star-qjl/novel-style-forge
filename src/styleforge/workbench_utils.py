"""Module 6: Inspiration & Naming Toolbox, Chapter Snapshots & 3-Version Paragraph Comparison, and Platform Publish-Ready Exporter."""

from __future__ import annotations

import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from styleforge.ingest import count_cjk

# Curated offline naming pools across 4 major Chinese web-novel styles
NAME_POOLS: dict[str, dict[str, Any]] = {
    "xianxia": {
        "surnames": ["沈", "陆", "顾", "谢", "萧", "楚", "苏", "叶", "秦", "宁", "燕", "裴", "江", "白", "温", "虞"],
        "given_1": ["清", "玄", "孤", "青", "景", "尘", "墨", "寒", "霜", "微", "云", "鹤", "疏", "昭", "烬", "珩"],
        "given_2": ["舟", "辞", "渊", "鸿", "衣", "歌", "澜", "亭", "衡", "音", "雪", "夜", "归", "明", "照", "安"],
        "faction_prefix": ["太虚", "青霜", "九霄", "玄微", "听雪", "长明", "问剑", "归墟", "天衍", "寒鸦", "沧澜", "赤霄"],
        "faction_suffix": ["宗", "剑阁", "仙宫", "书院", "盟", "古殿", "山庄", "道场", "司"],
        "skill_prefix": ["太初", "九劫", "寒江", "裂空", "无相", "惊蛰", "霜天", "斩月", "星陨", "归元", "焚天", "流光"],
        "skill_suffix": ["剑诀", "刀意", "掌印", "步", "心经", "秘术", "杀阵", "指", "枪法"],
        "tiers": ["炼气", "筑基", "金丹", "元婴", "化神", "炼虚", "合体", "大乘", "渡劫"],
    },
    "historical": {
        "surnames": ["裴", "谢", "崔", "卢", "萧", "沈", "周", "魏", "薛", "宋", "韩", "陈", "陆", "孟", "贺", "严"],
        "given_1": ["知", "景", "明", "承", "元", "仲", "怀", "敬", "守", "靖", "伯", "清", "文", "廷", "允", "德"],
        "given_2": ["礼", "渊", "远", "泽", "安", "衡", "谦", "肃", "言", "度", "昭", "宁", "慎", "修", "诚", "行"],
        "faction_prefix": ["靖安", "锦衣", "皇城", "大理", "玄甲", "镇北", "监察", "听风", "内廷", "东厂", "漕运", "盐铁"],
        "faction_suffix": ["司", "卫", "府", "寺", "营", "阁", "堂", "帮", "院"],
        "skill_prefix": ["破阵", "潜龙", "断水", "疾风", "镇岳", "玄鸟", "铁骑", "无影", "七星", "寒梅"],
        "skill_suffix": ["刀法", "枪谱", "剑术", "身法", "暗器诀", "擒拿手", "内功"],
        "tiers": ["九品末流", "八品武卒", "七品校尉", "六品游击", "五品参将", "四品镇抚", "三品宗师", "二品大宗师", "一品陆地神仙"],
    },
    "urban": {
        "surnames": ["陈", "林", "周", "许", "沈", "陆", "顾", "唐", "程", "宋", "江", "梁", "方", "徐", "季", "何"],
        "given_1": ["默", "岚", "知", "明", "远", "嘉", "思", "安", "泽", "景", "清", "予", "念", "辰", "时", "南"],
        "given_2": ["言", "川", "舟", "然", "恒", "宁", "宇", "轩", "禾", "简", "白", "乔", "野", "书", "朗", "洲"],
        "faction_prefix": ["盛世", "启明", "星环", "华鼎", "深蓝", "天枢", "远景", "云帆", "铭诚", "恒信"],
        "faction_suffix": ["资本", "集团", "科技", "律所", "投行", "研究院", "基金", "控股"],
        "skill_prefix": ["精准", "逆向", "跨市场", "穿透式", "降维", "杠杆", "盲盒", "高频"],
        "skill_suffix": ["做空", "审计术", "谈判术", "套利法", "微表情读心", "危机公关"],
        "tiers": ["实习专员", "项目经理", "高级总监", "事业部副总", "执行合伙人", "董事会核心", "资本操盘手"],
    },
    "scifi": {
        "surnames": ["陆", "陈", "秦", "林", "苏", "白", "黎", "夏", "叶", "纪", "程", "闻", "司", "霍", "唐", "严"],
        "given_1": ["零", "烬", "霜", "星", "曜", "穹", "熵", "渊", "弦", "赫", "岚", "沉", "朔", "凛", "夜", "光"],
        "given_2": ["河", "火", "影", "域", "核", "潮", "镜", "钟", "锚", "塔", "翼", "刃", "尘", "舟", "衡", "维"],
        "faction_prefix": ["霜穹", "深空", "曙光", "黑曜", "零号", "方舟", "铁幕", "星链", "新纪元", "灰塔"],
        "faction_suffix": ["议会", "联合体", "观测站", "重工", "审计署", "财团", "第七局", "舰队"],
        "skill_prefix": ["量子", "引力", "神经", "脉冲", "超导", "零度", "相位", "电磁"],
        "skill_suffix": ["过载", "潜行协议", "护盾", "轨道狙击", "热熔斩", "认知干扰"],
        "tiers": ["F级居民", "E级适配者", "D级执行官", "C级拓荒者", "B级超频者", "A级战略单元", "S级穹顶裁决者"],
    },
}


def generate_names(
    category: str = "person",
    style: str = "xianxia",
    count: int = 10,
    seed: int | None = None,
) -> list[str]:
    """Offline naming generator for persons, factions, skills, and power tiers."""
    pool = NAME_POOLS.get(style, NAME_POOLS["xianxia"])
    rng = random.Random(seed)

    if category == "tiers":
        return list(pool["tiers"])

    results: list[str] = []
    seen: set[str] = set()
    attempts = 0
    while len(results) < count and attempts < count * 15:
        attempts += 1
        if category == "person":
            name = rng.choice(pool["surnames"]) + rng.choice(pool["given_1"]) + rng.choice(pool["given_2"])
        elif category == "faction":
            name = rng.choice(pool["faction_prefix"]) + rng.choice(pool["faction_suffix"])
        elif category == "skill":
            name = rng.choice(pool["skill_prefix"]) + rng.choice(pool["skill_suffix"])
        else:
            raise ValueError(f"不支持的起名类别 `{category}`，可选：person / faction / skill / tiers")
        if name not in seen:
            seen.add(name)
            results.append(name)
    return results


def generate_catchy_titles(
    chapter_num: int,
    keyword: str,
    conflict: str = "",
) -> list[str]:
    """Generate 6 catchy web-novel chapter title candidates (including high-CTR hook styles)."""
    kw = keyword.strip() or "暗局"
    cf = conflict.strip() or "翻盘"
    return [
        f"第{chapter_num}章 {kw}（悬念短标题）",
        f"第{chapter_num}章 账对不上了！{kw}背后的真相",
        f"第{chapter_num}章 你管这叫{kw}？全场脸色变了",
        f"第{chapter_num}章 深夜{kw}，谁才是猎物",
        f"第{chapter_num}章 一张底牌，彻底掀翻{cf}",
        f"第{chapter_num}章 别急，{kw}才刚刚开始",
    ]


# --- Snapshots & 3-Version Paragraph Comparison ---

def _snap_dir(workspace: Path, chapter_num: int) -> Path:
    return workspace / "story" / "snapshots" / f"ch_{chapter_num:03d}"


def save_snapshot(
    workspace: Path,
    chapter_num: int,
    text: str,
    note: str = "",
) -> dict[str, Any]:
    """Save an immutable timestamped chapter snapshot for rollback protection."""
    sdir = _snap_dir(workspace, chapter_num)
    sdir.mkdir(parents=True, exist_ok=True)
    index_path = sdir / "index.json"
    entries = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []

    snap_id = f"snap_{len(entries) + 1:03d}"
    file_path = sdir / f"{snap_id}.md"
    file_path.write_text(text, encoding="utf-8")

    meta = {
        "snap_id": snap_id,
        "chapter_num": chapter_num,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cjk_chars": count_cjk(text),
        "note": note.strip() or "自动快照",
        "file": str(file_path),
    }
    entries.append(meta)
    index_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def list_snapshots(workspace: Path, chapter_num: int) -> list[dict[str, Any]]:
    index_path = _snap_dir(workspace, chapter_num) / "index.json"
    if not index_path.exists():
        return []
    return json.loads(index_path.read_text(encoding="utf-8"))


def rollback_snapshot(workspace: Path, chapter_num: int, snap_id: str) -> Path:
    """Rollback chapter file to a saved snapshot (automatically backing up current version first)."""
    sdir = _snap_dir(workspace, chapter_num)
    target_snap = sdir / f"{snap_id}.md"
    if not target_snap.exists():
        raise FileNotFoundError(f"未找到快照：{target_snap}")

    ch_path = workspace / "story" / "chapters" / f"ch_{chapter_num:03d}.md"
    ch_path.parent.mkdir(parents=True, exist_ok=True)
    if ch_path.exists():
        save_snapshot(workspace, chapter_num, ch_path.read_text(encoding="utf-8"), note=f"回滚前自动备份(->{snap_id})")

    ch_path.write_text(target_snap.read_text(encoding="utf-8"), encoding="utf-8")
    return ch_path


def save_paragraph_variants(
    workspace: Path,
    chapter_num: int,
    slot_name: str,
    variants: list[str],
) -> Path:
    """Save 2-3 paragraph variants for side-by-side comparison before picking one."""
    vdir = _snap_dir(workspace, chapter_num) / "variants"
    vdir.mkdir(parents=True, exist_ok=True)
    data = {
        "chapter_num": chapter_num,
        "slot": slot_name,
        "variants": [
            {"version": f"V{i}", "cjk_chars": count_cjk(v), "text": v.strip()}
            for i, v in enumerate(variants, start=1)
        ],
        "picked": "",
    }
    jpath = vdir / f"{slot_name}.json"
    jpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return jpath


def pick_paragraph_variant(
    workspace: Path,
    chapter_num: int,
    slot_name: str,
    version: str,
) -> str:
    """Pick one variant (e.g., V1/V2/V3) from a saved paragraph comparison slot."""
    jpath = _snap_dir(workspace, chapter_num) / "variants" / f"{slot_name}.json"
    if not jpath.exists():
        raise FileNotFoundError(f"未找到段落对比槽位：{jpath}")
    data = json.loads(jpath.read_text(encoding="utf-8"))
    norm = version.strip().upper()
    for v in data["variants"]:
        if v["version"].upper() == norm:
            data["picked"] = norm
            jpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return str(v["text"])
    raise ValueError(f"无效版本号 `{version}`，可选：{[v['version'] for v in data['variants']]}")


# --- Platform Publish-Ready Exporter ---

MD_BOLD_ITALIC_RE = re.compile(r"(\*\*|__|\*|_|~~|`)(.+?)\1")
MD_HEADING_RE = re.compile(r"^\s*#{1,6}\s*")
MD_QUOTE_RE = re.compile(r"^\s*>\s*")
MD_HR_RE = re.compile(r"^\s*[-*_]{3,}\s*$")
MD_FENCE_RE = re.compile(r"^\s*```.*$")


def clean_for_publish(
    raw_text: str,
    indent: bool = True,
    blank_line_between_paras: bool = True,
) -> tuple[str, dict[str, int]]:
    """Strip Markdown artifacts and format text for Chinese web-novel publishing portals (Qidian/Fanqie/JJWXC)."""
    lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned_paras: list[str] = []

    for line in lines:
        if MD_FENCE_RE.match(line) or MD_HR_RE.match(line):
            continue
        s = MD_HEADING_RE.sub("", line)
        s = MD_QUOTE_RE.sub("", s)
        # Iteratively unwrap bold/italic/code markers
        prev = None
        while prev != s:
            prev = s
            s = MD_BOLD_ITALIC_RE.sub(r"\2", s)
        s = s.strip().lstrip("\u3000")
        if not s:
            continue
        cleaned_paras.append(f"\u3000\u3000{s}" if indent else s)

    sep = "\n\n" if blank_line_between_paras else "\n"
    formatted = sep.join(cleaned_paras) + ("\n" if cleaned_paras else "")

    net_cjk = count_cjk(formatted)
    no_space = len(re.sub(r"\s+", "", formatted))
    stats = {
        "paragraph_count": len(cleaned_paras),
        "cjk_chars": net_cjk,
        "non_whitespace_chars": no_space,
    }
    return formatted, stats


def export_publish_ready(
    source_path: Path,
    output_path: Path,
    indent: bool = True,
    blank_line_between_paras: bool = True,
) -> dict[str, Any]:
    """Clean and export a chapter or compiled manuscript to a publish-ready TXT file."""
    raw = source_path.read_text(encoding="utf-8")
    formatted, stats = clean_for_publish(
        raw,
        indent=indent,
        blank_line_between_paras=blank_line_between_paras,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(formatted, encoding="utf-8")
    return {"output_path": output_path, **stats}
