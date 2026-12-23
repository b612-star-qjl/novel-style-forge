"""Tests for source-novel entity blocklist extraction and mature-era 5-scene stratified sampling."""

from __future__ import annotations

from styleforge.entities import extract_entity_blocklist
from styleforge.ingest import split_chapters
from styleforge.models import SCENE_TYPES
from styleforge.sampler import infer_scene_type, sample_excerpts
from tests.fixtures import build_synthetic_novel_text


def test_entity_blocklist_extracts_characters_and_world_terms() -> None:
    chapters = split_chapters(build_synthetic_novel_text())
    blocklist = extract_entity_blocklist(chapters)

    char_names = {w for w, _ in blocklist.character_names}
    world_terms = {w for w, _ in blocklist.world_terms}
    all_blocked = set(blocklist.all_blocked_terms())

    assert "沈孤鸿" in char_names
    assert "陆青衣" in char_names
    assert any(t in all_blocked for t in ("青霜宗", "九霄阁", "天墟城", "玄冥诀"))
    # Must not falsely block generic stopwords
    assert "自己" not in all_blocked
    assert "声音" not in all_blocked
    assert len(world_terms) >= 2


def test_mature_stratified_sampler_covers_all_five_scenes() -> None:
    chapters = split_chapters(build_synthetic_novel_text())
    excerpts = sample_excerpts(
        chapters=chapters,
        era="mature",
        target_total_chars=8000,
        excerpt_chars=350,
    )
    assert len(excerpts) >= 5
    covered_scenes = {ex.scene_type for ex in excerpts}
    assert covered_scenes == set(SCENE_TYPES)

    # Mature-era weighting should heavily favor chapters >= 4 (middle/late)
    mature_ratio = sum(1 for ex in excerpts if ex.chapter_index >= 4) / len(excerpts)
    assert mature_ratio >= 0.7


def test_infer_scene_type_recognizes_dialogue_and_action() -> None:
    dialogue_text = "“你到底想怎样？”他冷声反问。“交出账本，否则谁也别想离开！”对方怒道。“笑话，你凭什么威胁我？”"
    action_text = "黑影骤然扑下。刀光劈落。他暴退拔剑格挡。火花炸开！拧身反手一记横斩，血花四溅。"
    assert infer_scene_type(dialogue_text) == "dialogue_conflict"
    assert infer_scene_type(action_text) == "action_combat"
