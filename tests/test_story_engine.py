"""End-to-end tests for the Long-Form Story Serialization Engine (worldbuilding, character stances, branching, session rotation, 4-chapter senior editor audit)."""

from __future__ import annotations

from pathlib import Path

import pytest

from styleforge.cli import main as cli_main
from styleforge.importer import import_web_outputs
from styleforge.packager import pack_web_relay
from styleforge.story_engine import (
    build_session_handoff,
    commit_chapter,
    compose_story_chapter,
    get_story_status,
    import_branches,
    import_canon_update,
    import_characters,
    import_editor_audit,
    import_worldbuild,
    init_story_project,
    load_characters,
    pick_branch,
    prepare_branches,
    prepare_characters,
    prepare_editor_audit,
    prepare_worldbuild,
)
from tests.fixtures import (
    SIMULATED_MAP_REPLY_1,
    SIMULATED_MAP_REPLY_2,
    SIMULATED_REDUCE_BIBLE,
    build_synthetic_novel_text,
)

MOCK_WORLDBUILD_REPLY = """# 世界观圣经（World Bible）

## 1. 核心规则与代价体系
极寒纪元下，地下能源城「霜穹」依赖地热井配额维持生存。所有配额调拨必须经审计署与能源局双密钥签发，私自改账将触发全区断暖。

## 2. 核心势力
- 审计署：掌核查权，无武装。
- 能源局：掌供暖阀门，暗中倒卖配额。

# 长篇故事主线大纲（Main Outline）

## 第一阶段（第 1~4 章）
审计员陈默发现第七区配额黑洞，与副城主周岚展开试探与反试探，逐步逼近地下阀门密室真相。
"""

MOCK_CHARACTERS_REPLY = """```json
{
  "characters": [
    {
      "name": "陈默",
      "role": "主角",
      "faction": "审计署",
      "core_desire": "查清父亲当年冻死在第七区的配额挪用真相",
      "current_stance": "只信数字与原始凭证，不站任何派系",
      "speech_style": "短句陈述、习惯直接甩出具体数字逼问对方",
      "bottom_line": "绝不为政治妥协篡改审计底稿",
      "secrets_known": ["手握第七区三千吨热煤的原始过磅单"],
      "blindspots": ["不知道副城主周岚其实也在暗查能源局局长"],
      "relationships": {
        "周岚": "表面上下级，实际高度提防对方是黑洞幕后推手"
      },
      "current_status": "驻守审计署三楼档案室，左手旧冻伤",
      "bio_summary": "前能源工程师之子，性格冷硬克制。"
    },
    {
      "name": "周岚",
      "role": "核心对手/潜在盟友",
      "faction": "城主府",
      "core_desire": "在寒潮峰值前稳住霜穹城供电不崩盘，同时清剿能源局蛀虫",
      "current_stance": "大局优先，宁可先压下丑闻也不许引发全城恐慌",
      "speech_style": "语气克制、善用反问与官场冷幽默试探底线",
      "bottom_line": "绝不允许地下城爆发暴动",
      "secrets_known": ["能源局局长私藏了备用阀门密钥"],
      "blindspots": ["不知道陈默手里有原始过磅单复印件"],
      "relationships": {
        "陈默": "欣赏其专业，但忌惮他一根筋引爆舆论"
      },
      "current_status": "坐镇城主府东厅",
      "bio_summary": "铁腕务实的副城主，习惯把所有棋子握在手里。"
    }
  ]
}
```"""

MOCK_BRANCHES_CH1_REPLY = """```json
{
  "chapter_num": 1,
  "branches": [
    {
      "option_id": "A",
      "title": "正面摊牌：审计室深夜亮账",
      "core_conflict": "陈默直接把过磅单拍在周岚桌上要求立刻查封能源局",
      "stance_collision": "陈默坚持数字正义公开追责 vs 周岚为防暴动坚持内部压案",
      "active_characters": ["陈默", "周岚"],
      "recommended_scene": "dialogue_conflict",
      "chapter_beats": [
        "深夜暖气管异响，陈默核对完最后一张过磅单",
        "周岚不请自来，以例行巡查名义试探审计进度",
        "双方围绕三千吨热煤缺口展开冷峻交锋",
        "周岚给出48小时封口令，陈默暗中留下一份副本"
      ],
      "short_term_cost": "打草惊蛇，陈默被纳入城主府严密监视",
      "long_term_ripple": "周岚被迫加快清查能源局节奏"
    },
    {
      "option_id": "B",
      "title": "暗度陈仓：假交残账引蛇出洞",
      "core_conflict": "陈默故意上交一份删去关键页的报告，试探周岚是否知情",
      "stance_collision": "陈默以退为进钓鱼 vs 周岚一眼看破却将计就计",
      "active_characters": ["陈默", "周岚"],
      "recommended_scene": "psychology",
      "chapter_beats": [
        "陈默故意在报告中留出明显逻辑缺口",
        "周岚审阅时不动声色，反手派陈默去查第七区旧阀门",
        "陈默离开后发现信封封蜡被人动过"
      ],
      "short_term_cost": "主角主动踏入第七区险地",
      "long_term_ripple": "提前触发地下阀门密室暗线"
    },
    {
      "option_id": "C",
      "title": "意外变数：第七区突发断暖暴动",
      "core_conflict": "谈判尚未开始，第七区供暖管道突然爆裂",
      "stance_collision": "救人优先还是保证据优先的立场撕裂",
      "active_characters": ["陈默", "周岚"],
      "recommended_scene": "action_combat",
      "chapter_beats": [
        "警报拉响，管道蒸汽冲破隔离门",
        "陈默冒险冲进档案室抢救原始账册",
        "周岚带队封锁通道，两人在浓雾中正面撞上"
      ],
      "short_term_cost": "陈默旧伤复发，半数证据损毁",
      "long_term_ripple": "城内恐慌提前爆发，主线进入高压倒计时"
    }
  ]
}
```"""


def _prepare_style_workspace(tmp_path: Path) -> Path:
    novel_path = tmp_path / "source.txt"
    novel_path.write_text(build_synthetic_novel_text(), encoding="utf-8")
    ws = tmp_path / "ws_story"
    assert cli_main(["analyze", str(novel_path), "-o", str(ws)]) == 0
    pack_web_relay(ws, target="web", era="mature", style_name="冷峻风格", target_total_chars=5000, batch_chars=2500)
    (ws / "relay" / "map_outputs" / "map_output_01.md").write_text(SIMULATED_MAP_REPLY_1, encoding="utf-8")
    (ws / "relay" / "map_outputs" / "map_output_02.md").write_text(SIMULATED_MAP_REPLY_2, encoding="utf-8")
    (ws / "relay" / "reduce_output.md").write_text(SIMULATED_REDUCE_BIBLE, encoding="utf-8")
    import_web_outputs(ws)
    return ws


def test_full_story_serialization_lifecycle(tmp_path: Path) -> None:
    ws = _prepare_style_workspace(tmp_path)

    # 1. Init story project (rotate & audit every 4 chapters)
    cfg = init_story_project(
        ws,
        title="霜穹暗账",
        premise="极寒地下城审计员追查供暖配额黑洞",
        genre="冷峻悬疑/权谋",
        rotate_every=4,
        audit_every=4,
    )
    assert cfg.rotate_every == 4
    assert cfg.audit_every == 4

    # 2. Worldbuild & Main Outline
    wb_prompt = prepare_worldbuild(ws)
    assert "霜穹暗账" in wb_prompt.read_text(encoding="utf-8")
    assert "防串戏铁律" in wb_prompt.read_text(encoding="utf-8")
    wb_path, mo_path = import_worldbuild(ws, MOCK_WORLDBUILD_REPLY)
    assert "极寒纪元" in wb_path.read_text(encoding="utf-8")
    assert "第一阶段" in mo_path.read_text(encoding="utf-8")

    # 3. Character Biographies & Stance Matrix
    char_prompt = prepare_characters(ws, character_count=2)
    assert "blindspots" in char_prompt.read_text(encoding="utf-8")
    chars = import_characters(ws, MOCK_CHARACTERS_REPLY)
    assert len(chars) == 2
    assert (ws / "story" / "characters.md").exists()

    # 4. Pre-chapter Branch Generation & Mandatory User Selection Gate
    br_prompt = prepare_branches(ws, chapter_num=1, user_focus="强化开局账本悬念")
    assert "强化开局账本悬念" in br_prompt.read_text(encoding="utf-8")
    bset = import_branches(ws, chapter_num=1, reply_text=MOCK_BRANCHES_CH1_REPLY)
    assert len(bset.branches) == 3

    # Writing MUST block before user picks a branch!
    with pytest.raises(RuntimeError, match="尚未由你拍板挑选"):
        compose_story_chapter(ws, chapter_num=1)

    # User picks Branch B with custom hybrid tweak
    locked = pick_branch(ws, chapter_num=1, choice="B", custom_adjustment="结尾让周岚多问一句陈默父亲的名字。")
    assert locked.selected_option == "B"
    assert "陈默父亲的名字" in locked.locked_outline

    # Now compose chapter 1 -> verifies stance matrix, blindspots, locked outline & style RAG are ALL injected!
    composed = compose_story_chapter(ws, chapter_num=1, mode="single-pass")
    prompt_text = composed["prompt"]
    assert "陈默" in composed["active_cast"] and "周岚" in composed["active_cast"]
    assert "出场人物立场、说话腔调与信息差防火墙" in prompt_text
    assert "不知道副城主周岚其实也在暗查能源局局长" in prompt_text
    assert "假交残账引蛇出洞" in prompt_text
    assert "陈默父亲的名字" in prompt_text

    # 5. Commit Chapters 1 through 4 -> verifies canon updates, blindspot clearing, and 4-chapter alerts!
    for ch_num in range(1, 5):
        ch_text = f"第{ch_num}章正文。陈默在冷雾里核对第七区阀门压力表，周岚站在廊下冷眼旁观。"
        commit_res = commit_chapter(ws, chapter_num=ch_num, chapter_text=ch_text, title=f"暗账第{ch_num}节")
        assert commit_res["canon_prompt_path"].exists()

        canon_json = f"""```json
        {{
          "chapter_num": {ch_num},
          "title": "暗账第{ch_num}节",
          "timeline_marker": "第{ch_num}日夜",
          "summary": "第{ch_num}章推进了第七区调查。",
          "ending_hook": "第{ch_num}章末尾发现异常铅封。",
          "active_characters": ["陈默", "周岚"],
          "new_facts": [
            {{"category": "location", "fact": "第{ch_num}日陈默抵达了{ch_num}号阀门井"}}
          ],
          "new_hooks": [
            {{"hook_id": "H{ch_num:02d}-1", "description": "第{ch_num}章埋下的铅封编号线索"}}
          ],
          "paid_off_hook_ids": {('["H01-1"]' if ch_num == 3 else '[]')},
          "character_updates": [
            {{
              "name": "陈默",
              "current_status": "第{ch_num}日位于阀门井，左手冻伤加重",
              "newly_learned_secrets": {('["副城主周岚其实也在暗查能源局局长"]' if ch_num == 4 else '[]')}
            }}
          ]
        }}
        ```"""
        merged = import_canon_update(ws, chapter_num=ch_num, reply_text=canon_json)
        if ch_num < 4:
            assert merged["alerts"] == []
        else:
            # Right on chapter 4, BOTH 4-chapter Senior Editor Audit AND Fresh-Chat Rotation alerts MUST fire!
            assert len(merged["alerts"]) == 2
            assert any("资深编辑审校" in a for a in merged["alerts"])
            assert any("换新对话" in a for a in merged["alerts"])

    # Verify character blindspot was automatically cleared when Chen Mo learned the secret in Ch 4
    updated_chen = next(c for c in load_characters(ws) if c.name == "陈默")
    assert "副城主周岚其实也在暗查能源局局长" in updated_chen.secrets_known
    assert all("暗查能源局局长" not in b for b in updated_chen.blindspots)

    # 6. 4-Chapter Senior Editor Audit + Per-Chapter Surgical Fix Prompt Generation
    audit_prompt_path, start, end = prepare_editor_audit(ws)
    assert (start, end) == (1, 4)
    audit_prompt_text = audit_prompt_path.read_text(encoding="utf-8")
    assert "资深主编严苛审校" in audit_prompt_text
    assert "暗账第4节" in audit_prompt_text

    mock_audit_reply = """```json
    {
      "chapter_start": 1,
      "chapter_end": 4,
      "overall_assessment": "前四章节奏冷峻紧凑，但第3章存在1处信息差提前穿帮，第4章存在1处旧伤吃书。",
      "issues": [
        {
          "issue_id": "AUD-01",
          "severity": "critical",
          "category": "info_leak",
          "chapter_num": 3,
          "quote": "陈默嘲讽周岚暗查能源局局长。",
          "conflict_explanation": "陈默直到第4章才得知周岚暗查能源局局长，第3章属于认知盲区穿帮。",
          "fix_plan": "将该句改为陈默单纯质疑周岚为何迟迟不封能源局的账。"
        },
        {
          "issue_id": "AUD-02",
          "severity": "major",
          "category": "continuity_retcon",
          "chapter_num": 4,
          "quote": "陈默左手轻松拧开了锈死阀门。",
          "conflict_explanation": "人物小传与第4章账本均注明陈默左手冻伤加重，单手拧开锈死阀门吃书。",
          "fix_plan": "改为陈默右手借铁管杠杆撬动阀门，左手护在胸前避免受力。"
        }
      ],
      "canon_corrections": ["补充记录第3章铅封编号为07-B"]
    }
    ```"""
    audit_res = import_editor_audit(ws, mock_audit_reply)
    assert len(audit_res["report"].issues) == 2
    assert audit_res["report_md_path"].exists()
    assert 3 in audit_res["fix_prompts"] and 4 in audit_res["fix_prompts"]
    assert "AUD-01" in audit_res["fix_prompts"][3].read_text(encoding="utf-8")
    assert "AUD-02" in audit_res["fix_prompts"][4].read_text(encoding="utf-8")

    # 7. Fresh-Chat Handoff Package (rotates conversation cleanly for Ch 5..8)
    handoff_path = build_session_handoff(ws, from_chapter=5)
    assert handoff_path.exists()
    handoff_text = handoff_path.read_text(encoding="utf-8")
    assert "新对话防吃书交接包" in handoff_text
    assert "第 5 章" in handoff_text
    assert "上一章末尾原文衔接" in handoff_text

    # After audit + handoff, both overdue alerts should be cleared!
    status = get_story_status(ws)
    assert status["committed_chapters"] == 4
    assert status["last_audited_chapter"] == 4
    assert status["last_rotated_after_chapter"] == 4
    assert status["alerts"] == []
