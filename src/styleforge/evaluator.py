"""Offline style-fidelity quality gate: cadence alignment, IP leak scan, and anti-AI-slop detector."""

from __future__ import annotations

import re

from styleforge.models import (
    AiClicheHit,
    EntityLeakHit,
    EvaluationReport,
    MetricDeviation,
    StyleAssetPack,
)
from styleforge.stylometry import AI_CLICHE_PATTERNS, analyze_text

# Patterns considered severe LLM clichés even at low occurrence if source author rarely uses them
SEVERE_CLICHE_NAMES = {
    "一丝不易察觉/闪过一丝",
    "空气仿佛凝固/时间静止",
    "嘴角勾起一抹弧度/冷笑",
    "深吸一口气",
    "心中掀浪/五味杂陈",
    "议论文式AI连接词",
}


def _extract_snippets(text: str, spans: list[tuple[int, int]], max_snippets: int = 3) -> list[str]:
    snippets: list[str] = []
    for start, end in spans[:max_snippets]:
        left = max(0, start - 16)
        right = min(len(text), end + 16)
        chunk = text[left:right].replace("\n", " ").strip()
        snippets.append(f"…{chunk}…")
    return snippets


def _score_metric(
    name: str,
    label_zh: str,
    target: float,
    actual: float,
    tolerance: float,
    weight: float,
    high_hint: str,
    low_hint: str,
) -> tuple[float, MetricDeviation]:
    delta = actual - target
    abs_d = abs(delta)
    if abs_d <= tolerance:
        ratio = 1.0 - 0.15 * (abs_d / max(tolerance, 1e-6))
        severity = "ok"
        guidance = "指标贴合原著成熟期区间，保持当前节奏。"
    elif abs_d <= tolerance * 2.2:
        excess = (abs_d - tolerance) / max(tolerance * 1.2, 1e-6)
        ratio = max(0.35, 0.85 - 0.50 * excess)
        severity = "warn"
        guidance = high_hint if delta > 0 else low_hint
    else:
        excess = min(1.0, (abs_d - tolerance * 2.2) / max(tolerance * 2.0, 1e-6))
        ratio = max(0.0, 0.35 * (1.0 - excess))
        severity = "high"
        guidance = high_hint if delta > 0 else low_hint

    earned = round(weight * ratio, 2)
    return earned, MetricDeviation(
        name=name,
        label_zh=label_zh,
        target=round(target, 2),
        actual=round(actual, 2),
        delta=round(delta, 2),
        tolerance=round(tolerance, 2),
        severity=severity,
        guidance=guidance,
    )


def evaluate_text(
    text: str,
    pack: StyleAssetPack,
    threshold: float = 80.0,
    allow_terms: set[str] | None = None,
) -> EvaluationReport:
    """Run the 3-dimension offline quality gate on a newly generated chapter."""
    gen = analyze_text(text)
    tgt = pack.target_metrics
    allowed = allow_terms or set()

    # 1. Quantitative cadence & rhythm score (max 50)
    specs = [
        (
            "avg_sentence_len",
            "句均字数",
            tgt.avg_sentence_len,
            gen.avg_sentence_len,
            4.5,
            12.0,
            "句子偏长，请把复合长句拆成更干脆的短句或分句。",
            "句子过碎，可适当合并相邻零散短句以恢复原著流畅度。",
        ),
        (
            "avg_clause_len",
            "逗号分句均长",
            tgt.avg_clause_len,
            gen.avg_clause_len,
            2.2,
            10.0,
            "分句偏长、呼吸感偏闷，请增加停顿切分并削减冗余修饰定语。",
            "分句过短、停顿过密，可减少不必要的碎逗号。",
        ),
        (
            "short_sentence_ratio",
            "短句占比（≤10字）",
            tgt.short_sentence_ratio * 100.0,
            gen.short_sentence_ratio * 100.0,
            12.0,
            8.0,
            "短句密度略高于原著，非动作/冲突处可稍放缓语速。",
            "短句比例不足，在转折、冷场与动作落点处补入短促断句。",
        ),
        (
            "dialogue_ratio",
            "对话占比（%）",
            tgt.dialogue_ratio * 100.0,
            gen.dialogue_ratio * 100.0,
            16.0,
            8.0,
            "对白偏密，适当穿插动作白描与环境留白，避免纯台词堆砌。",
            "叙述偏厚重，可把部分心理说明转化为更有锋芒的人物对话。",
        ),
        (
            "avg_paragraph_len",
            "段落均字数",
            tgt.avg_paragraph_len,
            gen.avg_paragraph_len,
            25.0,
            7.0,
            "段落偏厚重，请按动作节拍和对话轮次更频繁地切段留白。",
            "分段过碎，可将同一意群的叙述适度合并成紧凑自然段。",
        ),
        (
            "punctuation_intensity",
            "情绪标点密度（!/… 每千字）",
            tgt.exclamation_per_1k + tgt.ellipsis_per_1k,
            gen.exclamation_per_1k + gen.ellipsis_per_1k,
            4.5,
            5.0,
            "感叹号/省略号偏多，情绪外泄偏重，请改为克制的句号收束。",
            "语气标点略偏平淡，可在对话停顿或情绪峰值处适度运用。",
        ),
    ]

    rhythm_total = 0.0
    deviations: list[MetricDeviation] = []
    for args in specs:
        pts, dev = _score_metric(*args)
        rhythm_total += pts
        deviations.append(dev)
    rhythm_score = round(min(50.0, rhythm_total), 2)

    # 2. Anti-bleeding source entity leak scan (max 25, hard gate on any hit)
    entity_leaks: list[EntityLeakHit] = []
    blocked_terms = [
        t for t in pack.entity_blocklist.all_blocked_terms() if t not in allowed
    ]
    for term in blocked_terms:
        matches = list(re.finditer(re.escape(term), text))
        if matches:
            spans = [(m.start(), m.end()) for m in matches]
            entity_leaks.append(
                EntityLeakHit(
                    term=term,
                    count=len(matches),
                    snippets=_extract_snippets(text, spans),
                )
            )
    entity_leaks.sort(key=lambda h: (-h.count, h.term))
    leak_penalty = min(25.0, len(entity_leaks) * 8.5 + sum(max(0, h.count - 1) for h in entity_leaks) * 1.5)
    anti_bleed_score = round(max(0.0, 25.0 - leak_penalty), 2)

    # 3. Anti-AI-slop scan normalized against source novel baseline (max 25)
    scale_10k = 10000.0 / max(1, gen.cjk_chars)
    ai_cliches: list[AiClicheHit] = []
    cliche_penalty = 0.0

    for name, pattern in AI_CLICHE_PATTERNS:
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        actual_10k = round(len(matches) * scale_10k, 2)
        baseline_10k = float(tgt.ai_cliche_baseline_per_10k.get(name, 0.0))

        is_severe = name in SEVERE_CLICHE_NAMES
        if is_severe and baseline_10k < 0.8:
            flagged = True
            penalty = min(9.0, 4.0 * len(matches))
        elif actual_10k > max(6.0, baseline_10k * 2.2):
            flagged = True
            penalty = min(6.0, 2.0 * len(matches))
        else:
            flagged = False
            penalty = 0.0

        if flagged:
            spans = [(m.start(), m.end()) for m in matches]
            ai_cliches.append(
                AiClicheHit(
                    pattern_name=name,
                    count=len(matches),
                    actual_per_10k=actual_10k,
                    source_baseline_per_10k=round(baseline_10k, 2),
                    snippets=_extract_snippets(text, spans),
                )
            )
            cliche_penalty += penalty

    anti_ai_score = round(max(0.0, 25.0 - min(25.0, cliche_penalty)), 2)

    overall_score = round(rhythm_score + anti_bleed_score + anti_ai_score, 1)
    passed = overall_score >= threshold and len(entity_leaks) == 0

    revision_instructions: list[str] = []
    for leak in entity_leaks:
        revision_instructions.append(
            f"[防串戏] 清除原著专名 `{leak.term}`（出现 {leak.count} 次），替换为新故事设定词。"
        )
    for cl in ai_cliches:
        revision_instructions.append(
            f"[去AI味] 改写 `{cl.pattern_name}`（出现 {cl.count} 次），改用具体动作、停顿或白描。"
        )
    for dev in deviations:
        if dev.severity != "ok":
            revision_instructions.append(
                f"[节奏校准] {dev.label_zh}当前 {dev.actual} vs 目标 {dev.target}：{dev.guidance}"
            )

    return EvaluationReport(
        overall_score=overall_score,
        rhythm_score=rhythm_score,
        anti_bleed_score=anti_bleed_score,
        anti_ai_score=anti_ai_score,
        passed=passed,
        threshold=threshold,
        generated_metrics=gen,
        deviations=deviations,
        entity_leaks=entity_leaks,
        ai_cliches=ai_cliches,
        revision_instructions=revision_instructions,
    )


def format_evaluation_markdown(report: EvaluationReport, pack: StyleAssetPack) -> str:
    """Format an EvaluationReport as a clear Chinese Markdown report."""
    status = "✅ 通过门禁" if report.passed else "⚠️ 未通过门禁（建议执行精准修稿）"
    lines = [
        f"# 「{pack.style_name}」离线文风质检报告",
        "",
        f"- **综合结论**：{status}",
        f"- **综合还原分**：**{report.overall_score:.1f} / 100**（门禁阈值：{report.threshold:.0f}）",
        f"  - 量化节奏贴合度：{report.rhythm_score:.1f} / 50",
        f"  - 防串戏纯净度：{report.anti_bleed_score:.1f} / 25（命中原著实体：{len(report.entity_leaks)} 项）",
        f"  - 去 AI 味自然度：{report.anti_ai_score:.1f} / 25（命中 AI 套话：{len(report.ai_cliches)} 项）",
        f"- **待测文本字数**：{report.generated_metrics.cjk_chars:,} 汉字",
        "",
        "## 一、量化节奏对比",
        "",
        "| 指标 | 原著基准 | 本稿实测 | 偏差 | 状态 | 校准建议 |",
        "| :--- | ---: | ---: | ---: | :---: | :--- |",
    ]
    badge = {"ok": "✅", "warn": "🟡", "high": "🔴"}
    for d in report.deviations:
        lines.append(
            f"| {d.label_zh} | {d.target:.2f} | {d.actual:.2f} | {d.delta:+.2f} | "
            f"{badge.get(d.severity, '')} | {d.guidance} |"
        )

    lines.extend(["", "## 二、防串戏实体扫描", ""])
    if not report.entity_leaks:
        lines.append("- ✅ 未检测到任何原著人名或专有名词泄露。")
    else:
        for h in report.entity_leaks:
            snips = " / ".join(h.snippets)
            lines.append(f"- 🔴 **`{h.term}`**（{h.count} 次）：{snips}")

    lines.extend(["", "## 三、去 AI 味套话检测", ""])
    if not report.ai_cliches:
        lines.append("- ✅ 未检测到超基线的大模型常见套话。")
    else:
        for c in report.ai_cliches:
            snips = " / ".join(c.snippets)
            lines.append(
                f"- 🟡 **`{c.pattern_name}`**（{c.count} 次，折合 {c.actual_per_10k:.1f}/万字 vs 原著基线 {c.source_baseline_per_10k:.1f}/万字）：{snips}"
            )

    if report.llm_judge_notes:
        lines.extend(["", "## 四、LLM 盲测评审意见", "", report.llm_judge_notes.strip()])

    return "\n".join(lines).strip() + "\n"
