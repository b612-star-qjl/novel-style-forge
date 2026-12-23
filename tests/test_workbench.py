"""End-to-end tests for all 6 Web-Novel Creation Workbench modules (wiki, outline, edit, check, toolbox)."""

from __future__ import annotations

from pathlib import Path

from styleforge.cli import main as cli_main
from styleforge.editor_tools import (
    GENRE_PRESETS,
    build_cliffhanger_hooks_prompt,
    build_golden_three_prompt,
    build_scene_expand_prompt,
    build_selection_tool_prompt,
    clone_author_style,
)
from styleforge.outline import (
    VolumePlan,
    add_timeline_entry,
    add_tracked_hook,
    build_chapter_scene_plan_prompt,
    get_overdue_hooks,
    import_chapter_scene_plan,
    load_outline_tree,
    resolve_tracked_hook,
    save_outline_tree,
)
from styleforge.quality_gate import (
    check_chapter_consistency,
    check_pacing_and_mobile_readability,
    check_platform_compliance,
    format_full_check_markdown,
)
from styleforge.story_engine import init_story_project
from styleforge.wiki import (
    FactionCard,
    ItemCard,
    LocationCard,
    PowerSystemCard,
    WikiCharacterCard,
    build_state_diff_extraction_prompt,
    confirm_pending_updates,
    load_wiki_db,
    recall_relevant_wiki,
    save_wiki_db,
    stage_pending_updates_from_reply,
    upsert_character_card,
    upsert_faction_card,
    upsert_item_card,
    upsert_location_card,
)
from styleforge.workbench_utils import (
    clean_for_publish,
    export_publish_ready,
    generate_catchy_titles,
    generate_names,
    list_snapshots,
    pick_paragraph_variant,
    rollback_snapshot,
    save_paragraph_variants,
    save_snapshot,
)


def test_module1_wiki_pending_confirm_and_ondemand_recall(tmp_path: Path) -> None:
    ws = tmp_path / "ws_wiki"
    init_story_project(ws, title="凡人剑途", premise="散修持残符逆袭")

    db = load_wiki_db(ws)
    db.power_system = PowerSystemCard(
        system_name="灵气修真",
        tiers=["炼气", "筑基初期", "筑基中期", "金丹"],
        skills=[{"name": "青莲剑诀", "effect": "凝聚剑气三丈", "cost": "损耗三成灵力"}],
        currency_rates=["1上品灵石 = 100中品灵石 = 10000下品灵石"],
    )
    save_wiki_db(ws, db)

    upsert_character_card(
        ws,
        WikiCharacterCard(
            name="林渊",
            aliases=["林师兄"],
            appearance_tags=["眉间旧疤", "灰布短衫"],
            personality="极度谨慎",
            catchphrases=["先看底牌"],
            power_tier="筑基初期",
            core_desire="寻得筑基丹",
            current_stance="独行散修",
            life_status="存活",
            current_location="南疆黑市",
        ),
    )
    upsert_character_card(
        ws,
        WikiCharacterCard(name="张三", life_status="存活", relation_to_protagonist="路人"),
    )
    upsert_character_card(
        ws,
        WikiCharacterCard(name="路人甲", life_status="存活"),
    )
    upsert_item_card(
        ws,
        ItemCard(name="保命符", category="一次性符箓", effect="瞬移十里", cost="焚毁", owner="林渊", quantity=1),
    )
    upsert_faction_card(
        ws,
        FactionCard(name="青云盟", alignment="中立", leader="韩老祖", relations={"血煞宗": "死敌"}),
    )
    upsert_location_card(
        ws,
        LocationCard(name="南疆黑市", region="南疆", travel_times_hours={"北境雪原": 72.0}),
    )
    upsert_location_card(
        ws,
        LocationCard(name="北境雪原", region="北境", travel_times_hours={"南疆黑市": 72.0}),
    )

    # Stage dynamic state diff from Gemini reply -> author confirms 1-click!
    diff_prompt = build_state_diff_extraction_prompt(ws, 5, "林渊激活保命符逃生，强行突破到筑基中期，右手骨折，与张三结仇。")
    assert "保命符" in diff_prompt

    mock_diff_reply = """```json
    {
      "chapter_num": 5,
      "proposed_changes": [
        {
          "change_type": "character_update",
          "target": "林渊",
          "summary": "突破至筑基中期，右手骨折",
          "payload": {"power_tier": "筑基中期", "life_status": "受伤", "add_injuries": ["右手骨折"]}
        },
        {
          "change_type": "item_update",
          "target": "保命符",
          "summary": "消耗唯一一张保命符",
          "payload": {"quantity_delta": -1}
        },
        {
          "change_type": "character_update",
          "target": "张三",
          "summary": "与主角彻底结仇",
          "payload": {"relation_to_protagonist": "死仇"}
        }
      ]
    }
    ```"""
    staged = stage_pending_updates_from_reply(ws, 5, mock_diff_reply)
    assert len(staged) == 3

    res = confirm_pending_updates(ws)
    assert len(res["applied"]) == 3

    updated = load_wiki_db(ws)
    lin = next(c for c in updated.characters if c.name == "林渊")
    assert lin.power_tier == "筑基中期"
    assert "右手骨折" in lin.injuries
    fu = next(i for i in updated.items if i.name == "保命符")
    assert fu.quantity == 0 and fu.durability_status == "已消耗"

    # On-demand recall: mentioning alias "林师兄" & "南疆黑市" recalls ONLY 林渊/保命符/南疆黑市, NOT unrelated 路人甲/青云盟
    recalled = recall_relevant_wiki(ws, "本章林师兄在南疆黑市养伤。")
    assert "林渊" in recalled["matched_characters"]
    assert "路人甲" not in recalled["matched_characters"]
    assert "保命符" in recalled["matched_items"]
    assert "南疆黑市" in recalled["matched_locations"]
    assert "青云盟" not in recalled["matched_factions"]


def test_module2_three_tier_outline_hooks_and_timeline(tmp_path: Path) -> None:
    ws = tmp_path / "ws_outline"
    tree = load_outline_tree(ws)
    tree.title = "凡人剑途"
    tree.golden_finger = "因果推演盘"
    tree.dopamine_loop = "潜伏发育 -> 越阶反杀 -> 战利品反哺"
    tree.volumes.append(
        VolumePlan(volume_num=1, title="南疆潜龙", chapter_start=1, chapter_end=30, target_words=80000, arc_structure="初入黑市->夺符->立威")
    )
    save_outline_tree(ws, tree)

    prompt = build_chapter_scene_plan_prompt(6, "林渊带伤反杀追兵")
    assert "Scene" in prompt

    mock_scenes = """```json
    {
      "chapter_num": 6,
      "chapter_goal": "林渊带伤反杀追兵",
      "scenes": [
        {"scene_id": "S1", "title": "废庙潜伏", "location": "南疆黑市", "characters": ["林渊"], "core_conflict": "追兵逼近", "info_reveal": "发现张三密信", "target_words": 600},
        {"scene_id": "S2", "title": "左手设伏", "location": "南疆黑市", "characters": ["林渊", "张三"], "core_conflict": "绝境反杀", "info_reveal": "张三背后是青云盟", "target_words": 800}
      ]
    }
    ```"""
    cp = import_chapter_scene_plan(ws, 6, mock_scenes)
    assert len(cp.scenes) == 2

    h1 = add_tracked_hook(ws, planted_chapter=2, summary="残缺玉佩里的神秘声音", planned_payoff_chapter=10)
    h2 = add_tracked_hook(ws, planted_chapter=1, summary="黑市神秘买主身份", planned_payoff_chapter=20)
    assert len(get_overdue_hooks(ws, current_chapter=10)) == 2  # h1 reached payoff 10, h2 stale >= 8 chapters
    assert resolve_tracked_hook(ws, h1.hook_id, paid_off_chapter=10) is True
    assert len(get_overdue_hooks(ws, current_chapter=10)) == 1

    add_timeline_entry(ws, 6, "开篇第3天·子时", "南疆黑市", "废庙反杀")
    assert "开篇第3天·子时" in (ws / "story" / "outline_tree.md").read_text(encoding="utf-8")


def test_module3_and_4_editor_tools_genres_and_author_clone(tmp_path: Path) -> None:
    ws = tmp_path / "ws_edit"
    init_story_project(ws, title="极寒审计", premise="地下能源城暗账追踪")
    assert len(GENRE_PRESETS) == 8

    # 1-3 chapter fast author style clone
    sample1 = tmp_path / "author_ch1.txt"
    sample1.write_text(
        "灯灭了。\n“谁在门外？”他冷声问。\n没人答话。只有风刮过铁窗的声音。\n他索性熄了烟，摸向腰间的扳手。\n" * 6,
        encoding="utf-8",
    )
    pack = clone_author_style([sample1], ws, style_name="极简硬派作者风", genre_key="mystery")
    assert pack.target_metrics.avg_paragraph_len < 60
    assert (ws / "gems_bundle" / "00_GEM_INSTRUCTIONS.md").exists()

    # Scene expand with sliders
    from styleforge.outline import SceneNode

    snode = SceneNode("S1", "暗巷伏击", "七号井", ["陈默"], "截杀证人", "幕后黑手印记", 700)
    p_exp = build_scene_expand_prompt(ws, 1, snode, visual_level=5, dialogue_level=2, action_level=5, genre_key="mystery")
    assert "画面感 `5/5`" in p_exp and "动作描写密度 `5/5`" in p_exp

    # Golden three & cliffhangers & selection shortcuts
    p_g3 = build_golden_three_prompt("极寒审计", "暗账追踪", "数据直觉", genre_key="system", chapter_num=1)
    assert "系统流" in p_g3
    p_hk = build_cliffhanger_hooks_prompt("他掀开油布，里面躺着一份署着自己名字的死亡证明。")
    assert "钩子 A" in p_hk and "钩子 C" in p_hk

    assert "500 字" in build_selection_tool_prompt("expand", "两人打了一架，主角赢了。", target_words=500)
    assert "命运的齿轮开始转动" in build_selection_tool_prompt("de-ai", "他嘴角微微上扬，命运的齿轮开始转动。")
    assert "更嚣张" in build_selection_tool_prompt("amplify", "他冷冷看着对手。", emotion="arrogant")


def test_module5_consistency_pacing_and_compliance_gate(tmp_path: Path) -> None:
    ws = tmp_path / "ws_check"
    upsert_character_card(ws, WikiCharacterCard(name="林渊", life_status="受伤", injuries=["右手骨折"]))
    upsert_character_card(ws, WikiCharacterCard(name="王二", life_status="死亡"))
    upsert_item_card(ws, ItemCard(name="保命符", quantity=0, durability_status="已消耗", owner="林渊"))
    upsert_location_card(ws, LocationCard(name="南疆黑市", travel_times_hours={"北境雪原": 72.0}))
    upsert_location_card(ws, LocationCard(name="北境雪原", travel_times_hours={"南疆黑市": 72.0}))

    buggy_chapter = (
        "上午林渊还在南疆黑市，转眼就出现在北境雪原。\n"
        "林渊右手拔剑迎敌，同时祭出保命符护体。\n"
        "王二冷声道：“今天你走不掉。”\n"
        "反派当场被劈得脑浆迸裂，嘴里骂着傻逼。\n"
    )
    cons = check_chapter_consistency(ws, buggy_chapter)
    cats = {c.category for c in cons}
    assert "injury_conflict" in cats
    assert "dead_character" in cats
    assert "item_depleted" in cats
    assert "teleportation" in cats

    comp = check_platform_compliance(buggy_chapter, platform="fanqie")
    assert len(comp) >= 2

    # Dry stretch + brick mobile paragraph check
    flat_para = "今天天气平淡无奇，他慢慢沿着街道散步，观察着路边的树木、石砖与普通行人，思索着日常琐事，一路走过好几个路口都没有发生任何波澜。" * 10
    flat_chapter = "\n".join([flat_para] * 3)
    pacing = check_pacing_and_mobile_readability(flat_chapter, max_mobile_para_chars=140, dry_window_chars=900)
    assert len(pacing.long_mobile_paragraphs) == 3
    assert len(pacing.dry_stretches) >= 1

    md = format_full_check_markdown(cons, pacing, comp, platform="fanqie")
    assert "伤势冲突" in md and "合规替换建议" in md


def test_module6_toolbox_names_snapshots_and_publish_export(tmp_path: Path) -> None:
    ws = tmp_path / "ws_toolbox"

    assert len(generate_names("person", "xianxia", count=8, seed=42)) == 8
    assert len(generate_names("faction", "scifi", count=5, seed=42)) == 5
    assert len(generate_names("tiers", "historical")) >= 5
    assert len(generate_catchy_titles(12, "供暖暗账", "能源局")) == 6

    # Snapshots & rollback
    s1 = save_snapshot(ws, 1, "第一版正文内容。", note="初稿")
    s2 = save_snapshot(ws, 1, "第二版改坏了的内容。", note="误改")
    assert len(list_snapshots(ws, 1)) == 2
    ch_path = ws / "story" / "chapters" / "ch_001.md"
    ch_path.parent.mkdir(parents=True, exist_ok=True)
    ch_path.write_text("第二版改坏了的内容。", encoding="utf-8")
    rollback_snapshot(ws, 1, s1["snap_id"])
    assert ch_path.read_text(encoding="utf-8") == "第一版正文内容。"
    assert len(list_snapshots(ws, 1)) == 3  # auto-backup created before rollback!

    # 3-version paragraph comparison
    save_paragraph_variants(ws, 1, "opening", ["版本一开篇", "版本二开篇", "版本三开篇"])
    assert pick_paragraph_variant(ws, 1, "opening", "V2") == "版本二开篇"

    # Publish-ready exporter
    md_src = tmp_path / "ch01_raw.md"
    md_src.write_text(
        "# 第一章 寒潮\n\n> 摘要引用\n\n**陈默**推开门，走进*冷雾*里。\n\n---\n\n第二段正文。\n\n\n",
        encoding="utf-8",
    )
    pub_out = tmp_path / "ch01_publish.txt"
    res = export_publish_ready(md_src, pub_out)
    cleaned = pub_out.read_text(encoding="utf-8")
    assert "**" not in cleaned and "#" not in cleaned and "---" not in cleaned
    assert cleaned.startswith("\u3000\u3000第一章 寒潮")
    assert res["cjk_chars"] > 15

    # Smoke test CLI commands for toolbox & genres
    assert cli_main(["edit", "genres"]) == 0
    assert cli_main(["toolbox", "names", "--category", "faction", "--style", "xianxia", "--count", "5"]) == 0
    assert cli_main(["toolbox", "titles", "--chapter", "3", "--keyword", "血色账本"]) == 0
