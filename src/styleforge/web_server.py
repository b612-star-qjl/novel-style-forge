"""Zero-dependency local HTTP server powering the Scrivener-like StyleForge Web Studio."""

from __future__ import annotations

import json
import mimetypes
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from styleforge.editor_tools import (
    GENRE_PRESETS,
    build_cliffhanger_hooks_prompt,
    build_golden_three_prompt,
    build_scene_expand_prompt,
    build_selection_tool_prompt,
)
from styleforge.evaluator import evaluate_text
from styleforge.exporter import export_gems_bundle
from styleforge.importer import load_asset_pack
from styleforge.models import (
    EntityBlocklist,
    ExemplarPair,
    StyleAssetPack,
    StylometryMetrics,
)
from styleforge.outline import (
    ChapterScenePlan,
    SceneNode,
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
from styleforge.prompts import build_gem_instructions, build_revision_prompt
from styleforge.quality_gate import (
    check_chapter_consistency,
    check_pacing_and_mobile_readability,
    check_platform_compliance,
)
from styleforge.story_engine import (
    build_session_handoff,
    commit_chapter,
    compose_story_chapter,
    get_story_status,
    import_branches,
    import_canon_update,
    import_editor_audit,
    init_story_project,
    load_branch_set,
    load_canon_ledger,
    load_characters,
    pick_branch,
    prepare_branches,
    prepare_editor_audit,
    save_characters,
)
from styleforge.story_models import CharacterProfile, PlotBranch
from styleforge.wiki import (
    FactionCard,
    ItemCard,
    LocationCard,
    PowerSystemCard,
    WikiCharacterCard,
    build_state_diff_extraction_prompt,
    confirm_pending_updates,
    load_pending_updates,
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
    generate_catchy_titles,
    generate_names,
    list_snapshots,
    pick_paragraph_variant,
    rollback_snapshot,
    save_paragraph_variants,
    save_snapshot,
)

STATIC_DIR = Path(__file__).parent / "web_static"


def seed_demo_workspace(workspace: Path) -> None:
    """Populate a rich, realistic demo workspace if the workspace has no story yet."""
    story_proj = workspace / "story" / "project.json"
    if story_proj.exists():
        return

    init_story_project(
        workspace,
        title="霜穹暗账",
        premise="极寒纪元下，地下能源城「霜穹」的审计员陈默查出一笔三千吨热煤暗账，卷入城主府与能源局的生死博弈。",
        genre="悬疑推理/权谋",
        target_chapters=40,
        rotate_every=4,
        audit_every=4,
    )

    # Seed a sample StyleAssetPack if absent so evaluator & compose work out of the box
    assets_pack = workspace / "assets" / "style_asset_pack.json"
    if not assets_pack.exists():
        from styleforge.importer import save_asset_pack

        demo_metrics = StylometryMetrics(
            total_chars=2000000,
            cjk_chars=1820000,
            paragraph_count=36400,
            sentence_count=118000,
            avg_sentence_len=15.4,
            median_sentence_len=13.0,
            std_sentence_len=8.2,
            short_sentence_ratio=0.38,
            long_sentence_ratio=0.06,
            avg_clause_len=7.4,
            avg_paragraph_len=50.0,
            single_sentence_para_ratio=0.34,
            dialogue_ratio=0.38,
            avg_dialogue_len=11.5,
            exclamation_per_1k=2.8,
            question_per_1k=3.6,
            ellipsis_per_1k=1.2,
            dash_per_1k=0.8,
            top_sentence_starters=[("他却", 1840), ("屋里", 920), ("风声", 710)],
            top_function_markers=[("却", 4200), ("索性", 1120), ("罢了", 980), ("顿了顿", 860)],
            top_four_char_idioms=[("默不作声", 210), ("不动声色", 195)],
            ai_cliche_baseline_per_10k={
                "一丝不易察觉/闪过一丝": 0.1,
                "空气仿佛凝固/时间静止": 0.0,
                "嘴角勾起一抹/微微上扬": 0.1,
                "命运的齿轮开始转动": 0.0,
                "深吸一口气": 0.2,
            },
        )
        demo_pack = StyleAssetPack(
            style_name="冷峻短句悬疑文风（示例）",
            source_novel_title="原著参考样本（已脱敏）",
            target_era="mature",
            style_bible_markdown=(
                "# 《冷峻短句悬疑文风》文风圣经\n\n"
                "## 一、叙述视角与留白\n"
                "- 贴近有限第三人称，用物理动作、温度与声响替代抽象心理形容词。\n\n"
                "## 二、句法与手机端呼吸节奏\n"
                "- 句均 15.4 字，逗号分句 7.4 字，段均 ~50 字，冲突爆发时连用 ≤8 字短句断拍。\n\n"
                "## 三、去 AI 味红线\n"
                "- 严禁「闪过一丝不易察觉」「空气仿佛凝固」「嘴角微微上扬」「命运的齿轮开始转动」。\n"
            ),
            target_metrics=demo_metrics,
            exemplars=[
                ExemplarPair(
                    id="EX-001",
                    scene_type="dialogue_conflict",
                    tension="high",
                    plain_skeleton="两人在昏暗的屋里围绕一份失踪的账册对质，对方威胁主角不要多管闲事，主角冷淡反击并亮出底线。",
                    original_passage="茶早就凉了。他没碰。\n“底稿呢？”对面的人抬眼。\n“烧了。”\n屋里静了一瞬。窗外铁皮被风刮得咔哒作响。\n“你最好想清楚后果。”\n“想清楚了。”他合上文件夹，“条件你开，底线我划。”",
                    craft_notes="开篇六字冷场定调；台词砍掉所有寒暄；僵持瞬间用窗外铁皮声响替代“空气凝固”。",
                    source_chapter="示例范文1",
                    tags=["冷峻对话", "谈判压迫"],
                ),
                ExemplarPair(
                    id="EX-002",
                    scene_type="action_combat",
                    tension="high",
                    plain_skeleton="暗巷里有人突然袭击主角，主角侧身避开并用工具反击，逼退袭击者后发现对方逃入浓雾。",
                    original_passage="风骤然停了。铁门轻响。\n黑影扑出！短棍砸落。\n他偏头半寸。铁管擦着耳廓砸进砖墙，碎渣飞溅。\n反手一拧。扳手撞在对方腕骨上，闷响一声。\n那人闷哼暴退，翻过矮墙，转瞬被白雾吞没。",
                    craft_notes="连续主谓极简短句切拍，高动词密度、零废形容词，落点给到具体物理声响。",
                    source_chapter="示例范文2",
                    tags=["短句动作", "凌厉打斗"],
                ),
            ],
            entity_blocklist=EntityBlocklist(
                character_names=[("沈孤鸿", 420), ("陆青衣", 310), ("顾长老", 185)],
                world_terms=[("青霜宗", 290), ("九霄阁", 210), ("天墟城", 175), ("玄冥诀", 140)],
                extraction_method="demo",
            ),
            anti_ai_rules=["用声响/小动作代替空气凝固与眼神闪过一丝。"],
        )
        save_asset_pack(workspace, demo_pack)
        export_gems_bundle(workspace)

    # Seed World Bible & Main Outline
    sdir = workspace / "story"
    (sdir / "world_bible.md").write_text(
        "# 世界观圣经：霜穹地下城\n\n"
        "- **核心硬规则**：全城 12 个供暖区依赖地热主井配额，任何跨区热煤调拨必须有审计署与能源局双密钥签发。\n"
        "- **地理距离**：主城核心区至第七工业区乘轨车需 3 小时；至北境冻土哨站需 72 小时（严禁同日往返闪现）。\n",
        encoding="utf-8",
    )
    (sdir / "main_outline.md").write_text(
        "# 长篇主线大纲\n\n"
        "第一卷《霜降暗账》（第 1~12 章）：陈默从三千吨热煤缺口入手，与副城主周岚试探交锋，逐步逼近第七区私阀门真相。\n",
        encoding="utf-8",
    )

    # Seed Wiki DB (Characters, Power System, Items, Factions, Locations)
    db = load_wiki_db(workspace)
    db.power_system = PowerSystemCard(
        system_name="能源配额与职级权限",
        tiers=["见习核查员", "三级审计员", "首席审计官", "署长", "副城主", "城主议会"],
        skills=[{"name": "原始过磅核验术", "effect": "穿透式比对三联单与热能表误差", "cost": "易触发能源局内网警报"}],
        currency_rates=["1 标准热票 = 10 公斤标准煤 = 100 信用点"],
    )
    db.characters = [
        WikiCharacterCard(
            name="陈默",
            aliases=["陈审计", "老陈之子"],
            appearance_tags=["旧灰呢大衣", "左手冻伤护腕"],
            personality="冷硬克制、死磕数字",
            catchphrases=["账本不会撒谎"],
            power_tier="三级审计员",
            core_desire="查清父亲三年前冻死第七区的配额黑洞真相",
            current_stance="只认原始凭证，不站城主府也不站能源局",
            speech_style="短句直给，习惯直接报出精确吨数和时间戳逼问对方",
            relation_to_protagonist="主角本人",
            life_status="受伤",
            injuries=["右手骨折"],
            current_location="第七工业区",
            secrets_known=["私藏三千吨热煤原始过磅单复印件"],
            blindspots=["不知道副城主周岚也在暗中清查能源局局长"],
        ),
        WikiCharacterCard(
            name="周岚",
            aliases=["周副城主"],
            appearance_tags=["深青制服", "金丝眼镜"],
            personality="铁腕务实、城府极深",
            catchphrases=["先稳住盘子"],
            power_tier="副城主",
            core_desire="在寒潮峰值前稳住全城供暖秩序并清剿蛀虫",
            current_stance="大局维稳优先，宁可内部压案也不许引发暴动",
            speech_style="语调平缓，惯用反问句试探对方底牌",
            relation_to_protagonist="亦敌亦友的顶头博弈对手",
            life_status="存活",
            current_location="城主府东厅",
            secrets_known=["能源局局长私留了备用主阀门密钥"],
            blindspots=["不知道陈默已经拿到了原始过磅单复印件"],
        ),
        WikiCharacterCard(
            name="赵阔",
            aliases=["赵科长"],
            appearance_tags=["油亮背头", "铜怀表"],
            personality="圆滑狠辣、贪婪护短",
            catchphrases=["按规矩办"],
            power_tier="能源局调度科长",
            core_desire="掩盖倒卖热煤配额的账目缺口",
            current_stance="死保能源局派系利益，必要时灭口",
            speech_style="先笑脸打太极，触及底线瞬间翻脸威胁",
            relation_to_protagonist="直接死敌",
            life_status="存活",
            current_location="第七工业区",
            secrets_known=["三千吨热煤被暗中转卖给了黑市温室"],
            blindspots=["以为原始过磅单已在三年前烧毁"],
        ),
    ]
    db.items = [
        ItemCard(name="三联原始过磅单", category="核心物证", effect="直接证明三千吨热煤去向", cost="暴露即遭灭口", owner="陈默", quantity=1, durability_status="完好"),
        ItemCard(name="应急热能信号弹", category="一次性装备", effect="强光致盲并呼叫巡逻队", cost="用完即毁", owner="陈默", quantity=0, durability_status="已消耗"),
    ]
    db.factions = [
        FactionCard(name="审计署", alignment="中立秩序", leader="顾署长", headquarters="主城三号楼", resources="全城账目调阅权", relations={"能源局": "暗中角力"}),
        FactionCard(name="能源局", alignment="利益既得派", leader="沈局（虚构）", headquarters="地热主井", resources="供暖阀门控制权", relations={"城主府": "貌合神离"}),
    ]
    db.locations = [
        LocationCard(name="第七工业区", region="下层矿道", description="老旧供暖管道密布，寒雾终年不散", travel_times_hours={"城主府东厅": 3.0, "北境冻土哨站": 72.0}),
        LocationCard(name="北境冻土哨站", region="地表外围", description="零下六十度极寒前哨", travel_times_hours={"第七工业区": 72.0}),
        LocationCard(name="城主府东厅", region="核心上城", description="恒温议政核心区", travel_times_hours={"第七工业区": 3.0}),
    ]
    save_wiki_db(workspace, db)

    # Sync Story CharacterProfiles
    save_characters(
        workspace,
        [
            CharacterProfile(
                name=c.name,
                role=c.relation_to_protagonist,
                faction="霜穹城",
                core_desire=c.core_desire,
                current_stance=c.current_stance,
                speech_style=c.speech_style,
                bottom_line="绝不背弃自身核心利益",
                secrets_known=list(c.secrets_known),
                blindspots=list(c.blindspots),
                current_status=f"{c.life_status}@{c.current_location}",
                bio_summary=c.personality,
            )
            for c in db.characters
        ],
    )

    # Seed 3-tier outline + hooks + timeline
    tree = load_outline_tree(workspace)
    tree.title = "霜穹暗账"
    tree.golden_finger = "穿透式数据直觉 + 原始三联单暗账线索"
    tree.dopamine_loop = "发现账目异常 → 立场交锋亮实锤 → 撕开一层势力黑幕"
    tree.main_goal = "彻查第七区断暖黑洞，重构霜穹城配额秩序"
    tree.total_target_words = 600000
    tree.volumes = [
        VolumePlan(
            volume_num=1,
            title="霜降暗账",
            chapter_start=1,
            chapter_end=12,
            target_words=120000,
            arc_structure="起：发现三千吨缺口 → 承：与周岚试探交锋 → 转：第七区暗巷遇袭 → 合：密室阀门真相曝光",
            volume_summary="陈默已锁定第七工业区三千吨热煤失踪线索，右手在追查中受伤，正准备与周岚正面摊牌。",
        )
    ]
    tree.chapter_plans = [
        ChapterScenePlan(
            chapter_num=1,
            chapter_goal="档案室深夜对质，确立陈默与周岚的双强博弈格局",
            scenes=[
                SceneNode("S1", "冷夜核账", "审计署档案室", ["陈默"], "暖气管异响中锁定最后一张缺口过磅单", "三千吨热煤签发人栏被刻意涂改", 600),
                SceneNode("S2", "不速之客", "审计署档案室", ["陈默", "周岚"], "周岚深夜突击巡查试探陈默底牌", "周岚明面压案、暗中试探陈默是否握有原件", 900),
                SceneNode("S3", "门外脚步", "走廊暗处", ["陈默", "赵阔"], "赵阔派人盯梢被陈默识破，章尾埋下暗杀危机", "能源局已察觉档案室异动", 600),
            ],
        )
    ]
    save_outline_tree(workspace, tree)
    add_tracked_hook(workspace, planted_chapter=1, summary="过磅单背面一道不属于审计署的暗红色印泥残痕", planned_payoff_chapter=6)
    add_tracked_hook(workspace, planted_chapter=1, summary="三年前第七区断暖夜值班表被撕掉的第三页", planned_payoff_chapter=4)
    add_timeline_entry(workspace, 1, "寒潮预警第1天·23:15", "审计署档案室", "陈默锁定三千吨缺口并与周岚深夜对质")

    # Seed Chapter 1 draft + branches + 1 pending state update for live UI demonstration
    ch1_text = (
        "茶早就凉了。陈默没碰。\n\n"
        "桌灯昏黄，把三张泛黄的过磅单照得发白。暖气管在墙角咔哒响了一声，热气却断断续续。\n\n"
        "“三千一百二十吨。”陈默抬眼，左手压住纸角，“上月第七工业区的账，对不上。”\n\n"
        "周岚站在桌对面，没坐。她摘下眼镜擦了擦镜片。\n\n"
        "“陈审计，”她声音很平，“明天寒潮峰值就到。现在把账捅出去，第七区会不会连夜炸锅？”\n\n"
        "“账本不会撒谎。”陈默把纸推过去半寸，“缺的煤去了哪，冻死的人找谁算？”\n\n"
        "屋里静了一瞬。走廊尽头传来铁门合拢的闷响。\n\n"
        "周岚重新戴上眼镜，看了他两秒：“四十八小时。把底稿锁进保险柜，不要让赵阔知道你碰过这批单子。”\n"
    )
    commit_chapter(workspace, chapter_num=1, chapter_text=ch1_text, title="霜降暗账")
    save_snapshot(workspace, 1, ch1_text, note="初始示例定稿")

    # Seed pre-chapter 3 branches for Chapter 2 so the Branch Picker is immediately interactive!
    demo_branches_json = json.dumps(
        {
            "chapter_num": 2,
            "branches": [
                {
                    "option_id": "A",
                    "title": "正面施压：带着副本直闯第七区调度室",
                    "core_conflict": "陈默不按周岚的封口令行事，直接亮出复印件逼赵阔当场露馅",
                    "stance_collision": "陈默以数字正义正面掀桌 vs 赵阔恼羞成怒动用能源局私卫",
                    "active_characters": ["陈默", "赵阔"],
                    "recommended_scene": "dialogue_conflict",
                    "chapter_beats": [
                        "清晨七点，陈默单人推开第七区调度室铁门",
                        "当众念出三笔幽灵煤车编号，赵阔脸色骤变",
                        "赵阔反咬陈默伪造单据并下令封锁楼层",
                        "陈默亮出留给周岚的定时公开备份逼停围堵",
                    ],
                    "short_term_cost": "彻底与能源局撕破脸，陈默成为明面靶子",
                    "long_term_ripple": "倒逼周岚提前表态站队，加速第一卷冲突爆发",
                },
                {
                    "option_id": "B",
                    "title": "暗度陈仓：假交残账引赵阔半夜动阀门",
                    "core_conflict": "陈默顺从周岚封口令，却故意在副本里留错一个编号钓鱼",
                    "stance_collision": "陈默冷眼设局 vs 周岚将计就计借刀试探",
                    "active_characters": ["陈默", "周岚", "赵阔"],
                    "recommended_scene": "psychology",
                    "chapter_beats": [
                        "陈默上交故意漏掉一页的审计简报给周岚",
                        "当夜第七区旧煤道果然出现搬运黑影",
                        "陈默左手持手电摸入暗道，发现被转移的不是煤而是旧值班表",
                    ],
                    "short_term_cost": "主角孤身深入第七区险境，随时面临灭口",
                    "long_term_ripple": "提前挖出三年前父亲遇难夜的关键物证",
                },
                {
                    "option_id": "C",
                    "title": "突发危机：第七区供暖主阀凌晨骤停",
                    "core_conflict": "还没等陈默查账，第七区三号管道突发爆裂引发恐慌",
                    "stance_collision": "救命优先还是抢救档案的极限抉择",
                    "active_characters": ["陈默", "周岚", "赵阔"],
                    "recommended_scene": "action_combat",
                    "chapter_beats": [
                        "凌晨三点全区低温警报刺耳响起，蒸汽冲塌隔断",
                        "陈默冒着冻伤冲入失压阀井核对压力表读数",
                        "发现阀门系人为从内部反锁，暗处有人拔刀逼近",
                    ],
                    "short_term_cost": "第七区出现人员冻伤，全城紧张升级",
                    "long_term_ripple": "把查账悬疑升级为全城生存倒计时",
                },
            ],
        },
        ensure_ascii=False,
    )
    import_branches(workspace, 2, f"```json\n{demo_branches_json}\n```")

    # Seed 2 pending dynamic state changes so the Confirmation Queue badge is live!
    stage_pending_updates_from_reply(
        workspace,
        1,
        """```json
        {
          "chapter_num": 1,
          "proposed_changes": [
            {
              "change_type": "character_update",
              "target": "周岚",
              "summary": "向陈默下达48小时封口令，双方进入暗中博弈期",
              "payload": {"current_stance": "48小时内压住暗账风声，同时监视陈默与赵阔"}
            },
            {
              "change_type": "fact_add",
              "target": "世界事实",
              "summary": "确认第七工业区上月热煤缺口精确为 3120 吨",
              "payload": {"category": "rule", "fact": "第七工业区上月热煤账目缺口精确为3120吨"}
            }
          ]
        }
        ```""",
    )


class StyleForgeWebApp:
    """Stateful API controller bound to a StyleForge workspace directory."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

    def _chapter_file(self, ch_num: int) -> Path:
        return self.workspace / "story" / "chapters" / f"ch_{ch_num:03d}.md"

    def _list_chapter_numbers(self) -> list[int]:
        nums: set[int] = set()
        ch_dir = self.workspace / "story" / "chapters"
        if ch_dir.exists():
            for p in ch_dir.glob("ch_*.md"):
                m = re.fullmatch(r"ch_(\d+)\.md", p.name)
                if m:
                    nums.add(int(m.group(1)))
        tree = load_outline_tree(self.workspace)
        for cp in tree.chapter_plans:
            nums.add(cp.chapter_num)
        bdir = self.workspace / "story" / "branches"
        if bdir.exists():
            for p in bdir.glob("ch_*_branches.json"):
                m = re.fullmatch(r"ch_(\d+)_branches\.json", p.name)
                if m:
                    nums.add(int(m.group(1)))
        return sorted(nums) if nums else [1]

    def get_bootstrap(self) -> dict[str, Any]:
        """Return full initial workspace state for the 3-pane Scrivener studio."""
        status: dict[str, Any] = {}
        try:
            status = get_story_status(self.workspace)
        except FileNotFoundError:
            status = {
                "title": self.workspace.name,
                "genre": "未初始化",
                "committed_chapters": 0,
                "target_chapters": 40,
                "alerts": [],
            }

        pack_info: dict[str, Any] | None = None
        try:
            pack = load_asset_pack(self.workspace)
            pack_info = {
                "style_name": pack.style_name,
                "source_novel_title": pack.source_novel_title,
                "target_era": pack.target_era,
                "exemplar_count": len(pack.exemplars),
                "blocked_count": len(pack.entity_blocklist.all_blocked_terms()),
                "target_metrics": pack.target_metrics.to_dict(),
                "style_bible_markdown": pack.style_bible_markdown,
                "gem_instructions": build_gem_instructions(pack),
            }
        except FileNotFoundError:
            pass

        tree = load_outline_tree(self.workspace)
        db = load_wiki_db(self.workspace)
        ledger = load_canon_ledger(self.workspace)
        pending = [p.to_dict() for p in load_pending_updates(self.workspace) if p.status == "pending"]

        ch_nums = self._list_chapter_numbers()
        rec_map = {c.chapter_num: c for c in ledger.chapters}
        chapters_meta: list[dict[str, Any]] = []
        for n in ch_nums:
            ch_path = self._chapter_file(n)
            exists = ch_path.exists()
            text = ch_path.read_text(encoding="utf-8") if exists else ""
            branch_status = "none"
            selected_opt = ""
            try:
                bset = load_branch_set(self.workspace, n)
                branch_status = "locked" if bset.selected_option else "pending"
                selected_opt = bset.selected_option
            except FileNotFoundError:
                pass
            chapters_meta.append(
                {
                    "chapter_num": n,
                    "title": rec_map[n].title if n in rec_map else f"第{n}章",
                    "word_count": len(re.findall(r"[\u4e00-\u9fff]", text)),
                    "has_text": bool(text.strip()),
                    "branch_status": branch_status,
                    "selected_branch": selected_opt,
                }
            )

        current_max = max(ch_nums) if ch_nums else 1
        overdue_ids = [h.hook_id for h in get_overdue_hooks(self.workspace, current_chapter=current_max)]

        return {
            "workspace": str(self.workspace),
            "status": status,
            "style_pack": pack_info,
            "outline_tree": tree.to_dict(),
            "overdue_hook_ids": overdue_ids,
            "wiki_db": db.to_dict(),
            "canon_ledger": ledger.to_dict(),
            "pending_updates": pending,
            "chapters": chapters_meta,
            "genres": [
                {
                    "key": gp.key,
                    "name_zh": gp.name_zh,
                    "pacing_rules": gp.pacing_rules,
                    "recommended_para_chars": list(gp.recommended_para_chars),
                }
                for gp in GENRE_PRESETS.values()
            ],
        }

    def get_chapter(self, ch_num: int) -> dict[str, Any]:
        ch_path = self._chapter_file(ch_num)
        text = ch_path.read_text(encoding="utf-8") if ch_path.exists() else ""
        ledger = load_canon_ledger(self.workspace)
        rec = next((c for c in ledger.chapters if c.chapter_num == ch_num), None)
        title = rec.title if rec else f"第{ch_num}章"

        branch_data = None
        try:
            branch_data = load_branch_set(self.workspace, ch_num).to_dict()
        except FileNotFoundError:
            pass

        tree = load_outline_tree(self.workspace)
        scene_plan = next((c.to_dict() for c in tree.chapter_plans if c.chapter_num == ch_num), None)
        snaps = list_snapshots(self.workspace, ch_num)

        # Load paragraph variants if any
        vdir = self.workspace / "story" / "snapshots" / f"ch_{ch_num:03d}" / "variants"
        variants: list[dict[str, Any]] = []
        if vdir.exists():
            for vf in sorted(vdir.glob("*.json")):
                variants.append(json.loads(vf.read_text(encoding="utf-8")))

        # Run on-demand wiki recall against current text + locked branch outline
        probe = text + "\n" + (branch_data["locked_outline"] if branch_data else "")
        recalled = recall_relevant_wiki(self.workspace, probe or title, recent_chapters=3)

        return {
            "chapter_num": ch_num,
            "title": title,
            "text": text,
            "branch_set": branch_data,
            "scene_plan": scene_plan,
            "snapshots": snaps,
            "variants": variants,
            "recalled": recalled,
        }

    def save_chapter(self, ch_num: int, title: str, text: str, create_snapshot: bool = False) -> dict[str, Any]:
        res = commit_chapter(self.workspace, chapter_num=ch_num, chapter_text=text, title=title)
        snap = None
        if create_snapshot:
            snap = save_snapshot(self.workspace, ch_num, text, note=f"手动保存快照 · {title}")
        probe = text
        recalled = recall_relevant_wiki(self.workspace, probe, recent_chapters=3)
        return {
            "saved": True,
            "chapter_path": str(res["chapter_path"]),
            "canon_prompt": res["canon_prompt_path"].read_text(encoding="utf-8"),
            "state_diff_prompt": build_state_diff_extraction_prompt(self.workspace, ch_num, text),
            "snapshot": snap,
            "recalled": recalled,
        }

    def handle_post(self, route: str, body: dict[str, Any]) -> dict[str, Any]:
        # Chapter save
        m_ch = re.fullmatch(r"/api/chapters/(\d+)", route)
        if m_ch:
            return self.save_chapter(
                ch_num=int(m_ch.group(1)),
                title=str(body.get("title", "")),
                text=str(body.get("text", "")),
                create_snapshot=bool(body.get("snapshot", False)),
            )

        # Branch picker & generation/import
        if route == "/api/branches/prepare":
            ch_num = int(body["chapter_num"])
            p = prepare_branches(self.workspace, ch_num, user_focus=str(body.get("focus", "")))
            return {"prompt": p.read_text(encoding="utf-8"), "path": str(p)}

        if route == "/api/branches/import":
            ch_num = int(body["chapter_num"])
            bset = import_branches(self.workspace, ch_num, str(body.get("reply_text", "")))
            return {"branch_set": bset.to_dict()}

        if route == "/api/branches/pick":
            ch_num = int(body["chapter_num"])
            bset = pick_branch(
                self.workspace,
                chapter_num=ch_num,
                choice=str(body["choice"]),
                custom_adjustment=str(body.get("custom_adjustment", "")),
            )
            return {"branch_set": bset.to_dict()}

        # Compose writing prompt (Two-Pass / Single-Pass with Stance Matrix + Style RAG)
        if route == "/api/compose":
            ch_num = int(body.get("chapter_num", 1))
            composed = compose_story_chapter(
                workspace=self.workspace,
                chapter_num=ch_num,
                mode=str(body.get("mode", "two-pass")),
                stage=str(body.get("stage", "auto")),
                draft=str(body.get("draft", "")),
                outline_override=str(body.get("outline", "")),
                cast_names=body.get("cast_names") or None,
                scene_type=body.get("scene_type") or None,
                target_words=int(body.get("target_words", 2200)),
            )
            return {
                "stage": composed["stage"],
                "scene_type": composed["scene_type"],
                "active_cast": composed["active_cast"],
                "retrieved_exemplars": composed["retrieved_exemplars"],
                "prompt": composed["prompt"],
                "alerts": composed["alerts"],
            }

        # Scene expand with sliders
        if route == "/api/edit/scene-expand":
            ch_num = int(body["chapter_num"])
            scene_id = str(body["scene_id"])
            tree = load_outline_tree(self.workspace)
            cp = next((c for c in tree.chapter_plans if c.chapter_num == ch_num), None)
            if not cp:
                raise ValueError(f"第 {ch_num} 章尚未拆解场景细纲")
            scene = next((s for s in cp.scenes if s.scene_id.upper() == scene_id.upper()), None)
            if not scene:
                raise ValueError(f"未找到场景 {scene_id}")
            prompt = build_scene_expand_prompt(
                self.workspace,
                chapter_num=ch_num,
                scene=scene,
                visual_level=int(body.get("visual", 3)),
                dialogue_level=int(body.get("dialogue", 3)),
                action_level=int(body.get("action", 3)),
                genre_key=body.get("genre") or None,
                previous_scene_tail=str(body.get("prev_tail", "")),
            )
            return {"prompt": prompt, "scene": scene.to_dict()}

        # Selection shortcuts: expand / de-ai / amplify
        if route == "/api/edit/shortcut":
            prompt = build_selection_tool_prompt(
                action=str(body["action"]),
                selected_text=str(body["text"]),
                target_words=int(body.get("words", 500)),
                emotion=str(body.get("emotion", "hype")),
                style_hint=str(body.get("style_hint", "")),
            )
            return {"prompt": prompt}

        if route == "/api/edit/golden-three":
            status = get_story_status(self.workspace)
            tree = load_outline_tree(self.workspace)
            prompt = build_golden_three_prompt(
                title=status["title"],
                premise=str(body.get("premise") or tree.main_goal or status["title"]),
                golden_finger=str(body.get("golden_finger") or tree.golden_finger or "核心金手指"),
                genre_key=str(body.get("genre", "mystery")),
                chapter_num=int(body.get("chapter_num", 1)),
            )
            return {"prompt": prompt}

        if route == "/api/edit/hooks":
            prompt = build_cliffhanger_hooks_prompt(
                chapter_text=str(body.get("text", "")),
                next_chapter_hint=str(body.get("next_hint", "")),
            )
            return {"prompt": prompt}

        # Wiki CRUD & Pending State Confirmation Queue
        if route == "/api/wiki/character":
            db = upsert_character_card(self.workspace, WikiCharacterCard.from_dict(body))
            return {"wiki_db": db.to_dict()}

        if route == "/api/wiki/item":
            db = upsert_item_card(self.workspace, ItemCard.from_dict(body))
            return {"wiki_db": db.to_dict()}

        if route == "/api/wiki/faction":
            db = upsert_faction_card(self.workspace, FactionCard.from_dict(body))
            return {"wiki_db": db.to_dict()}

        if route == "/api/wiki/location":
            db = upsert_location_card(self.workspace, LocationCard.from_dict(body))
            return {"wiki_db": db.to_dict()}

        if route == "/api/wiki/stage-diff":
            staged = stage_pending_updates_from_reply(
                self.workspace, int(body["chapter_num"]), str(body["reply_text"])
            )
            return {"staged": [s.to_dict() for s in staged]}

        if route == "/api/wiki/confirm":
            res = confirm_pending_updates(
                self.workspace,
                accept_ids=body.get("accept_ids"),
                reject_ids=body.get("reject_ids"),
            )
            return {
                **res,
                "wiki_db": load_wiki_db(self.workspace).to_dict(),
                "pending_updates": [
                    p.to_dict() for p in load_pending_updates(self.workspace) if p.status == "pending"
                ],
            }

        if route == "/api/wiki/recall":
            return recall_relevant_wiki(
                self.workspace,
                query_text=str(body.get("query", "")),
                recent_chapters=int(body.get("recent", 3)),
            )

        # Outline scenes, hooks, timeline
        if route == "/api/outline/scenes/prepare":
            ch_num = int(body["chapter_num"])
            goal = str(body["goal"])
            recalled = recall_relevant_wiki(self.workspace, goal, recent_chapters=3)
            prompt = build_chapter_scene_plan_prompt(ch_num, goal, recalled["context_markdown"], int(body.get("scenes", 4)))
            return {"prompt": prompt}

        if route == "/api/outline/scenes/import":
            cp = import_chapter_scene_plan(self.workspace, int(body["chapter_num"]), str(body["reply_text"]))
            return {"scene_plan": cp.to_dict(), "outline_tree": load_outline_tree(self.workspace).to_dict()}

        if route == "/api/outline/hook/add":
            h = add_tracked_hook(
                self.workspace,
                planted_chapter=int(body["planted_chapter"]),
                summary=str(body["summary"]),
                planned_payoff_chapter=int(body["planned_payoff_chapter"]) if body.get("planned_payoff_chapter") else None,
            )
            return {"hook": h.to_dict(), "outline_tree": load_outline_tree(self.workspace).to_dict()}

        if route == "/api/outline/hook/resolve":
            ok = resolve_tracked_hook(self.workspace, str(body["hook_id"]), int(body["paid_off_chapter"]))
            return {"resolved": ok, "outline_tree": load_outline_tree(self.workspace).to_dict()}

        if route == "/api/outline/timeline/add":
            e = add_timeline_entry(
                self.workspace,
                chapter_num=int(body["chapter_num"]),
                in_story_time=str(body["in_story_time"]),
                location=str(body["location"]),
                key_event=str(body["key_event"]),
            )
            return {"entry": e.to_dict(), "outline_tree": load_outline_tree(self.workspace).to_dict()}

        # Unified Preflight Check (Consistency + Mobile Pacing/Dry Stretch + Compliance + Style Evaluator)
        if route == "/api/check":
            text = str(body.get("text", ""))
            platform = str(body.get("platform", "general"))
            cons = check_chapter_consistency(self.workspace, text)
            pacing = check_pacing_and_mobile_readability(text)
            custom_rules = self.workspace / "story" / "custom_sensitive_words.json"
            comp = check_platform_compliance(text, platform=platform, custom_rules_path=custom_rules)

            style_eval = None
            rev_prompt = ""
            try:
                pack = load_asset_pack(self.workspace)
                rep = evaluate_text(text, pack=pack)
                style_eval = rep.to_dict()
                rev_prompt = build_revision_prompt(text, rep, pack)
            except FileNotFoundError:
                pass

            return {
                "consistency": [c.to_dict() for c in cons],
                "pacing": pacing.to_dict(),
                "compliance": [c.to_dict() for c in comp],
                "style_eval": style_eval,
                "revision_prompt": rev_prompt,
            }

        # Session Handoff & 4-Chapter Senior Editor Audit
        if route == "/api/story/handoff":
            p = build_session_handoff(self.workspace, from_chapter=body.get("from_chapter"))
            return {"path": str(p), "handoff_markdown": p.read_text(encoding="utf-8")}

        if route == "/api/story/audit/prepare":
            p, start, end = prepare_editor_audit(
                self.workspace,
                chapter_start=body.get("start"),
                chapter_end=body.get("end"),
            )
            return {"path": str(p), "start": start, "end": end, "prompt": p.read_text(encoding="utf-8")}

        if route == "/api/story/audit/import":
            res = import_editor_audit(self.workspace, str(body["reply_text"]))
            return {
                "report": res["report"].to_dict(),
                "report_md": res["report_md_path"].read_text(encoding="utf-8"),
                "fix_prompts": {str(k): v.read_text(encoding="utf-8") for k, v in res["fix_prompts"].items()},
            }

        if route == "/api/story/canon/import":
            res = import_canon_update(self.workspace, int(body["chapter_num"]), str(body["reply_text"]))
            return {
                "record": res["record"].to_dict(),
                "updated_characters": res["updated_characters"],
                "alerts": res["alerts"],
            }

        # Toolbox: names, titles, snapshots, paragraph 3-variants, publish export
        if route == "/api/toolbox/names":
            return {
                "items": generate_names(
                    category=str(body.get("category", "person")),
                    style=str(body.get("style", "xianxia")),
                    count=int(body.get("count", 10)),
                )
            }

        if route == "/api/toolbox/titles":
            return {
                "titles": generate_catchy_titles(
                    chapter_num=int(body.get("chapter_num", 1)),
                    keyword=str(body.get("keyword", "暗局")),
                    conflict=str(body.get("conflict", "")),
                )
            }

        if route == "/api/toolbox/snapshot/rollback":
            ch_num = int(body["chapter_num"])
            restored = rollback_snapshot(self.workspace, ch_num, str(body["snap_id"]))
            return {
                "text": restored.read_text(encoding="utf-8"),
                "snapshots": list_snapshots(self.workspace, ch_num),
            }

        if route == "/api/toolbox/variants/save":
            ch_num = int(body["chapter_num"])
            slot = str(body.get("slot", "selection"))
            variants = [str(v) for v in body.get("variants", []) if str(v).strip()]
            save_paragraph_variants(self.workspace, ch_num, slot, variants)
            return {"saved": True, "slot": slot, "count": len(variants)}

        if route == "/api/toolbox/variants/pick":
            picked_text = pick_paragraph_variant(
                self.workspace, int(body["chapter_num"]), str(body["slot"]), str(body["version"])
            )
            return {"text": picked_text}

        if route == "/api/toolbox/publish":
            cleaned, stats = clean_for_publish(
                str(body.get("text", "")),
                indent=bool(body.get("indent", True)),
                blank_line_between_paras=bool(body.get("blank_line", True)),
            )
            return {"formatted_text": cleaned, "stats": stats}

        raise KeyError(f"未知 API 路径：{route}")


def create_server(workspace: Path, host: str = "127.0.0.1", port: int = 8765, demo: bool = False) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for StyleForge Studio."""
    if demo:
        seed_demo_workspace(workspace)
    app = StyleForgeWebApp(workspace)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep server stdout clean
            return

        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _serve_static(self, rel_path: str) -> None:
            safe = rel_path.lstrip("/") or "index.html"
            if ".." in safe:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            target = STATIC_DIR / safe
            if not target.exists() or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(target))
            raw = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            route = parsed.path
            try:
                if route == "/api/bootstrap":
                    self._send_json(app.get_bootstrap())
                    return
                m_ch = re.fullmatch(r"/api/chapters/(\d+)", route)
                if m_ch:
                    self._send_json(app.get_chapter(int(m_ch.group(1))))
                    return
                if route == "/api/health":
                    self._send_json({"ok": True, "workspace": str(app.workspace)})
                    return
                if route == "/favicon.ico":
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                    return
                self._serve_static(route)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            route = parsed.path
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8")) if raw_body.strip() else {}
                result = app.handle_post(route, body)
                self._send_json(result)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    return ThreadingHTTPServer((host, port), Handler)
