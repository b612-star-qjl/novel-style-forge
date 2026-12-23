"""Module 5: Pre-submission Consistency/Retcon Scanner, Mobile Pacing & Dry-Stretch Health Check, and Platform Compliance Filter."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from styleforge.ingest import count_cjk
from styleforge.stylometry import DIALOGUE_RE
from styleforge.wiki import WikiDatabase, load_wiki_db

# Limb/injury conflict map: injury keyword -> verbs/actions that contradict that injury in the same sentence
INJURY_CONFLICT_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("右手", re.compile(r"右手(?:拔剑|挥剑|握剑|挥刀|握刀|举枪|出拳|一掌|狠狠|猛地|发力|用力|轻松)"), "角色右手带伤/骨折，却出现右手发力或持械动作"),
    ("左手", re.compile(r"左手(?:拔剑|挥剑|握剑|挥刀|握刀|举枪|出拳|一掌|狠狠|猛地|发力|用力|轻松)"), "角色左手带伤/骨折，却出现左手发力或持械动作"),
    ("右臂", re.compile(r"右(?:臂|手)(?:拔剑|挥|握|举|砸|劈|斩|轻松)"), "角色右臂带伤，却出现右臂剧烈动作"),
    ("左臂", re.compile(r"左(?:臂|手)(?:拔剑|挥|握|举|砸|劈|斩|轻松)"), "角色左臂带伤，却出现左臂剧烈动作"),
    ("腿", re.compile(r"(?:大步流星|健步如飞|疾驰|狂奔|纵身跃起|一脚踹)"), "角色腿部带伤/骨折，却出现剧烈奔跑或踢击动作"),
    ("失明", re.compile(r"(?:瞪大双眼|目光如炬|一眼看见|远远望见|盯着对方的眼睛)"), "角色双目失明，却出现正常视觉描写"),
]

TIME_SKIP_RE = re.compile(r"(?:次日|翌日|三天后|三日后|数日后|几日后|半月后|一月后|昼夜兼程|赶了[几数两三]天路|数个时辰后|辗转多日)")
ITEM_USE_RE = re.compile(r"(?:祭出|激发|捏碎|掏出|挥动|动用|施展|取出|服下|使用)")
CONFLICT_EMOTION_RE = re.compile(r"(?:！|？|!|\?|冷笑|怒|喝|杀|斩|劈|逼问|质问|反问|威胁|震|惊|死|血|暗|秘密|背叛|阴谋|反转|底牌|交易|冲突|打脸)")
ALIVE_ACTION_RE = re.compile(r"(?:说道|冷声道|笑道|喝道|问道|转身|走来|走出|抬头|伸手|拔剑|开口)")

# Built-in platform compliance self-check patterns with safe rewrite suggestions
# (Focused on common web-novel review triggers: extreme gore, explicit vulgarity, high-risk phrasing)
DEFAULT_COMPLIANCE_RULES: list[dict[str, Any]] = [
    {
        "category": "血腥暴力过度描写",
        "severity": "high",
        "platforms": ["all", "qidian", "fanqie", "jjwxc"],
        "pattern": r"脑浆迸裂|肠穿肚烂|开膛破肚|凌迟处死|碎尸万段|剥皮抽筋|血肉模糊的碎块",
        "suggestion": "改用克制留白与侧面物理反馈（如“刃光一闪，那人闷哼倒地，再无声息”），避免直白器官血腥词触发平台机审。",
    },
    {
        "category": "低俗擦边高危描写",
        "severity": "high",
        "platforms": ["all", "qidian", "fanqie", "jjwxc"],
        "pattern": r"解开衣带.*?抚摸|衣衫尽褪|春宵一刻.*?娇喘|赤身裸体缠绵",
        "suggestion": "改为“拉灯”式含蓄转场（如“烛火摇曳，夜色渐深”），严守平台脖子以上描写红线。",
    },
    {
        "category": "违规涉政/现实敏感影射风险",
        "severity": "high",
        "platforms": ["all", "qidian", "fanqie", "jjwxc"],
        "pattern": r"推翻现政权|颠覆国家|暴力抗法|邪教仪式献祭活人",
        "suggestion": "确保架空世界观使用完全虚构的朝代/制度名词，避免与现实政治法律概念混用或过度渲染违法细节。",
    },
    {
        "category": "未成年人不当行为风险",
        "severity": "medium",
        "platforms": ["all", "fanqie", "jjwxc"],
        "pattern": r"(?:十[二三四五]岁|初中生|小学生).*?(?:抽烟|酗酒|夜店|开房)",
        "suggestion": "若角色设定为未成年人，请删去吸烟/饮酒/不当场所情节，或将角色年龄调整至成年阶段。",
    },
    {
        "category": "违禁粗口/高频脏话",
        "severity": "low",
        "platforms": ["qidian", "fanqie", "jjwxc"],
        "pattern": r"操你妈|草泥马|他妈的逼|狗娘养的|傻逼",
        "suggestion": "替换为网文通用情绪词（如“混账”“该死”“狗东西”或用冷笑/讽刺替代直白脏话）。",
    },
]


@dataclass
class ConsistencyIssue:
    severity: str  # critical | warn
    category: str  # injury_conflict | dead_character | item_depleted | teleportation | name_typo
    summary: str
    snippet: str
    suggestion: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PacingReport:
    cjk_chars: int
    dialogue_ratio: float
    avg_paragraph_len: float
    long_mobile_paragraphs: list[tuple[int, int, str]]  # (para_idx, char_len, preview)
    emotion_curve: list[tuple[str, float]]  # (chunk_label, tension_0_to_100)
    dry_stretches: list[tuple[int, int, int, str]]  # (start_char, end_char, length, preview)
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ComplianceHit:
    category: str
    severity: str
    matched_text: str
    snippet: str
    suggestion: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _snippet_around(text: str, start: int, end: int, radius: int = 18) -> str:
    l = max(0, start - radius)
    r = min(len(text), end + radius)
    return "…" + text[l:r].replace("\n", " ").strip() + "…"


def check_chapter_consistency(
    workspace: Path,
    chapter_text: str,
    db: WikiDatabase | None = None,
) -> list[ConsistencyIssue]:
    """Offline pre-submission consistency & retcon detector against the structured Wiki DB."""
    wiki = db or load_wiki_db(workspace)
    issues: list[ConsistencyIssue] = []

    sentences = [s.strip() for s in re.split(r"[。！？!?\n]+", chapter_text) if s.strip()]

    # 1. Character injury conflicts & dead character checks
    for card in wiki.characters:
        names = [card.name] + [a for a in card.aliases if len(a) >= 2]
        if not names:
            continue

        # Dead character acting alive
        if card.life_status == "死亡":
            for nm in names:
                pat = re.compile(re.escape(nm) + r"[\u4e00-\u9fff]{0,4}" + ALIVE_ACTION_RE.pattern)
                for m in pat.finditer(chapter_text):
                    issues.append(
                        ConsistencyIssue(
                            severity="critical",
                            category="dead_character",
                            summary=f"已死亡角色「{card.name}」疑似在本章作为活人出场行动",
                            snippet=_snippet_around(chapter_text, m.start(), m.end()),
                            suggestion="若是回忆/幻觉场景请明确加注时空提示，否则属于严重吃书穿帮。",
                        )
                    )

        # Injury / limb contradictions
        if card.injuries:
            inj_text = " ".join(card.injuries)
            for sent in sentences:
                if not any(nm in sent for nm in names):
                    continue
                for inj_key, conflict_pat, reason in INJURY_CONFLICT_RULES:
                    if inj_key in inj_text and conflict_pat.search(sent):
                        issues.append(
                            ConsistencyIssue(
                                severity="critical",
                                category="injury_conflict",
                                summary=f"角色「{card.name}」伤势冲突（设定：{inj_text}）",
                                snippet=sent[:60],
                                suggestion=f"{reason}。请改为用未受伤肢体代劳，或先交代伤势已愈合。",
                            )
                        )

    # 2. Depleted / consumed / lost item reuse
    for it in wiki.items:
        if it.durability_status in ("已消耗", "遗失") or it.quantity <= 0:
            for sent in sentences:
                if it.name in sent and ITEM_USE_RE.search(sent):
                    issues.append(
                        ConsistencyIssue(
                            severity="critical",
                            category="item_depleted",
                            summary=f"已消耗/遗失道具「{it.name}」疑似再次被使用（当前数量:{it.quantity}, 状态:{it.durability_status}）",
                            snippet=sent[:60],
                            suggestion="请确认主角是否补充了新道具，否则删除此处误用避免吃书。",
                        )
                    )

    # 3. Travel-time geographic teleportation check
    mentioned_locs = [loc for loc in wiki.locations if loc.name and loc.name in chapter_text]
    if len(mentioned_locs) >= 2 and not TIME_SKIP_RE.search(chapter_text):
        seen_pairs: set[tuple[str, str]] = set()
        for loc_a in mentioned_locs:
            for loc_b in mentioned_locs:
                if loc_a.name == loc_b.name:
                    continue
                pair_key = tuple(sorted((loc_a.name, loc_b.name)))
                if pair_key in seen_pairs:
                    continue
                hours = loc_a.travel_times_hours.get(loc_b.name)
                if hours is not None and hours >= 12.0:
                    seen_pairs.add(pair_key)
                    issues.append(
                        ConsistencyIssue(
                            severity="warn",
                            category="teleportation",
                            summary=f"疑似地理闪现：「{loc_a.name}」与「{loc_b.name}」同章出现（设定路程需 {hours:g} 小时），但未检测到时间跨度过渡词",
                            snippet=f"{loc_a.name} ↔ {loc_b.name}（约 {hours:g} 小时路程）",
                            suggestion="若角色亲身往返两地，请补足赶路时间过渡（如“三日后”“昼夜兼程”）；若为双线切镜或口头提及则可忽略。",
                        )
                    )

    return issues


def check_pacing_and_mobile_readability(
    chapter_text: str,
    max_mobile_para_chars: int = 140,
    dry_window_chars: int = 1200,
) -> PacingReport:
    """Audit dialogue ratio, mobile paragraph density, emotion curve, and consecutive low-conflict dry stretches."""
    paragraphs = [p.strip() for p in chapter_text.split("\n") if p.strip()]
    total_cjk = count_cjk(chapter_text)
    if total_cjk == 0:
        return PacingReport(0, 0.0, 0.0, [], [], [], ["正文为空。"])

    dialogue_cjk = sum(count_cjk(m) for m in DIALOGUE_RE.findall(chapter_text))
    dialogue_ratio = round(min(1.0, dialogue_cjk / total_cjk), 4)

    para_lens = [count_cjk(p) for p in paragraphs]
    avg_para = round(sum(para_lens) / max(1, len(para_lens)), 1)

    long_paras: list[tuple[int, int, str]] = []
    for idx, (p, plen) in enumerate(zip(paragraphs, para_lens), start=1):
        if plen > max_mobile_para_chars:
            long_paras.append((idx, plen, p[:35] + "…"))

    # Compute emotion/tension curve across adaptive blocks (300 chars on long chapters, smaller on short scenes)
    clean_text = "\n".join(paragraphs)
    block_size = 300 if len(clean_text) >= 1500 else max(45, len(clean_text) // 6)
    curve: list[tuple[str, float]] = []
    dry_stretches: list[tuple[int, int, int, str]] = []

    dry_start: int | None = None
    dry_accum = 0

    pos = 0
    block_idx = 1
    while pos < len(clean_text):
        chunk = clean_text[pos : pos + block_size]
        c_cjk = count_cjk(chunk)
        if c_cjk == 0:
            pos += block_size
            continue
        dial = sum(count_cjk(m) for m in DIALOGUE_RE.findall(chunk)) / max(1, c_cjk)
        cues = len(CONFLICT_EMOTION_RE.findall(chunk))
        tension = min(100.0, round(dial * 45.0 + cues * 8.5, 1))
        curve.append((f"段块{block_idx}({pos}~{pos + len(chunk)}字)", tension))

        if tension < 15.0:
            if dry_start is None:
                dry_start = pos
            dry_accum += c_cjk
        else:
            if dry_start is not None and dry_accum >= dry_window_chars:
                dry_stretches.append((dry_start, pos, dry_accum, clean_text[dry_start : dry_start + 45].replace("\n", " ") + "…"))
            dry_start = None
            dry_accum = 0

        pos += block_size
        block_idx += 1

    if dry_start is not None and dry_accum >= dry_window_chars:
        dry_stretches.append((dry_start, len(clean_text), dry_accum, clean_text[dry_start : dry_start + 45].replace("\n", " ") + "…"))

    warnings: list[str] = []
    if long_paras:
        warnings.append(
            f"📱 手机端排版告警：发现 {len(long_paras)} 个超过 {max_mobile_para_chars} 字的大砖块段落，手机阅读易劝退，建议拆分短段。"
        )
    if dry_stretches:
        for st, ed, length, _ in dry_stretches:
            warnings.append(
                f"📉 节奏闷水告警：约第 {st}~{ed} 字区间存在连续 {length} 字低冲突/低对话闷水段，建议插入冲突钩子、对白交锋或信息揭露！"
            )
    if dialogue_ratio < 0.15 and total_cjk >= 800:
        warnings.append(f"💬 对话占比偏低（{dialogue_ratio * 100:.1f}%），网文长段纯叙述容易发闷，可适当转为人物交锋对话。")

    return PacingReport(
        cjk_chars=total_cjk,
        dialogue_ratio=dialogue_ratio,
        avg_paragraph_len=avg_para,
        long_mobile_paragraphs=long_paras,
        emotion_curve=curve,
        dry_stretches=dry_stretches,
        warnings=warnings,
    )


def check_platform_compliance(
    chapter_text: str,
    platform: str = "general",
    custom_rules_path: Path | None = None,
) -> list[ComplianceHit]:
    """Scan chapter text for platform-sensitive or high-risk phrasing and provide compliant rewrite tips."""
    rules = list(DEFAULT_COMPLIANCE_RULES)
    if custom_rules_path and custom_rules_path.exists():
        extra = json.loads(custom_rules_path.read_text(encoding="utf-8"))
        if isinstance(extra, list):
            rules.extend(extra)

    hits: list[ComplianceHit] = []
    for rule in rules:
        plats = rule.get("platforms", ["all"])
        if platform != "general" and "all" not in plats and platform not in plats:
            continue
        pat = re.compile(str(rule["pattern"]))
        for m in pat.finditer(chapter_text):
            hits.append(
                ComplianceHit(
                    category=str(rule.get("category", "敏感词风险")),
                    severity=str(rule.get("severity", "medium")),
                    matched_text=m.group(0),
                    snippet=_snippet_around(chapter_text, m.start(), m.end()),
                    suggestion=str(rule.get("suggestion", "建议替换为更克制合规的表达。")),
                )
            )
    return hits


def format_full_check_markdown(
    consistency_issues: list[ConsistencyIssue],
    pacing: PacingReport,
    compliance_hits: list[ComplianceHit],
    platform: str = "general",
) -> str:
    """Render a unified pre-publish inspection report covering consistency, pacing, and compliance."""
    lines = [
        f"# 交稿前综合质检报告（平台合规基准：`{platform}`）",
        "",
        "## 一、一致性与穿帮扫描（防吃书）",
        "",
    ]
    if not consistency_issues:
        lines.append("- ✅ 未检测到伤势肢体冲突、死亡角色诈尸、已消耗道具复用或地理闪现穿帮。")
    else:
        for iss in consistency_issues:
            icon = "🔴" if iss.severity == "critical" else "🟡"
            lines.append(f"- {icon} **[{iss.category}] {iss.summary}**")
            lines.append(f"  - 原文片段：`{iss.snippet}`")
            lines.append(f"  - 修正建议：{iss.suggestion}")

    lines.extend(
        [
            "",
            "## 二、手机端节奏与爽点体检",
            "",
            f"- **正文汉字数**：{pacing.cjk_chars:,} 字",
            f"- **对话占比**：{pacing.dialogue_ratio * 100:.1f}%",
            f"- **平均段落字数**：{pacing.avg_paragraph_len:.1f} 字（手机端推荐 30~90 字）",
            f"- **超长砖块段落数（>140字）**：{len(pacing.long_mobile_paragraphs)} 段",
            f"- **连续闷水段告警**：{len(pacing.dry_stretches)} 处",
        ]
    )
    for w in pacing.warnings:
        lines.append(f"- {w}")
    if pacing.emotion_curve:
        curve_str = " → ".join(f"{val:.0f}" for _, val in pacing.emotion_curve[:12])
        lines.append(f"- **情绪张力曲线（分段0~100）**：`{curve_str}`")

    lines.extend(["", "## 三、平台敏感词与合规自查", ""])
    if not compliance_hits:
        lines.append("- ✅ 未命中高危血腥/低俗/违规敏感词。")
    else:
        for h in compliance_hits:
            lines.append(f"- 🟨 **[{h.category} / {h.severity}]** 命中 `{h.matched_text}`（{h.snippet}）")
            lines.append(f"  - 合规替换建议：{h.suggestion}")

    return "\n".join(lines).strip() + "\n"
