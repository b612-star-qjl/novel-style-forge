"""Tests for TXT/GB18030/EPUB ingestion, chapter splitting, stylometry, and arc drift diagnosis."""

from __future__ import annotations

from pathlib import Path

from styleforge.ingest import load_novel, split_chapters
from styleforge.stylometry import analyze_novel_arc_drift, analyze_text, format_stylometry_markdown
from tests.fixtures import build_synthetic_novel_text, write_synthetic_epub


def test_load_txt_utf8_and_gb18030(tmp_path: Path) -> None:
    text = build_synthetic_novel_text()
    utf8_path = tmp_path / "novel_utf8.txt"
    gbk_path = tmp_path / "novel_gbk.txt"

    utf8_path.write_text(text, encoding="utf-8")
    gbk_path.write_bytes(text.encode("gb18030"))

    title1, ch1, fmt1 = load_novel(utf8_path)
    title2, ch2, fmt2 = load_novel(gbk_path)

    assert title1 == "novel_utf8"
    assert title2 == "novel_gbk"
    assert "utf-8" in fmt1
    assert "gb18030" in fmt2
    assert len(ch1) == 12
    assert len(ch2) == 12
    assert ch1[0].text == ch2[0].text
    assert ch1[0].era == "early"
    assert ch1[-1].era == "late"


def test_load_epub_spine_order(tmp_path: Path) -> None:
    epub_path = tmp_path / "test_novel.epub"
    chapters_data = [
        ("第一章 初雪", "寒风吹过青石长街。他推开木门走了进去，屋内灯火昏黄，桌上的茶早就凉透了。"),
        ("第二章 对质", "“账本呢？”她冷声问道。“烧了。”他头也不抬，手指轻轻敲着桌面，目光平静得吓人。"),
        ("第三章 暗巷", "瓦片碎裂。黑影从墙头翻落。他暴退半步，反手抽出短刀格挡，火花在夜色里一闪即逝。"),
    ]
    write_synthetic_epub(epub_path, chapters_data)

    title, chapters, fmt = load_novel(epub_path)
    assert fmt == "epub"
    assert title == "霜刃测试录"
    assert len(chapters) == 3
    assert chapters[0].title == "第一章 初雪"
    assert "账本呢" in chapters[1].text
    assert "瓦片碎裂" in chapters[2].text


def test_split_chapters_fallback_when_no_headings() -> None:
    plain = "\n".join(f"这是第{i}段没有章节标题的连续长篇正文，用于验证自动按自然段分节逻辑。" * 8 for i in range(25))
    chapters = split_chapters(plain, fallback_chunk_chars=1200)
    assert len(chapters) >= 3
    assert all(ch.title.startswith("分节") for ch in chapters)


def test_stylometry_and_arc_drift_detects_early_vs_mature() -> None:
    text = build_synthetic_novel_text()
    chapters = split_chapters(text)
    report = analyze_novel_arc_drift(
        novel_title="霜刃测试录",
        source_path="synthetic.txt",
        chapters=chapters,
    )

    assert report.chapter_count == 12
    assert len(report.segments) == 3
    early = next(s.metrics for s in report.segments if s.era == "early")
    mature = report.mature_metrics

    # Early chapters were intentionally written with long sentences & zero dialogue;
    # mature chapters are terse with dialogue & short sentences.
    assert early.avg_sentence_len > mature.avg_sentence_len + 10.0
    assert mature.short_sentence_ratio > early.short_sentence_ratio + 0.2
    assert mature.dialogue_ratio > early.dialogue_ratio
    assert report.drift_score >= 30.0

    md = format_stylometry_markdown(report)
    assert "成熟期核心节奏锚点" in md
    assert "前/中/后期文风演变诊断" in md


def test_analyze_text_handles_dialogue_and_punctuation() -> None:
    sample = "“停手！”他喝道。“凭什么？”对方冷笑……屋里瞬间安静——没人再动。"
    m = analyze_text(sample)
    assert m.cjk_chars > 20
    assert m.dialogue_ratio > 0.15
    assert m.exclamation_per_1k > 0
    assert m.question_per_1k > 0
    assert m.ellipsis_per_1k > 0
    assert m.dash_per_1k > 0
