"""End-to-end tests for the Zero-API Gemini Web / AI Studio relay workflow."""

from __future__ import annotations

from pathlib import Path

from styleforge.cli import main as cli_main
from styleforge.composer import compose_writing_prompt
from styleforge.evaluator import evaluate_text, format_evaluation_markdown
from styleforge.exporter import export_gems_bundle
from styleforge.importer import build_reduce_bundle, import_web_outputs
from styleforge.packager import pack_web_relay
from styleforge.prompts import build_revision_prompt
from tests.fixtures import (
    SIMULATED_MAP_REPLY_1,
    SIMULATED_MAP_REPLY_2,
    SIMULATED_REDUCE_BIBLE,
    build_synthetic_novel_text,
)


def _setup_imported_workspace(tmp_path: Path) -> Path:
    novel_path = tmp_path / "source_novel.txt"
    novel_path.write_text(build_synthetic_novel_text(), encoding="utf-8")
    ws = tmp_path / "ws"

    assert cli_main(["analyze", str(novel_path), "-o", str(ws)]) == 0
    manifest_web = pack_web_relay(ws, target="web", era="mature", style_name="冷峻短句测试文风", target_total_chars=6000, batch_chars=2500)
    assert manifest_web["batch_count"] >= 2
    assert (ws / "relay" / "WORKFLOW_GUIDE.md").exists()

    # Also verify aistudio preset works cleanly
    manifest_ai = pack_web_relay(ws, target="aistudio", era="mature", style_name="冷峻短句测试文风", target_total_chars=6000, batch_chars=55000)
    assert manifest_ai["batch_count"] == 1

    # Simulate user saving Gemini Web Map replies (including trailing comma resilience)
    map_out_dir = ws / "relay" / "map_outputs"
    (map_out_dir / "map_output_01.md").write_text(SIMULATED_MAP_REPLY_1, encoding="utf-8")
    (map_out_dir / "map_output_02.md").write_text(SIMULATED_MAP_REPLY_2, encoding="utf-8")

    # Step 2: build-reduce aggregates observations + local stylometry
    reduce_ready = build_reduce_bundle(ws)
    assert reduce_ready.exists()
    reduce_content = reduce_ready.read_text(encoding="utf-8")
    assert "成熟期核心节奏锚点" in reduce_content
    assert "灯花爆开" in reduce_content

    # Simulate user saving Gemini Web Reduce reply
    (ws / "relay" / "reduce_output.md").write_text(SIMULATED_REDUCE_BIBLE, encoding="utf-8")

    pack = import_web_outputs(ws)
    assert pack.style_name == "冷峻短句测试文风"
    assert len(pack.exemplars) == 4
    return ws


def test_full_zero_api_relay_and_gems_export(tmp_path: Path) -> None:
    ws = _setup_imported_workspace(tmp_path)

    # Export Gemini Gems 5-file bundle
    exported = export_gems_bundle(ws)
    for key in ("instructions", "style_bible", "few_shot_dialogue_action", "few_shot_psychology_atmosphere", "anti_bleed_guard", "upload_guide"):
        assert exported[key].exists()
        assert exported[key].stat().st_size > 100

    inst_text = exported["instructions"].read_text(encoding="utf-8")
    assert "01_style_bible.md" in inst_text
    assert "零串戏原则" in inst_text
    assert "人物立场与信息差防火墙" in inst_text

    # Compose two-pass Stage 1 -> Stage 2 & single-pass with offline scene RAG
    outline = "极寒地下城审计员陈默在档案室与副城主周岚围绕供暖配额暗账展开激烈对质。"
    s1 = compose_writing_prompt(ws, mode="two-pass", outline=outline, scene_type="dialogue_conflict")
    assert s1["stage"] == "stage1"
    assert "平铺直叙剧情草稿" in s1["prompt"]

    plain_draft = "陈默把缺口清单放在桌上。周岚质问他数据来源。陈默表示核对过三遍，双方针锋相对。"
    s2 = compose_writing_prompt(ws, mode="two-pass", draft=plain_draft, scene_type="dialogue_conflict", top_k=2)
    assert s2["stage"] == "stage2"
    assert s2["retrieved_exemplars"][0]["scene_type"] == "dialogue_conflict"
    assert "平淡白开水骨架" in s2["prompt"]

    sp = compose_writing_prompt(ws, mode="single-pass", outline=outline, scene_type="action_combat", top_k=2)
    assert sp["stage"] == "single-pass"
    assert sp["retrieved_exemplars"][0]["scene_type"] == "action_combat"


def test_offline_evaluator_scores_clean_vs_leaked_vs_ai_slop(tmp_path: Path) -> None:
    ws = _setup_imported_workspace(tmp_path)
    from styleforge.importer import load_asset_pack

    pack = load_asset_pack(ws)

    # 1. High-fidelity new-story sample matching terse mature style, zero IP leaks, zero AI clichés
    good_text = (
        "茶杯早凉。陈默没碰。\n"
        "“缺口三千吨。”他抬眼。\n"
        "“谁给你的胆子？”周岚按住桌角，“能源局的账，轮不到你翻！”\n"
        "“账本自己会说话。”陈默嗤笑，“你问问调度室，煤车去了哪。”\n"
        "屋里静了一瞬。暖气管发出咔哒轻响。\n"
        "“你在威胁我？”周岚反问。\n"
        "“核账罢了。”陈默起身，“签字，或者公开。”\n"
        "风刮过通风口。廊灯忽明忽暗。他没回头，推门走进冷雾里。\n"
    )
    rep_good = evaluate_text(good_text, pack, threshold=75.0)
    assert rep_good.entity_leaks == []
    assert rep_good.ai_cliches == []
    assert rep_good.anti_bleed_score == 25.0
    assert rep_good.anti_ai_score == 25.0
    assert rep_good.overall_score >= 75.0
    assert rep_good.passed is True

    # 2. Leaked source-novel IP sample (must fail hard gate!)
    leaked_text = good_text + "\n陈默想起青霜宗的旧事，决定去找沈孤鸿借用玄冥诀查案。\n"
    rep_leak = evaluate_text(leaked_text, pack, threshold=75.0)
    assert len(rep_leak.entity_leaks) >= 2
    assert rep_leak.anti_bleed_score < 25.0
    assert rep_leak.passed is False

    # 3. Heavy AI-slop sample (must trigger anti-AI penalties and revision prompt!)
    slop_text = (
        "陈默眼神中闪过一丝不易察觉的冷意，空气仿佛在这一瞬间彻底凝固了。\n"
        "他深吸了一口气，嘴角微微勾起一抹冷笑，心中掀起了惊涛骇浪，一时间五味杂陈。\n"
        "总而言之，不可否认的是，周岚眼神变得深邃，声音不大却字字如刀，不由得让人不寒而栗。\n"
    )
    rep_slop = evaluate_text(slop_text, pack, threshold=75.0)
    assert len(rep_slop.ai_cliches) >= 4
    assert rep_slop.anti_ai_score < 15.0
    assert rep_slop.passed is False

    eval_md = format_evaluation_markdown(rep_slop, pack)
    rev_prompt = build_revision_prompt(slop_text, rep_slop, pack)
    assert "去 AI 味" in eval_md
    assert "外科手术式精修" in rev_prompt
    assert "空气仿佛凝固" in rev_prompt
