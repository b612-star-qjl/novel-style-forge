"""Full-book quantitative stylometry and early-vs-mature arc drift diagnosis."""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter

from styleforge.ingest import count_cjk
from styleforge.models import (
    ArcDriftReport,
    ArcSegmentStats,
    Chapter,
    StylometryMetrics,
)

DIALOGUE_RE = re.compile(r"(?:“[^”\n]*”|「[^」\n]*」|『[^』\n]*』|\"[^\"\n]*\")")
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?]+")
CLAUSE_SPLIT_RE = re.compile(r"[，,、；;：:。！？!?]+")
FOUR_CHAR_RE = re.compile(r"(?<![\u4e00-\u9fff])([\u4e00-\u9fff]{4})(?![\u4e00-\u9fff])")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

# Curated Chinese authorial function words / discourse markers (genre-neutral)
FUNCTION_MARKERS: tuple[str, ...] = (
    "却",
    "倒",
    "偏偏",
    "索性",
    "竟",
    "竟然",
    "浑然",
    "旋即",
    "须臾",
    "片刻",
    "良久",
    "半晌",
    "毕竟",
    "未曾",
    "罢了",
    "也罢",
    "固然",
    "莫非",
    "岂料",
    "何况",
    "况且",
    "于是",
    "便",
    "遂",
    "且",
    "仍",
    "尚",
    "亦",
    "只见",
    "只听",
    "唯独",
    "恰逢",
    "倏然",
    "陡然",
    "猛然",
    "骤然",
    "忽而",
    "顿了顿",
    "微微",
    "缓缓",
    "淡淡",
    "漠然",
    "嗤笑",
    "冷哼",
    "低语",
    "沉吟",
    "似乎",
    "好像",
    "仿佛",
    "宛如",
    "犹如",
    "不禁",
    "不由得",
    "然而",
    "不过",
    "只是",
    "终究",
    "到底",
    "果然",
    "索性",
)

# Common Chinese LLM prose clichés ("AI味") tracked both as source baseline and output gate
AI_CLICHE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("一丝不易察觉/闪过一丝", re.compile(r"(?:闪过|掠过|浮现出?|带着|流露出?)一丝(?:不易察觉|难以察觉|冰冷|复杂|玩味|冷意|讥讽|苦涩)?")),
    ("空气仿佛凝固/时间静止", re.compile(r"(?:空气|气氛|时间|四周)[仿似]?佛?(?:在?[这那]?一[瞬刻]间?)?(?:彻底)?(?:凝固|静止|停滞)")),
    ("嘴角勾起一抹/微微上扬", re.compile(r"嘴角(?:微微)?(?:勾起|扬起|翘起)一抹|嘴角(?:微微|轻轻)?上扬")),
    ("命运的齿轮开始转动", re.compile(r"命运的齿轮(?:悄然|缓缓)?开始转动")),
    ("深吸一口气", re.compile(r"深吸了?一口气")),
    ("不禁/不由得高频", re.compile(r"不禁|不由得|情不自禁")),
    ("仿佛/宛如高频", re.compile(r"仿佛|宛如|犹如")),
    ("眼神深邃/眸光一闪", re.compile(r"(?:眼神|目光)(?:变得)?(?:深邃|锐利如刀|如炬)|(?:眸光|眼中精光)一闪")),
    ("声音不大却/语气平淡却", re.compile(r"(?:声音|嗓音)不大[，,]?却|语气平淡[，,]?却|一字一顿")),
    ("心中掀浪/五味杂陈", re.compile(r"心中(?:掀起|涌起)了?(?:惊涛骇浪|滔天巨浪|一阵)|五味杂陈|百感交集")),
    ("议论文式AI连接词", re.compile(r"总而言之|归根结底|毫无疑问|不可否认|值得一提的是|显而易见")),
]

GENERIC_STARTER_STOP = {
    "这是",
    "那是",
    "他的",
    "她的",
    "我的",
    "你的",
    "他们",
    "她们",
    "我们",
    "你们",
    "自己",
    "没有",
    "不是",
    "一个",
    "这个",
    "那个",
}


def analyze_text(
    text: str,
    exclude_terms: set[str] | None = None,
) -> StylometryMetrics:
    """Compute quantitative prose rhythm and lexical signature metrics."""
    excluded = exclude_terms or set()
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    total_chars = sum(len(p) for p in paragraphs)
    cjk_chars = count_cjk(text)
    if cjk_chars == 0:
        return StylometryMetrics(
            total_chars=total_chars,
            cjk_chars=0,
            paragraph_count=len(paragraphs),
            sentence_count=0,
            avg_sentence_len=0.0,
            median_sentence_len=0.0,
            std_sentence_len=0.0,
            short_sentence_ratio=0.0,
            long_sentence_ratio=0.0,
            avg_clause_len=0.0,
            avg_paragraph_len=0.0,
            single_sentence_para_ratio=0.0,
            dialogue_ratio=0.0,
            avg_dialogue_len=0.0,
            exclamation_per_1k=0.0,
            question_per_1k=0.0,
            ellipsis_per_1k=0.0,
            dash_per_1k=0.0,
        )

    # Dialogue stats
    dialogue_matches = DIALOGUE_RE.findall(text)
    dialogue_cjk_lens = [count_cjk(m) for m in dialogue_matches if count_cjk(m) > 0]
    dialogue_cjk_total = sum(dialogue_cjk_lens)
    dialogue_ratio = min(1.0, dialogue_cjk_total / max(1, cjk_chars))
    avg_dialogue_len = (
        sum(dialogue_cjk_lens) / len(dialogue_cjk_lens) if dialogue_cjk_lens else 0.0
    )

    # Sentences & clauses
    sentence_lens: list[int] = []
    clause_lens: list[int] = []
    single_sentence_paras = 0
    starter_counter: Counter[str] = Counter()

    for para in paragraphs:
        # Preserve ellipsis inside sentence before splitting on sentence enders
        normalized_para = para.replace("……", "§").replace("...", "§")
        raw_sents = [s.strip() for s in SENTENCE_SPLIT_RE.split(normalized_para) if count_cjk(s) > 0]
        if len(raw_sents) == 1:
            single_sentence_paras += 1

        for s in raw_sents:
            s_clean = s.replace("§", "")
            s_len = count_cjk(s_clean)
            if s_len == 0:
                continue
            sentence_lens.append(s_len)

            # Narration starter (skip sentences starting with dialogue quotes)
            stripped = s_clean.lstrip()
            if stripped and stripped[0] not in '“「『"':
                m = CJK_RUN_RE.match(stripped)
                if m and len(m.group(0)) >= 2:
                    starter = m.group(0)[:2]
                    if starter not in GENERIC_STARTER_STOP and not any(
                        starter in term for term in excluded if len(term) <= 3
                    ):
                        starter_counter[starter] += 1

            for cl in CLAUSE_SPLIT_RE.split(s_clean):
                cl_len = count_cjk(cl)
                if cl_len > 0:
                    clause_lens.append(cl_len)

    sent_count = len(sentence_lens)
    avg_sent = statistics.fmean(sentence_lens) if sent_count else 0.0
    med_sent = statistics.median(sentence_lens) if sent_count else 0.0
    std_sent = statistics.pstdev(sentence_lens) if sent_count > 1 else 0.0
    short_ratio = (
        sum(1 for x in sentence_lens if x <= 10) / sent_count if sent_count else 0.0
    )
    long_ratio = (
        sum(1 for x in sentence_lens if x >= 35) / sent_count if sent_count else 0.0
    )
    avg_clause = statistics.fmean(clause_lens) if clause_lens else 0.0

    para_lens = [count_cjk(p) for p in paragraphs if count_cjk(p) > 0]
    avg_para = statistics.fmean(para_lens) if para_lens else 0.0
    single_para_ratio = single_sentence_paras / max(1, len(paragraphs))

    # Punctuation density per 1,000 CJK chars
    scale_1k = 1000.0 / max(1, cjk_chars)
    excl_1k = (text.count("！") + text.count("!")) * scale_1k
    quest_1k = (text.count("？") + text.count("?")) * scale_1k
    ellip_1k = (len(re.findall(r"……|\.{3,}", text))) * scale_1k
    dash_1k = (len(re.findall(r"——|--", text))) * scale_1k

    # Function markers frequency
    marker_counter: Counter[str] = Counter()
    for marker in set(FUNCTION_MARKERS):
        cnt = text.count(marker)
        if cnt > 0:
            marker_counter[marker] = cnt

    # Four-character idiomatic blocks bounded by punctuation (filtered against entities)
    four_counter: Counter[str] = Counter()
    for m in FOUR_CHAR_RE.findall(text):
        if m not in excluded and not any(t in m for t in excluded if len(t) >= 2):
            four_counter[m] += 1
    top_four = [(w, c) for w, c in four_counter.most_common(25) if c >= 2][:15]

    # AI cliché baseline density per 10,000 CJK chars
    scale_10k = 10000.0 / max(1, cjk_chars)
    cliche_baseline: dict[str, float] = {}
    for name, pattern in AI_CLICHE_PATTERNS:
        hits = len(pattern.findall(text))
        cliche_baseline[name] = round(hits * scale_10k, 3)

    return StylometryMetrics(
        total_chars=total_chars,
        cjk_chars=cjk_chars,
        paragraph_count=len(paragraphs),
        sentence_count=sent_count,
        avg_sentence_len=round(avg_sent, 2),
        median_sentence_len=round(med_sent, 2),
        std_sentence_len=round(std_sent, 2),
        short_sentence_ratio=round(short_ratio, 4),
        long_sentence_ratio=round(long_ratio, 4),
        avg_clause_len=round(avg_clause, 2),
        avg_paragraph_len=round(avg_para, 2),
        single_sentence_para_ratio=round(single_para_ratio, 4),
        dialogue_ratio=round(dialogue_ratio, 4),
        avg_dialogue_len=round(avg_dialogue_len, 2),
        exclamation_per_1k=round(excl_1k, 2),
        question_per_1k=round(quest_1k, 2),
        ellipsis_per_1k=round(ellip_1k, 2),
        dash_per_1k=round(dash_1k, 2),
        top_sentence_starters=starter_counter.most_common(15),
        top_function_markers=marker_counter.most_common(20),
        top_four_char_idioms=top_four,
        ai_cliche_baseline_per_10k=cliche_baseline,
    )


def _compute_drift(early: StylometryMetrics, mature: StylometryMetrics) -> tuple[float, list[str]]:
    notes: list[str] = []
    if early.cjk_chars == 0 or mature.cjk_chars == 0:
        return 0.0, ["章节体量较小，无法区分前中后期文风漂移，默认使用全书指标。"]

    diffs: list[float] = []

    sent_diff = mature.avg_sentence_len - early.avg_sentence_len
    diffs.append(min(1.0, abs(sent_diff) / 8.0))
    if abs(sent_diff) >= 2.0:
        direction = "缩短（更紧凑冷峻）" if sent_diff < 0 else "加长（更舒缓铺陈）"
        notes.append(
            f"句均字数由前期 {early.avg_sentence_len:.1f} 字演变至成熟期 {mature.avg_sentence_len:.1f} 字，整体{direction}。"
        )

    clause_diff = mature.avg_clause_len - early.avg_clause_len
    diffs.append(min(1.0, abs(clause_diff) / 3.5))
    if abs(clause_diff) >= 1.0:
        notes.append(
            f"逗号分句均长由 {early.avg_clause_len:.1f} 字变为 {mature.avg_clause_len:.1f} 字。"
        )

    short_diff = (mature.short_sentence_ratio - early.short_sentence_ratio) * 100
    diffs.append(min(1.0, abs(short_diff) / 20.0))
    if abs(short_diff) >= 5.0:
        notes.append(
            f"短句（≤10字）占比由 {early.short_sentence_ratio * 100:.1f}% 变化至 {mature.short_sentence_ratio * 100:.1f}%。"
        )

    dial_diff = (mature.dialogue_ratio - early.dialogue_ratio) * 100
    diffs.append(min(1.0, abs(dial_diff) / 20.0))
    if abs(dial_diff) >= 5.0:
        notes.append(
            f"对话占比由前期 {early.dialogue_ratio * 100:.1f}% 变化至成熟期 {mature.dialogue_ratio * 100:.1f}%。"
        )

    para_diff = mature.avg_paragraph_len - early.avg_paragraph_len
    diffs.append(min(1.0, abs(para_diff) / 30.0))
    if abs(para_diff) >= 10.0:
        notes.append(
            f"段落均字数由 {early.avg_paragraph_len:.1f} 字变化至 {mature.avg_paragraph_len:.1f} 字。"
        )

    score = round(statistics.fmean(diffs) * 100.0, 1)
    if not notes:
        notes.append("全书前、中、后期句法与节奏指标高度稳定，无显著文风漂移。")
    elif score >= 30.0:
        notes.append("检测到较明显的前后期文风成熟化演变，强烈建议以「成熟期（30%~95%）」为加权基准进行提炼。")
    else:
        notes.append("检测到温和的文风演进，默认采用「成熟期加权抽样」可获得最稳健的作者定型笔法。")
    return score, notes


def analyze_novel_arc_drift(
    novel_title: str,
    source_path: str,
    chapters: list[Chapter],
    exclude_terms: set[str] | None = None,
) -> ArcDriftReport:
    """Analyze the entire novel and diagnose stylistic evolution across early/middle/late arcs."""
    full_text = "\n".join(ch.text for ch in chapters)
    overall = analyze_text(full_text, exclude_terms=exclude_terms)

    segments: list[ArcSegmentStats] = []
    for era in ("early", "middle", "late"):
        era_chs = [ch for ch in chapters if ch.era == era]
        if not era_chs:
            continue
        era_text = "\n".join(ch.text for ch in era_chs)
        segments.append(
            ArcSegmentStats(
                era=era,
                chapter_start=era_chs[0].index,
                chapter_end=era_chs[-1].index,
                char_count=sum(ch.char_count for ch in era_chs),
                metrics=analyze_text(era_text, exclude_terms=exclude_terms),
            )
        )

    mature_chs = [ch for ch in chapters if 0.30 <= ch.position_ratio <= 0.95]
    if not mature_chs:
        mature_chs = [ch for ch in chapters if ch.era in ("middle", "late")] or chapters
    mature_metrics = analyze_text(
        "\n".join(ch.text for ch in mature_chs),
        exclude_terms=exclude_terms,
    )

    early_seg = next((s.metrics for s in segments if s.era == "early"), overall)
    drift_score, drift_notes = _compute_drift(early_seg, mature_metrics)

    return ArcDriftReport(
        novel_title=novel_title,
        source_path=source_path,
        chapter_count=len(chapters),
        overall_metrics=overall,
        mature_metrics=mature_metrics,
        segments=segments,
        drift_score=drift_score,
        drift_notes=drift_notes,
        recommended_era="mature" if drift_score >= 15.0 else "mature",
        recommended_ratio_range=(0.30, 0.95),
    )


def format_stylometry_markdown(report: ArcDriftReport) -> str:
    """Render a concise, actionable Markdown stylometry report for humans and Gemini."""
    m = report.mature_metrics
    ov = report.overall_metrics
    era_zh = {"early": "前期 (0%~25%)", "middle": "中期 (25%~70%)", "late": "后期 (70%~100%)"}

    lines = [
        f"# 《{report.novel_title}》全书量化文风与演变诊断报告",
        "",
        f"- **总章节数**：{report.chapter_count} 章",
        f"- **全书汉字量**：{ov.cjk_chars:,} 字（成熟期基准区间：{m.cjk_chars:,} 字）",
        f"- **文风演变指数**：{report.drift_score} / 100（推荐提炼基准：`{report.recommended_era}` 成熟期 30%~95%）",
        "",
        "## 1. 成熟期核心节奏锚点（Gemini 写作硬性指标）",
        "",
        "| 指标维度 | 成熟期基准值 | 全书均值 | 写作控制建议区间 |",
        "| :--- | ---: | ---: | :--- |",
        f"| 句均字数 | {m.avg_sentence_len:.1f} 字 | {ov.avg_sentence_len:.1f} 字 | {max(6.0, m.avg_sentence_len - 3.5):.1f} ~ {m.avg_sentence_len + 3.5:.1f} 字 |",
        f"| 句长标准差（长短句波动） | {m.std_sentence_len:.1f} | {ov.std_sentence_len:.1f} | 保持相近的长短交错节奏 |",
        f"| 逗号分句均长（呼吸感） | {m.avg_clause_len:.1f} 字 | {ov.avg_clause_len:.1f} 字 | {max(4.0, m.avg_clause_len - 1.5):.1f} ~ {m.avg_clause_len + 1.5:.1f} 字 |",
        f"| 短句占比（≤10字） | {m.short_sentence_ratio * 100:.1f}% | {ov.short_sentence_ratio * 100:.1f}% | {max(0.0, m.short_sentence_ratio * 100 - 8):.0f}% ~ {min(100.0, m.short_sentence_ratio * 100 + 8):.0f}% |",
        f"| 长句占比（≥35字） | {m.long_sentence_ratio * 100:.1f}% | {ov.long_sentence_ratio * 100:.1f}% | {max(0.0, m.long_sentence_ratio * 100 - 6):.0f}% ~ {min(100.0, m.long_sentence_ratio * 100 + 6):.0f}% |",
        f"| 段落均字数 | {m.avg_paragraph_len:.1f} 字 | {ov.avg_paragraph_len:.1f} 字 | {max(15.0, m.avg_paragraph_len - 18):.0f} ~ {m.avg_paragraph_len + 18:.0f} 字 |",
        f"| 单句成段占比 | {m.single_sentence_para_ratio * 100:.1f}% | {ov.single_sentence_para_ratio * 100:.1f}% | 保持相似的留白与切段频率 |",
        f"| 对话占比 | {m.dialogue_ratio * 100:.1f}% | {ov.dialogue_ratio * 100:.1f}% | {max(0.0, m.dialogue_ratio * 100 - 10):.0f}% ~ {min(100.0, m.dialogue_ratio * 100 + 10):.0f}% |",
        f"| 平均单句台词长度 | {m.avg_dialogue_len:.1f} 字 | {ov.avg_dialogue_len:.1f} 字 | 贴近作者口语长短习惯 |",
        f"| 感叹号 / 问号密度（每千字） | {m.exclamation_per_1k:.2f} / {m.question_per_1k:.2f} | {ov.exclamation_per_1k:.2f} / {ov.question_per_1k:.2f} | 克制情绪标点溢出 |",
        f"| 省略号 / 破折号密度（每千字） | {m.ellipsis_per_1k:.2f} / {m.dash_per_1k:.2f} | {ov.ellipsis_per_1k:.2f} / {ov.dash_per_1k:.2f} | 复刻停顿与语意转折习惯 |",
        "",
        "## 2. 前/中/后期文风演变诊断",
        "",
    ]
    for note in report.drift_notes:
        lines.append(f"- {note}")

    if report.segments:
        lines.extend(
            [
                "",
                "| 阶段 | 章节范围 | 字数 | 句均字数 | 分句均长 | 短句占比 | 对话占比 | 段均字数 |",
                "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for seg in report.segments:
            sm = seg.metrics
            lines.append(
                f"| {era_zh.get(seg.era, seg.era)} | 第{seg.chapter_start}~{seg.chapter_end}章 | "
                f"{seg.char_count:,} | {sm.avg_sentence_len:.1f} | {sm.avg_clause_len:.1f} | "
                f"{sm.short_sentence_ratio * 100:.1f}% | {sm.dialogue_ratio * 100:.1f}% | {sm.avg_paragraph_len:.1f} |"
            )

    lines.extend(["", "## 3. 作者高频语言指纹（已过滤常见专名）", ""])
    if m.top_function_markers:
        markers = "、".join(f"`{w}`({c})" for w, c in m.top_function_markers[:15])
        lines.append(f"- **高频功能词/连接副词**：{markers}")
    if m.top_sentence_starters:
        starters = "、".join(f"`{w}`({c})" for w, c in m.top_sentence_starters[:12])
        lines.append(f"- **高频叙述句首词**：{starters}")
    if m.top_four_char_idioms:
        idioms = "、".join(f"`{w}`({c})" for w, c in m.top_four_char_idioms[:12])
        lines.append(f"- **高频四字格/短语**：{idioms}")

    return "\n".join(lines).strip() + "\n"
