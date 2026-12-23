"""Module 3 & 4: Interactive Scene Expander, Golden-Three & Cliffhanger Templates, Selection Shortcuts, 8 Genre Presets, and 1-3 Chapter Author Style Cloning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from styleforge.entities import extract_entity_blocklist
from styleforge.exporter import export_gems_bundle
from styleforge.importer import load_asset_pack, save_asset_pack
from styleforge.ingest import load_novel
from styleforge.models import EntityBlocklist, ExemplarPair, StyleAssetPack
from styleforge.outline import SceneNode, get_volume_summary_for_chapter
from styleforge.stylometry import analyze_text
from styleforge.wiki import recall_relevant_wiki


@dataclass(frozen=True)
class GenrePreset:
    """Built-in web-novel genre pacing template and trope guide."""

    key: str
    name_zh: str
    recommended_para_chars: tuple[int, int]
    recommended_dialogue_pct: tuple[int, int]
    pacing_rules: str
    golden_three_template: str
    trope_toolbox: list[str]


GENRE_PRESETS: dict[str, GenrePreset] = {
    "xuanhuan": GenrePreset(
        key="xuanhuan",
        name_zh="玄幻修仙",
        recommended_para_chars=(35, 85),
        recommended_dialogue_pct=(30, 50),
        pacing_rules="强调境界压制与越阶反杀的具象反馈；每 2~3 章必有小收获/小打脸，每卷必有大秘境或大比高潮。",
        golden_three_template="第1章立困境+亮金手指异常；第2章小试牛刀拿到第一桶金并立敌；第3章正面破局亮出底牌并抛出更大地图悬念。",
        trope_toolbox=["退婚/废柴翻身", "秘境夺宝", "拍卖会截胡", "宗门大比越阶", "老爷爷/古器鉴定"],
    ),
    "urban": GenrePreset(
        key="urban",
        name_zh="都市现实/商战",
        recommended_para_chars=(28, 70),
        recommended_dialogue_pct=(40, 60),
        pacing_rules="信息密度高、贴近现实细节与行业黑话；对话锋利有潜台词，手机阅读段落短促明快。",
        golden_three_template="第1章职场/生活窒息困局+契机降临；第2章用信息差/能力完成首次翻盘；第3章切入更高圈层并留下对手反扑钩子。",
        trope_toolbox=["信息差降维打击", "饭局/会议桌交锋", "扮猪吃虎", "资本博弈", "人情世故反杀"],
    ),
    "mystery": GenrePreset(
        key="mystery",
        name_zh="悬疑推理/权谋",
        recommended_para_chars=(35, 95),
        recommended_dialogue_pct=(28, 48),
        pacing_rules="严控信息差与草蛇灰线；每章必须推进至少一条硬线索或推翻一个旧假设，章尾留强钩子。",
        golden_three_template="第1章反常死局/诡异物证开篇；第2章初查发现所有目击者都在说谎；第3章关键证人出事或新证指向主角自己。",
        trope_toolbox=["密室/时间差诡计", "全员各怀鬼胎", "红鲱鱼误导", "旧案重现", "信息不对称对质"],
    ),
    "romance": GenrePreset(
        key="romance",
        name_zh="言情情感拉扯",
        recommended_para_chars=(30, 75),
        recommended_dialogue_pct=(38, 58),
        pacing_rules="重点写情绪推拉、克制下的心动微动作与立场反差；避开工业糖精，强化宿命感与误解博弈。",
        golden_three_template="第1章极具张力的初遇/重逢名场面；第2章被迫绑定利益或共处空间；第3章试探交锋中流露隐藏真心与隐秘隔阂。",
        trope_toolbox=["先婚后爱/契约绑定", "破镜重圆", "双强立场拉扯", "暗恋成真", "雨夜/病中脆弱时刻"],
    ),
    "light_novel": GenrePreset(
        key="light_novel",
        name_zh="轻小说/二次元",
        recommended_para_chars=(22, 55),
        recommended_dialogue_pct=(45, 68),
        pacing_rules="强对话驱动、吐槽明快、角色萌点与反差感鲜明；单句成段高频，镜头感接近动画分镜。",
        golden_three_template="第1章吐槽式日常被超常事件打破；第2章核心女主/搭档登场并立住反差人设；第3章确立荒诞又热血的共同目标。",
        trope_toolbox=["反差萌吐槽", "社团/学园异能日常", "误解系神展开", "战力与常识错位"],
    ),
    "system": GenrePreset(
        key="system",
        name_zh="系统流",
        recommended_para_chars=(28, 65),
        recommended_dialogue_pct=(35, 55),
        pacing_rules="面板反馈直观爽快，任务—行动—结算—奖励闭环紧凑；严防数值通胀导致前期奖励迅速贬值。",
        golden_three_template="第1章绝境绑定系统+给出极具诱惑的新手任务；第2章卡规则漏洞完成超额评级；第3章首次兑现奖励打脸反派并解锁隐藏模块。",
        trope_toolbox=["新手大礼包暴击", "卡系统BUG", "隐藏任务", "数值面板具象化", "模拟人生推演"],
    ),
    "invincible": GenrePreset(
        key="invincible",
        name_zh="无敌流",
        recommended_para_chars=(30, 70),
        recommended_dialogue_pct=(38, 58),
        pacing_rules="核心爽点不在主角打不打得过，而在「他人视角震撼+信息差脑补+举重若轻的降维碾压」。",
        golden_three_template="第1章通过旁观者/强敌视角侧面烘托主角深不可测；第2章反派不长眼挑衅；第3章主角轻描淡写一招破局，震碎全场世界观。",
        trope_toolbox=["迪化脑补流", "隐世大佬出山", "随手一指破绝阵", "路人/高层视角震惊"],
    ),
    "infinite": GenrePreset(
        key="infinite",
        name_zh="无限流/副本生存",
        recommended_para_chars=(30, 80),
        recommended_dialogue_pct=(32, 52),
        pacing_rules="副本规则清晰且可被智斗反杀；压迫感与倒计时贯穿始终，队友猜忌与合作并存。",
        golden_three_template="第1章强制拉入规则怪谈/死亡副本+当场死一名炮灰立威；第2章主角敏锐察觉规则漏洞；第3章利用规则反杀首波危机并抢占先机。",
        trope_toolbox=["规则怪谈破局", "阵营狼人杀", "隐藏支线通关", "积分兑换博弈", "副本Boss反制"],
    ),
}


EMOTION_AMPLIFY_GUIDES: dict[str, tuple[str, str]] = {
    "arrogant": ("更嚣张/极致打脸", "强化上位者俯视感、漫不经心的轻蔑停顿、旁观者倒吸冷气与反派由狂转惊的表情裂变，台词短促带刺。"),
    "oppressive": ("更压抑/窒息悬疑", "压低光线与声响，拉长沉默停顿，用冰冷物象、呼吸沉重和话中有话的潜台词制造山雨欲来的压迫感。"),
    "funny": ("更搞笑/反差吐槽", "强化预期违背、一本正经胡说八道的冷幽默与人物内心OS吐槽，把严肃场面和滑稽细节并置。"),
    "hype": ("更燃/热血沸腾", "加快短句排拍，强化绝境不退的信念宣言、物理冲击感（风声/震颤/火花）与情绪层层拔高的爆发落点。"),
}


def list_genre_presets() -> list[GenrePreset]:
    return list(GENRE_PRESETS.values())


def clone_author_style(
    sample_paths: list[Path],
    workspace: Path,
    style_name: str = "作者自克隆文风",
    genre_key: str | None = None,
) -> StyleAssetPack:
    """Fast 1-3 chapter author style cloner: extracts rhythm, mobile-paragraph habits, and lexicon in 1 second (zero API)."""
    texts: list[str] = []
    all_chapters = []
    for p in sample_paths:
        _, chs, _ = load_novel(p)
        all_chapters.extend(chs)
        texts.extend(ch.text for ch in chs)

    combined = "\n\n".join(texts).strip()
    if not combined:
        raise ValueError("提供的样章文件没有有效中文正文。")

    blocklist = extract_entity_blocklist(all_chapters) if all_chapters else EntityBlocklist()
    metrics = analyze_text(combined, exclude_terms=set(blocklist.all_blocked_terms()))

    mobile_hint = (
        "当前段落均长非常适合手机端阅读（清爽短段）。"
        if metrics.avg_paragraph_len <= 85
        else "样章段落偏长，创作手机网文时建议在动作换气处更勤切段（控制在 35~80 字/段）。"
    )
    genre_note = ""
    if genre_key and genre_key in GENRE_PRESETS:
        gp = GENRE_PRESETS[genre_key]
        genre_note = f"\n## 流派节奏耦合（{gp.name_zh}）\n- {gp.pacing_rules}\n"

    markers = "、".join(w for w, _ in metrics.top_function_markers[:12]) or "简洁自然"
    starters = "、".join(w for w, _ in metrics.top_sentence_starters[:10]) or "多样"

    bible = f"""# 《{style_name}》作者样章快速克隆文风卡（1~3章极速提取）

## 一、作者节奏与手机排版指纹
- **句均字数**：{metrics.avg_sentence_len:.1f} 字（逗号分句均长 {metrics.avg_clause_len:.1f} 字）
- **短句占比（≤10字）**：{metrics.short_sentence_ratio * 100:.1f}% | **长句占比（≥35字）**：{metrics.long_sentence_ratio * 100:.1f}%
- **段落均字数**：{metrics.avg_paragraph_len:.1f} 字（单句成段占比 {metrics.single_sentence_para_ratio * 100:.1f}%）→ {mobile_hint}
- **对话占比**：{metrics.dialogue_ratio * 100:.1f}%（平均单句台词 {metrics.avg_dialogue_len:.1f} 字）
- **标点密度（每千字）**：感叹号 {metrics.exclamation_per_1k:.1f} / 问号 {metrics.question_per_1k:.1f} / 省略号 {metrics.ellipsis_per_1k:.1f} / 破折号 {metrics.dash_per_1k:.1f}

## 二、用词偏好
- **高频功能词/连接词**：{markers}
- **常见叙述起句词**：{starters}
{genre_note}
## 三、去 AI 味红线
- 严格保留作者本人的口语感与切段习惯，严禁混入“嘴角微微上扬”“眼神中闪过一丝不易察觉”“空气仿佛凝固”“命运的齿轮开始转动”等常见大模型套话。
"""

    # Extract up to 3 clean untouched sample passages from the author's own chapters as exemplars
    exemplars: list[ExemplarPair] = []
    for idx, txt in enumerate(texts[:3], start=1):
        snippet = txt[:450].strip()
        if len(snippet) >= 40:
            exemplars.append(
                ExemplarPair(
                    id=f"CLONE-{idx:02d}",
                    scene_type="pacing_transition",
                    tension="medium",
                    plain_skeleton="（作者亲写样章基准：请直接对齐下方原稿的句长切换、段落呼吸感与口语化表达质感）",
                    original_passage=snippet,
                    craft_notes=f"句均约 {metrics.avg_sentence_len:.1f} 字，段均约 {metrics.avg_paragraph_len:.1f} 字，严格贴合该作者本人笔调。",
                    source_chapter=f"作者样章{idx}",
                    tags=["作者样章克隆"],
                )
            )

    pack = StyleAssetPack(
        style_name=style_name,
        source_novel_title="作者样章克隆",
        target_era="author_sample",
        style_bible_markdown=bible,
        target_metrics=metrics,
        exemplars=exemplars,
        entity_blocklist=blocklist,
        map_observations=[f"基于 {len(sample_paths)} 份作者样章极速克隆提取。"],
        anti_ai_rules=["剔除所有大模型高频翻译腔和套话，保持作者原生态句长与手机端换行节奏。"],
    )
    save_asset_pack(workspace, pack)
    export_gems_bundle(workspace)
    return pack


def build_scene_expand_prompt(
    workspace: Path,
    chapter_num: int,
    scene: SceneNode,
    visual_level: int = 3,
    dialogue_level: int = 3,
    action_level: int = 3,
    genre_key: str | None = None,
    previous_scene_tail: str = "",
) -> str:
    """Build a controllable scene-by-scene expansion prompt with visual/dialogue/action sliders + on-demand Wiki recall."""
    query = f"{scene.title} {scene.location} {' '.join(scene.characters)} {scene.core_conflict} {scene.info_reveal}"
    vol_sum = get_volume_summary_for_chapter(workspace, chapter_num)
    recalled = recall_relevant_wiki(workspace, query_text=query, recent_chapters=3, volume_summary=vol_sum)

    style_block = ""
    try:
        pack = load_asset_pack(workspace)
        m = pack.target_metrics
        style_block = (
            f"## 文风锚点（「{pack.style_name}」）\n"
            f"- 句均 `{m.avg_sentence_len:.1f}` 字 | 分句 `{m.avg_clause_len:.1f}` 字 | 段均 `{m.avg_paragraph_len:.1f}` 字（适合手机端短段阅读）\n"
        )
    except FileNotFoundError:
        pass

    genre_block = ""
    if genre_key and genre_key in GENRE_PRESETS:
        gp = GENRE_PRESETS[genre_key]
        genre_block = f"## 流派节奏预设（{gp.name_zh}）\n- {gp.pacing_rules}\n"

    tail_block = (
        f"## 紧接上一场景结尾（无缝衔接）\n```text\n{previous_scene_tail.strip()[-400:]}\n```\n"
        if previous_scene_tail.strip()
        else ""
    )

    return f"""# 分场景精控扩写：第 {chapter_num} 章 · [{scene.scene_id}] {scene.title}

请将下方单个场景细纲扩写为约 **{scene.target_words} 字**的高质感网文正文。

## 场景规格与可控参数滑块（1=极克制，5=拉满）
- **地点**：{scene.location}
- **出场人物**：{'、'.join(scene.characters)}（每句台词必须严格遵守下方角色卡的立场、口头禅与认知盲区！）
- **核心冲突**：{scene.core_conflict}
- **信息揭露点**：{scene.info_reveal}
- **可控调节**：画面感 `{visual_level}/5` | 对话比例 `{dialogue_level}/5` | 动作描写密度 `{action_level}/5`
- **手机端阅读优化**：自然段尽量控制在 30~85 字之间，禁止出现超过 140 字的密密麻麻大砖块段。
- **零 AI 味铁律**：禁止“嘴角微微上扬”“眼神中闪过一丝不易察觉”“空气仿佛凝固”“命运的齿轮开始转动”。

{style_block}{genre_block}
{recalled['context_markdown']}

{tail_block}
请直接输出本场景扩写正文：
"""


def build_golden_three_prompt(
    title: str,
    premise: str,
    golden_finger: str,
    genre_key: str = "xuanhuan",
    chapter_num: int = 1,
) -> str:
    """Golden Three Chapters (黄金三章) guided opening prompt."""
    gp = GENRE_PRESETS.get(genre_key, GENRE_PRESETS["xuanhuan"])
    return f"""# 黄金三章开篇引导：第 {chapter_num} 章（流派：{gp.name_zh}）

- **书名**：《{title}》
- **核心创意**：{premise}
- **金手指 / 核心卖点**：{golden_finger}
- **黄金三章节奏模板**：{gp.golden_three_template}
- **可用流派套路参考**：{'、'.join(gp.trope_toolbox)}

## 第 {chapter_num} 章硬性指标
1. **前 300 字必须切入具体困境或强反差场景**，严禁大段百科式背景灌输！
2. **立刻立住主角鲜明性格与利益底线**，让读者 1 分钟内代入主角诉求。
3. **手机端爽快短段排版**（段均 {gp.recommended_para_chars[0]}~{gp.recommended_para_chars[1]} 字，对话占比 {gp.recommended_dialogue_pct[0]}%~{gp.recommended_dialogue_pct[1]}%）。
4. 章末必须留下强悬念或爽点引爆前夕的断章钩子！

请输出第 {chapter_num} 章正文（约 2200 字）：
"""


def build_cliffhanger_hooks_prompt(chapter_text: str, next_chapter_hint: str = "") -> str:
    """Generate 3 distinct chapter-ending cliffhanger hooks (章末卡点/断章备选)."""
    hint = f"\n- **下一章预定走向提示**：{next_chapter_hint}" if next_chapter_hint.strip() else ""
    return f"""# 任务：章末卡点（断章钩子 Hook）生成 3 版备选

请阅读下方章节末尾内容，为本章结尾设计 **3 个风格不同、能瞬间勾住读者点“下一章”的断章钩子**（每版 80~150 字，可直接无缝替换或接在章尾）：
- **钩子 A（危机爆发/刀悬头顶型）**：突发变故或强敌现身，卡在动作将落未落的一瞬。
- **钩子 B（信息反转/细思极恐型）**：一句轻描淡写的台词或一个小物证，瞬间颠覆前文认知。
- **钩子 C（爽点蓄满/即将打脸型）**：反派嚣张到顶点时主角亮出底牌的第一帧，把爽感留给下一章开头引爆。
{hint}
---

## 本章结尾原文
{chapter_text.strip()[-1200:]}
"""


def build_selection_tool_prompt(
    action: str,
    selected_text: str,
    target_words: int = 500,
    emotion: str = "hype",
    style_hint: str = "",
) -> str:
    """Web-novel selection shortcuts: `expand` (扩写), `de-ai` (去AI味润色), `amplify` (情绪放大)."""
    style_line = f"\n- **文风约束**：{style_hint}" if style_hint.strip() else ""

    if action == "expand":
        return f"""# 划词快捷指令：网文高画面感扩写（目标约 {target_words} 字）

请将下方简略梗概/段落扩写为约 **{target_words} 字**的生动网文正文：
- 补足**具体动作招式往来、环境物理反馈（灰尘/声响/光影）、对手微表情与围观群众/旁观者反应**；
- 禁止空洞凑字数和水心理活动，每一句都要推进画面或冲突；
- 采用适合手机阅读的短段落排版（每段 30~80 字）。{style_line}

## 待扩写原文
{selected_text.strip()}

请直接输出扩写后的正文：
"""

    if action == "de-ai":
        return f"""# 划词快捷指令：深度去 AI 味与网文口语化润色

请重写下方段落，**保留全部剧情事实与人物意思不变**，彻底清除大模型常见“翻译腔/套话味”：
- **严厉剔除**：`嘴角微微上扬 / 勾起一抹冷笑`、`眼神中闪过一丝不易察觉的……`、`命运的齿轮开始转动`、`空气仿佛凝固了`、`深吸了一口气`、`心中掀起惊涛骇浪 / 五味杂陈`、`总而言之 / 不可否认`；
- **替换策略**：用具体可见的小动作、带口语呼吸感的短句对话、干脆的动词替代抽象情绪形容词；
- 拆散欧化长定语，优化为手机端利落短段。{style_line}

## 待润色原文
{selected_text.strip()}

请直接输出去 AI 味后的正文：
"""

    if action == "amplify":
        label, guide = EMOTION_AMPLIFY_GUIDES.get(emotion, EMOTION_AMPLIFY_GUIDES["hype"])
        return f"""# 划词快捷指令：情绪放大改写（方向：{label}）

请基于下方平淡段落重新改写，保留核心事件与人名不变，将情绪张力定向拉满到 **【{label}】**：
- **具体技法**：{guide}
- 杜绝廉价大模型套话，靠节奏停顿、台词锋芒与画面细节制造情绪冲击。{style_line}

## 待放大原文
{selected_text.strip()}

请直接输出情绪放大后的正文：
"""

    raise ValueError(f"不支持的划词快捷指令 `{action}`，可选：expand / de-ai / amplify")
