"""Prompts for worldbuilding, character stances, pre-chapter branching, canon ledger, session handoff, and 4-chapter editor audits."""

from __future__ import annotations

from styleforge.models import StyleAssetPack
from styleforge.story_models import (
    CanonLedger,
    CharacterProfile,
    EditorIssue,
    StoryProjectConfig,
)


def build_worldbuild_prompt(
    config: StoryProjectConfig,
    pack: StyleAssetPack | None = None,
) -> str:
    """Generate a rich World Bible + Main Story Outline prompt strictly isolated from source IP."""
    blocked_note = ""
    if pack is not None:
        blocked = "、".join(pack.entity_blocklist.all_blocked_terms()[:50])
        if blocked:
            blocked_note = (
                f"\n## 防串戏铁律（严禁复用参考文风原著的任何设定或专名）\n"
                f"我们只复用「{pack.style_name}」的文风笔法，新故事的世界观、力量/制度规则、地名与势力必须 **100% 原创**，严禁出现以下原著词：{blocked}\n"
            )

    return f"""# 任务：构建全新原创《世界观圣经》与《长篇主线大纲》

你是一位擅长架构长篇类型小说的总策划与架构师。请基于以下创意种子，设计一部逻辑自洽、势力博弈立体、适合连载 **{config.target_chapters} 章** 的全新原创小说。

- **书名**：《{config.title}》
- **题材/基调**：{config.genre}
- **核心创意种子**：{config.premise}
{blocked_note}
## 输出要求（必须严格包含以下两大 Markdown 部分，便于本地自动拆分保存）

### 第一部分：`# 世界观圣经（World Bible）`
请包含：
1. **核心规则与代价体系**（社会秩序/技术或超凡法则的底层逻辑，必须有清晰边界与代价，杜绝战力或设定崩坏）
2. **三至五个核心利益势力**（每个势力的明面口号、真实利益诉求、掌握的资源、内部裂痕与彼此矛盾）
3. **关键地理与权力节点**（核心舞台地图与信息/资源流通瓶颈）
4. **不可违背的硬性世界法则清单**（至少 6 条，供后续每 4 章编辑审校核查“吃书”）

### 第二部分：`# 长篇故事主线大纲（Main Outline）`
请包含：
1. **全书核心矛盾与终局悬念**
2. **分卷/分阶段推进规划**（按每 4 章一个小高潮/阶段节点规划，明确每一阶段的主线目标、信息揭露与局势反转）
3. **三条可并行推进的暗线与关键伏笔池**（列出何时埋线、何时回收）

请用清晰的 Markdown 输出，确保上述两大部分使用明确的一级标题 `# 世界观圣经` 与 `# 长篇故事主线大纲` 分隔。
"""


def build_characters_prompt(
    config: StoryProjectConfig,
    world_bible: str,
    main_outline: str,
    character_count: int = 6,
    pack: StyleAssetPack | None = None,
) -> str:
    """Generate structured Character Profiles with explicit stances, agendas, speech styles, and blindspots."""
    blocked_note = ""
    if pack is not None:
        blocked = "、".join(pack.entity_blocklist.all_blocked_terms()[:50])
        if blocked:
            blocked_note = f"\n- **严禁重名或借用原著人名/势力词**：{blocked}"

    return f"""# 任务：生成《{config.title}》核心人物小传与「立场-话术-信息差」矩阵

你是一位擅长群像刻画与多立场对话博弈的资深编剧。请根据下方的世界观与主线大纲，设计 **{character_count}** 位核心人物（覆盖主角、核心对手、关键盟友与利益摇摆者）。

## 核心要求
1. **立体立场驱动对话**：每个人物必须有不可调和的个人利益诉求（`core_desire`）和当前立场（`current_stance`），确保他们在后续每一场对话中都**只从自身立场和认知盲区出发说话**，绝不沦为“推动剧情的工具人”或“全知视角传声筒”。
2. **明确信息差（防吃书关键）**：明确区分每个角色开局时**知道哪些秘密（`secrets_known`）**以及**不知道哪些关键事实（`blindspots`）**。
3. **差异化语言腔调（`speech_style`）**：具体写出此人说话的句长习惯、称呼习惯、回避什么话题、擅长反问还是冷嘲还是打太极。{blocked_note}

## 输出格式要求
请只输出一个标准 `json` 代码块（确保合法 JSON，无尾随逗号）：

```json
{{
  "characters": [
    {{
      "name": "原创人名",
      "role": "主角 / 核心对手 / 关键盟友 / 势力首领",
      "faction": "所属势力",
      "core_desire": "最深层的核心执念或利益诉求",
      "current_stance": "当前阶段明确站队与行动准则",
      "speech_style": "具体说话腔调与对话习惯（例如：习惯先附和半句再反手设问，极少直接表态，偏好短句）",
      "bottom_line": "绝对不能触碰的底线",
      "secrets_known": ["开局掌握的秘密1", "秘密2"],
      "blindspots": ["当前绝对不知道的事实1", "盲区2"],
      "relationships": {{
        "另一角色名": "表面关系 vs 真实利害与提防点"
      }},
      "current_status": "开局所在地点、身体/资源与心理状态",
      "bio_summary": "150~250字精炼人物小传（出身、转折点与性格成因）"
    }}
  ]
}}
```

---

## 世界观圣经
{world_bible[:5000]}

---

## 主线大纲
{main_outline[:5000]}
"""


def format_character_stance_matrix(
    characters: list[CharacterProfile],
    active_names: list[str] | None = None,
) -> str:
    """Format active cast stance cards for mandatory injection into chapter writing prompts."""
    if not characters:
        return ""
    if active_names:
        wanted = set(active_names)
        selected = [c for c in characters if c.name in wanted]
        if not selected:
            selected = characters
    else:
        selected = characters

    lines = [
        "### 出场人物立场、说话腔调与信息差防火墙（每句对话必须严格遵守！）",
        "> **对话铁律**：每个角色开口前必须先对照其「当前立场」「利益诉求」「说话腔调」与「认知盲区」。严禁让角色说出违背自身立场的大局观话术，更严禁说出其 `blindspots`（认知盲区）中的秘密！",
        "",
    ]
    for c in selected:
        secrets = "；".join(c.secrets_known) if c.secrets_known else "暂无特殊秘辛"
        blinds = "；".join(c.blindspots) if c.blindspots else "暂无明确盲区"
        rels = (
            " | ".join(f"对{k}：{v}" for k, v in c.relationships.items())
            if c.relationships
            else "无特殊绑定"
        )
        lines.extend(
            [
                f"#### 【{c.name}】（{c.role} · {c.faction}）",
                f"- **核心执念与利益**：{c.core_desire}",
                f"- **当前立场**：{c.current_stance}（底线：{c.bottom_line}）",
                f"- **说话腔调**：{c.speech_style}",
                f"- **当前状态**：{c.current_status}",
                f"- **已知秘密**：{secrets}",
                f"- **严禁提前知道（认知盲区）**：{blinds}",
                f"- **人际立场关系**：{rels}",
                "",
            ]
        )
    return "\n".join(lines).strip()


def format_canon_summary_block(ledger: CanonLedger, recent_chapters: int = 4) -> str:
    """Format compact Canon Ledger (hard facts + open hooks + recent summaries) for context."""
    lines = [
        f"### 权威剧情与事实账本（当前时间线：{ledger.current_timeline}）",
        "",
    ]
    if ledger.chapters:
        lines.append("#### 近期已定稿章节摘要")
        for rec in ledger.chapters[-recent_chapters:]:
            lines.append(
                f"- **第{rec.chapter_num}章《{rec.title}》**（时间：{rec.timeline_marker}）：{rec.summary}（章尾钩子：{rec.ending_hook}）"
            )
        lines.append("")

    active_facts = [f for f in ledger.facts if f.status == "active"]
    if active_facts:
        lines.append("#### 不可违背的硬性既定事实（严禁吃书）")
        for f in active_facts[-30:]:
            lines.append(f"- [第{f.chapter_num}章/{f.category}] {f.fact}")
        lines.append("")

    open_hooks = [h for h in ledger.hooks if h.status == "open"]
    if open_hooks:
        lines.append("#### 未回收伏笔池")
        for h in open_hooks[-20:]:
            lines.append(f"- [{h.hook_id} · 第{h.planted_chapter}章埋设] {h.description}")
        lines.append("")

    return "\n".join(lines).strip()


def build_branch_options_prompt(
    config: StoryProjectConfig,
    chapter_num: int,
    world_bible: str,
    main_outline: str,
    characters: list[CharacterProfile],
    ledger: CanonLedger,
    user_focus: str = "",
) -> str:
    """Generate 3 distinct pre-chapter plot branches (A/B/C) for the user to choose from."""
    cast_md = format_character_stance_matrix(characters)
    canon_md = format_canon_summary_block(ledger, recent_chapters=4)
    focus_block = f"\n- **作者本轮特别倾向/要求**：{user_focus.strip()}\n" if user_focus.strip() else ""

    return f"""# 任务：为《{config.title}》第 {chapter_num} 章推演 3 条差异化剧情分支（供作者写前挑选）

在正式动笔写 **第 {chapter_num} 章** 之前，请你基于世界观、主线大纲、各人物当前利益立场与前文既定事实，设计 **3 条截然不同、各有代价的剧情走向（分支 A / 分支 B / 分支 C）**，交由作者拍板挑选。

## 分支设计原则
1. **拒绝假选项**：A/B/C 三条分支必须在核心策略、冲突烈度或信息揭露节奏上有实质差异（例如：A 激进博弈/正面破局、B 暗度陈仓/借刀杀人、C 意外变数/立场反水）。
2. **严格立场驱动**：必须写明每条分支中「哪几位角色出场」「他们各自的立场如何碰撞」，绝不能违背人物认知盲区或硬性既定事实。
3. **细纲可执行**：每条分支需给出 4~6 条清晰的 `chapter_beats`（分场推进节拍），一旦作者选中即可直接进入正文写作。
{focus_block}
## 输出格式要求
请只输出一个标准 `json` 代码块（合法 JSON，无尾随逗号）：

```json
{{
  "chapter_num": {chapter_num},
  "branches": [
    {{
      "option_id": "A",
      "title": "分支A简短标题",
      "core_conflict": "本章核心戏剧冲突一句话概括",
      "stance_collision": "具体说明哪些角色基于什么利益立场在此章正面交锋",
      "active_characters": ["角色1", "角色2", "角色3"],
      "recommended_scene": "dialogue_conflict",
      "chapter_beats": [
        "节拍1：...",
        "节拍2：...",
        "节拍3：...",
        "节拍4：章尾钩子..."
      ],
      "short_term_cost": "选择该走向的直接代价或风险",
      "long_term_ripple": "对后续 4~8 章主线与人物关系的深远影响"
    }},
    {{
      "option_id": "B",
      "title": "分支B简短标题",
      "core_conflict": "...",
      "stance_collision": "...",
      "active_characters": ["..."],
      "recommended_scene": "psychology",
      "chapter_beats": ["..."],
      "short_term_cost": "...",
      "long_term_ripple": "..."
    }},
    {{
      "option_id": "C",
      "title": "分支C简短标题",
      "core_conflict": "...",
      "stance_collision": "...",
      "active_characters": ["..."],
      "recommended_scene": "action_combat",
      "chapter_beats": ["..."],
      "short_term_cost": "...",
      "long_term_ripple": "..."
    }}
  ]
}}
```

---

## 世界观核心（摘要）
{world_bible[:2500]}

---

## 主线大纲（参考）
{main_outline[:2500]}

---

{cast_md}

---

{canon_md}
"""


def build_canon_update_prompt(
    chapter_num: int,
    chapter_title: str,
    chapter_text: str,
    characters: list[CharacterProfile],
    ledger: CanonLedger,
) -> str:
    """Extract structured facts, character state/stance updates, and hooks after finishing a chapter."""
    char_names = "、".join(c.name for c in characters) or "（自动识别）"
    open_hooks = "\n".join(
        f"- {h.hook_id}: {h.description}" for h in ledger.hooks if h.status == "open"
    ) or "（暂无）"

    return f"""# 任务：第 {chapter_num} 章定稿入库 —— 提取防吃书事实账本与人物状态变更

请精读下方刚刚定稿的 **第 {chapter_num} 章《{chapter_title}》**，提取所有必须永久记录的硬性事实、伏笔变化与人物立场/状态更新，用于后续防吃书交接与每 4 章编辑审校。

- **已知核心人物列表**：{char_names}
- **当前未回收伏笔**：
{open_hooks}

## 请只输出一个标准 `json` 代码块：

```json
{{
  "chapter_num": {chapter_num},
  "title": "{chapter_title}",
  "timeline_marker": "本章发生的时间点（如：第三日深夜）",
  "summary": "120~200字精炼剧情摘要（只写已发生的客观事实与结果）",
  "ending_hook": "章尾留下的直接悬念或未完动作",
  "active_characters": ["本章实际出场的角色名"],
  "new_facts": [
    {{
      "category": "timeline | location | item | injury | secret | death | rule",
      "fact": "必须严格记住、后文绝不可矛盾的硬性事实"
    }}
  ],
  "new_hooks": [
    {{
      "hook_id": "H{chapter_num:02d}-1",
      "description": "本章新埋下的伏笔或未解悬念"
    }}
  ],
  "paid_off_hook_ids": ["若本章回收了旧伏笔，填其 hook_id，否则留空数组"],
  "character_updates": [
    {{
      "name": "发生变化的已有角色名",
      "current_status": "更新后的位置/伤势/状态（无变化可省略）",
      "current_stance": "若立场发生偏移则填写（无变化可省略）",
      "newly_learned_secrets": ["本章该角色新得知的情报（将自动从其 blindspots 移除）"]
    }}
  ]
}}
```

---

## 第 {chapter_num} 章正文
{chapter_text.strip()}
"""


def build_session_handoff_prompt(
    config: StoryProjectConfig,
    next_chapter_num: int,
    world_bible: str,
    main_outline: str,
    characters: list[CharacterProfile],
    ledger: CanonLedger,
    last_chapter_excerpt: str = "",
    pack: StyleAssetPack | None = None,
) -> str:
    """Build a clean, compact Fresh-Chat Handoff Package to rotate Gemini conversations every N chapters."""
    cast_md = format_character_stance_matrix(characters)
    canon_md = format_canon_summary_block(ledger, recent_chapters=6)
    style_block = ""
    if pack is not None:
        m = pack.target_metrics
        style_block = (
            f"## 一、文风锚点速查（「{pack.style_name}」）\n"
            f"- 句均字数 `{m.avg_sentence_len:.1f}` 字 | 分句均长 `{m.avg_clause_len:.1f}` 字 | "
            f"短句占比 `{m.short_sentence_ratio * 100:.1f}%` | 对话占比 `{m.dialogue_ratio * 100:.1f}%` | 段均 `{m.avg_paragraph_len:.1f}` 字\n"
            f"- （若你在专属 Gemini Gem 中开启本新对话，知识库中的《文风圣经》与逆向范文已自动挂载；若在普通对话或 AI Studio 中使用，请同时上传 `gems_bundle/` 里的 4 个知识文件。）\n"
        )

    tail_block = (
        f"## 六、上一章末尾原文衔接（紧接此处写第 {next_chapter_num} 章）\n```text\n{last_chapter_excerpt.strip()}\n```"
        if last_chapter_excerpt.strip()
        else ""
    )

    return f"""# 新对话防吃书交接包：《{config.title}》（从第 {next_chapter_num} 章起航）

> **使用说明**：为防止单个对话上下文过长导致模型“吃书”、遗忘早期设定或文风退化，请**新开一个干净的 Gemini 对话（或重启 Gem 新会话）**，将本交接包作为第 1 条消息上传/发送。确认模型回复「已接收交接包，准备进入第 {next_chapter_num} 章」后，即可继续创作！

{style_block}
## 二、新书基本信息与世界观硬规则
- **书名**：《{config.title}》（{config.genre}）
- **核心前提**：{config.premise}

{world_bible[:3500]}

---

## 三、主线大纲与当前进度
- **即将创作**：第 **{next_chapter_num}** 章（已完成 {len(ledger.chapters)} 章，当前时间线：{ledger.current_timeline}）

{main_outline[:2800]}

---

## 四、全员最新人物小传、立场与信息差状态
{cast_md}

---

## 五、权威事实账本与未回收伏笔
{canon_md}

---

{tail_block}

请通读以上全部设定、人物立场与事实账本，严格牢记所有硬性事实与人物认知盲区，回复「已完整接收《{config.title}》第 {next_chapter_num} 章交接包」，并列出你认为接下来最需要紧盯的 3 条防吃书红线。
"""


def build_editor_audit_prompt(
    config: StoryProjectConfig,
    chapter_start: int,
    chapter_end: int,
    chapters_text: list[tuple[int, str, str]],
    world_bible: str,
    characters: list[CharacterProfile],
    ledger: CanonLedger,
    pack: StyleAssetPack | None = None,
) -> str:
    """Build the 4-Chapter Senior Literary Editor Continuity & Anti-Retcon Audit Prompt."""
    cast_md = format_character_stance_matrix(characters)
    canon_md = format_canon_summary_block(ledger, recent_chapters=12)

    chapters_md = "\n\n---\n\n".join(
        f"### 第 {num} 章《{title}》\n```text\n{body.strip()}\n```"
        for num, title, body in chapters_text
    )

    style_note = (
        f"- 同时核查是否偏离目标文风「{pack.style_name}」或回潮为常见 AI 套话。"
        if pack is not None
        else ""
    )

    return f"""# 任务：每 4 章资深主编严苛审校（第 {chapter_start} ~ {chapter_end} 章）

现在请你切换身份，担任一位**以挑剔、零容忍“吃书”著称的资深网文/类型小说主编**。请你逐字核查下方的 **第 {chapter_start} ~ {chapter_end} 章** 正文，对照《世界观圣经》《人物小传与立场矩阵》与《权威事实账本》，无情揪出所有逻辑矛盾、吃书漏洞与人物 OOC！

## 五大必查维度（宁可严苛不可放水）
1. **`continuity_retcon`（设定与事实吃书）**：时间线推算冲突、地理距离/移动耗时不合理、物品/伤势/人数前后矛盾、违背世界观硬性法则。
2. **`info_leak`（信息差穿帮）**：某个角色说出了他按人物小传与前文进度**绝不可能知道**的秘密或情报（检查 `blindspots`）。
3. **`character_ooc`（人物立场与腔调崩坏）**：角色在对话中突然丧失自身利益立场、替对手/主角强行降智解释、或者说话腔调与人物小传明显不符。
4. **`pacing_hook`（伏笔遗忘与动机断裂）**：前文刚埋的紧急线索被莫名遗忘、人物行动缺乏动机铺垫。
5. **`style_drift`（文风漂移与 AI 味回潮）**：出现明显大模型套话、强行抒情说教尾、或违背既定文风质感。{style_note}

## 输出格式要求
请只输出一个标准 `json` 代码块（合法 JSON，无尾随逗号）：

```json
{{
  "chapter_start": {chapter_start},
  "chapter_end": {chapter_end},
  "overall_assessment": "对这 4 章整体连贯性、人物立场鲜明度与节奏的 150 字主编总评",
  "issues": [
    {{
      "issue_id": "AUD-01",
      "severity": "critical | major | minor",
      "category": "continuity_retcon | info_leak | character_ooc | pacing_hook | style_drift",
      "chapter_num": {chapter_start},
      "quote": "从对应章节中一字不改摘录出有问题的原句（20~80字）",
      "conflict_explanation": "明确指出它与哪条世界规则、哪章既定事实或哪位人物的立场/盲区发生矛盾",
      "fix_plan": "给出具体、可直接落地执行的局部修改方案（写明怎么改对话/动作/细节才能彻底圆回来）"
    }}
  ],
  "canon_corrections": [
    "若发现事实账本本身需要补充或更正的条目，列在此处（没有则留空数组）"
  ]
}}
```

---

## 参考基准 1：世界观圣经
{world_bible[:3500]}

---

## 参考基准 2：人物小传、立场与盲区矩阵
{cast_md}

---

## 参考基准 3：全书权威事实账本
{canon_md}

---

## 待审校正文（第 {chapter_start} ~ {chapter_end} 章）
{chapters_md}
"""


def build_continuity_fix_prompt(
    chapter_num: int,
    chapter_title: str,
    chapter_text: str,
    issues: list[EditorIssue],
    characters: list[CharacterProfile],
    pack: StyleAssetPack | None = None,
) -> str:
    """Build a surgical per-chapter fix prompt from Senior Editor Audit issues."""
    cast_md = format_character_stance_matrix(characters)
    issue_lines: list[str] = []
    for iss in issues:
        issue_lines.extend(
            [
                f"### [{iss.issue_id}] ({iss.severity.upper()} / {iss.category})",
                f"- **问题原句**：`{iss.quote}`",
                f"- **矛盾与吃书原因**：{iss.conflict_explanation}",
                f"- **主编修改方案**：{iss.fix_plan}",
                "",
            ]
        )
    issues_md = "\n".join(issue_lines).strip()
    style_hint = (
        f"并严格保持目标文风「{pack.style_name}」（句均 {pack.target_metrics.avg_sentence_len:.1f} 字，零 AI 味，零原著串戏）。"
        if pack is not None
        else "并保持原文一贯笔法，避免大模型套话。"
    )

    return f"""# 主编审校返修任务：修正第 {chapter_num} 章《{chapter_title}》的矛盾与吃书点

资深主编在 4 章连贯性审校中发现了本章的 **{len(issues)}** 处问题。请你对本章执行**精准外科手术式返修**：
- 逐条彻底解决下方所有矛盾、信息差穿帮或人物 OOC 问题；
- 保留本章其余无问题的精彩段落与推进节拍不变；
- 修改人物对话时严格对照下方立场矩阵，{style_hint}

## 本章待修问题清单
{issues_md}

---

## 人物立场与认知盲区核对
{cast_md}

---

## 待返修的第 {chapter_num} 章原文
{chapter_text.strip()}

请直接输出返修后的第 {chapter_num} 章完整正文（不要附带修改总结或客套说明）：
"""
