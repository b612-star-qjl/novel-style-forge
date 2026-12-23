"""Prompt engineering templates for style extraction, Gems setup, composition, and revision."""

from __future__ import annotations

from styleforge.models import (
    EvaluationReport,
    ExemplarPair,
    SCENE_LABELS_ZH,
    SampledExcerpt,
    StyleAssetPack,
    StylometryMetrics,
)


def _format_cadence_anchors(m: StylometryMetrics) -> str:
    lines = [
        f"- 句均字数：{m.avg_sentence_len:.1f} 字（建议控制在 {max(6.0, m.avg_sentence_len - 3.5):.1f}~{m.avg_sentence_len + 3.5:.1f} 字）",
        f"- 逗号分句均长：{m.avg_clause_len:.1f} 字（呼吸感控制在 {max(4.0, m.avg_clause_len - 1.5):.1f}~{m.avg_clause_len + 1.5:.1f} 字）",
        f"- 短句（≤10字）占比：{m.short_sentence_ratio * 100:.1f}%；长句（≥35字）占比：{m.long_sentence_ratio * 100:.1f}%",
        f"- 段落均字数：{m.avg_paragraph_len:.1f} 字；单句成段占比：{m.single_sentence_para_ratio * 100:.1f}%",
        f"- 对话占比：{m.dialogue_ratio * 100:.1f}%；平均单句台词：{m.avg_dialogue_len:.1f} 字",
        f"- 标点密度（每千字）：感叹号 {m.exclamation_per_1k:.1f}、问号 {m.question_per_1k:.1f}、省略号 {m.ellipsis_per_1k:.1f}、破折号 {m.dash_per_1k:.1f}",
    ]
    if m.top_function_markers:
        markers = "、".join(w for w, _ in m.top_function_markers[:12])
        lines.append(f"- 作者高频功能词与副词习惯：{markers}")
    return "\n".join(lines)


def build_map_prompt(
    batch_id: int,
    total_batches: int,
    excerpts: list[SampledExcerpt],
    style_name: str,
    blocked_preview: list[str],
    exemplars_per_batch: int = 4,
) -> str:
    """Build a self-contained Map extraction prompt for Gemini Web, AI Studio, or API."""
    blocked_str = "、".join(blocked_preview[:40]) if blocked_preview else "（无）"
    scene_list = " / ".join(f"`{k}`({v})" for k, v in SCENE_LABELS_ZH.items())

    excerpt_blocks: list[str] = []
    for ex in excerpts:
        scene_zh = SCENE_LABELS_ZH.get(ex.scene_type, ex.scene_type)
        excerpt_blocks.append(
            f"### 切片 {ex.excerpt_id} | {ex.chapter_title} | 推荐场景：{ex.scene_type}（{scene_zh}）\n"
            f"```text\n{ex.text}\n```"
        )
    joined_excerpts = "\n\n".join(excerpt_blocks)

    return f"""# 任务：文风微观解剖与逆向对照范文提取（第 {batch_id}/{total_batches} 批）

你是一位专攻中文小说文体学与叙事技法的资深主编。我们正在从一部 200 万字小说中提炼目标文风 **「{style_name}」**，未来将用该文风创作**完全不同的全新故事与新题材**。

## 铁律（必须严格遵守）
1. **彻底去剧情化**：严禁复述剧情、严禁分析人物命运或世界观设定。你只研究作者的**语言学指纹、句法节奏、动词/感官偏好、对话潜台词、留白与信息披露方式**。
2. **禁止空泛评价**：严禁输出“文笔细腻、节奏明快、画面感强、人物立体”等毫无执行力的虚词。每一条观察必须落到**具体可执行的写法规则**（例如：“在冲突升级前用两个≤8字的环境白描短句压节奏，且避免任何情绪形容词”）。
3. **逆向对照法（关键）**：请从下方切片中挑选 **{exemplars_per_batch}** 段最具代表性的高质感原著片段（尽量覆盖不同场景类型：{scene_list}）：
   - `original_passage`：必须**一字不改摘录原著段落**（220~480字），绝对不要用 `[角色A]` 等占位符破坏原著语流。
   - `plain_skeleton`：将你摘录的那段 `original_passage` **剥离所有文采、修辞、作者句法节奏和留白**，逆向改写成一段平铺直叙的“白开水事件草稿”（80~180字，只保留发生了什么事、说了什么核心意思）。这组 `(plain_skeleton -> original_passage)` 将用来教会 AI「从平淡到神韵」的精准改写增量。
   - `craft_notes`：逐条拆解原著是如何把白开水草稿改写成高质感正文的（聚焦句式变换、动词替换、感官切入点、台词潜台词）。
4. **以下原著高频专名/人名仅用于阅读理解，严禁写入你的通用文风规律中**：
   {blocked_str}

## 输出格式要求
请**只输出一个标准 JSON 代码块**（使用 ```` ```json ```` 包裹，确保合法 JSON，无尾随逗号），严格遵循以下 Schema：

```json
{{
  "batch_id": {batch_id},
  "style_observations": [
    "具体可执行的文风技法观察 1（含正反写法说明）",
    "具体可执行的文风技法观察 2"
  ],
  "anti_ai_contrasts": [
    "对比常见大模型AI味套话，原著实际是如何处理的（例：写震惊时不写'空气仿佛凝固'，而是写握杯的手指停顿半拍）"
  ],
  "exemplars": [
    {{
      "id": "B{batch_id:02d}-01",
      "scene_type": "dialogue_conflict",
      "tension": "high",
      "source_chapter": "切片所属章节名",
      "plain_skeleton": "剥离修辞后的平铺直叙白开水草稿...",
      "original_passage": "一字不改的原著精选段落...",
      "craft_notes": "拆解如何从白开水草稿升级为原著质感的具体技法...",
      "tags": ["冷峻对话", "短句压迫"]
    }}
  ]
}}
```

---

## 本批原著切片素材

{joined_excerpts}
"""


def build_reduce_prompt(
    stylometry_md: str,
    map_observations: list[str],
    anti_ai_contrasts: list[str],
    style_name: str,
    blocked_preview: list[str],
) -> str:
    """Build the Reduce synthesis prompt combining full-book stats + all Map observations."""
    obs_md = "\n".join(f"- {o}" for o in map_observations) or "- （请基于下方量化指标提炼）"
    anti_md = "\n".join(f"- {a}" for a in anti_ai_contrasts) or "- （请针对中文大模型常见AI味套话给出反例约束）"
    blocked_str = "、".join(blocked_preview[:50]) if blocked_preview else "（无）"

    return f"""# 任务：合成六维《{style_name} · 文风圣经（Style Bible）》

你现在拥有两部分高价值素材：
1. 对一部 200 万字小说全量计算得到的**客观量化文风指标与演变报告**；
2. 分批微观解剖提炼出的**跨章节语言学观察与反 AI 味对照**。

请将它们融会贯通、去重提纯，合成为一份可以直接作为 **Gemini Gems 知识库 / API System Prompt** 使用的《文风圣经》。

## 核心要求
1. **严格面向“全新故事/新题材”创作**：整份圣经中**严禁出现任何原著角色名、地名、宗门/功法/专属设定词**（包括但不限于：{blocked_str}）。所有例子如果必须举例，请用抽象句式或异题材短句说明。
2. **拒绝形容词堆砌，全部写成“可执行的操作指令”**：每一条都要让模型立刻知道“该怎么下笔”和“绝对不能怎么写”。
3. **保留硬性量化锚点**：必须把下方报告中成熟期的句均字数、分句均长、短句占比、对话占比、段均字数、标点密度写入圣经的节奏规范章节。

## 必须包含的六大章节结构（请直接输出干净的 Markdown 文档）
1. `# 《{style_name}》文风圣经（纯文风 DNA 版）`
2. `## 一、叙述视角与信息披露策略`（镜头距离、情绪克制度、留白与潜台词比例）
3. `## 二、句法与节奏指纹（附量化硬指标）`（句长区间、分句呼吸感、长短句切换触发条件、切段习惯、标点克制原则）
4. `## 三、词汇质地与感官调度`（动词/名词/形容词配比、视觉/听觉/触觉/嗅觉切入顺序、雅俗语域与特色虚词）
5. `## 四、对话机制与动作插白`（台词长度、是否去“某某道”标签、潜台词博弈、以小动作代情绪的写法）
6. `## 五、五类典型场景切换手册`（分别给出：对话冲突、动作紧张、心理博弈、环境烘托、日常推进五种场景的具体写法差异）
7. `## 六、绝对红线：防串戏与去 AI 味禁忌表`（列出至少 10 条严禁出现的中文大模型“AI 味套话”及对应的原著风格替代写法）

---

## 素材 A：全书 200 万字本地量化文风报告

{stylometry_md}

---

## 素材 B：分批微观解剖观察汇总

{obs_md}

---

## 素材 C：分批提炼的反 AI 味对比观察

{anti_md}
"""


def build_gem_instructions(pack: StyleAssetPack) -> str:
    """Generate a concise, high-impact System Instruction tailored for Gemini Gems."""
    m = pack.target_metrics
    top_blocked = "、".join(pack.entity_blocklist.all_blocked_terms()[:30]) or "（见知识库 04 文件）"
    return f"""你是「{pack.style_name}」专属小说执笔引擎。你的唯一使命是：**严格使用知识库中定义的纯文风 DNA，为用户创作全新故事与全新题材，做到神韵高度还原、节奏精确贴合、零原著串戏、零 AI 套话味。**

## 知识库调用规范（每次动笔前必读）
1. 始终以 `01_style_bible.md` 中的六维法则作为全局写作宪法。
2. 根据当前要写的场景类型，从 `02_few_shot_dialogue_action.md` 或 `03_few_shot_psychology_atmosphere.md` 中检索最接近的「白开水草稿 → 目标文风成品」逆向对照样本，学习其**句法改写增量、动词密度与留白手法**。
3. 严守 `04_anti_bleed_and_anti_ai_guard.md` 的双重防火墙。

## 量化节奏硬性红线（每次输出必须逼近以下区间）
{_format_cadence_anchors(m)}

## 绝对防火墙（违反即失败）
1. **零串戏原则**：知识库中的原著对照段落仅用于学习句法、节奏与修辞，**绝对禁止**将原著的任何人名、地名、势力、体系、专有词汇带入新故事（高频禁词示例：{top_blocked}）。
2. **零 AI 味原则**：严禁出现“闪过一丝不易察觉”“空气仿佛凝固”“嘴角勾起一抹冷笑”“深吸一口气”“心中掀起惊涛骇浪”“五味杂陈”“总而言之”等大模型高频套话；用具体物理动作、停顿和物象替代抽象情绪总结。
3. **禁止自我说教与总结尾**：章节结尾切忌强行升华主题或做哲理抒情总结，保持原著应有的冷峻收束或悬念钩子。
4. **人物立场与信息差防火墙**：当用户提供人物小传/立场矩阵或防吃书交接包时，**每个角色开口说话必须严格基于其个人利益立场、当前情绪与说话腔调**，绝不可让角色替对手讲大局观，更绝不可泄露该角色处于「认知盲区（blindspots）」中的秘密。

## 交互工作模式
- **当用户发送「新对话防吃书交接包」时**：通读世界观、最新人物立场与权威事实账本，确认接收并列出最需紧盯的防吃书红线，再进入下一章创作。
- **当用户给「新故事细纲」时**：默认采用**两阶段工作流**（若用户注明“直出”则直接写正文）：先在心中/或按用户要求建立无修饰的事件推进骨架，再严格按文风圣经与同场景逆向范文重写成高质感正文。
- **当用户给「平淡草稿」时**：保留全部新故事剧情、人名与设定不变，按对照范文的改写逻辑将其重塑为「{pack.style_name}」成品。
- **当用户贴出「质检报告/主编审校返修指令」时**：严格按报告指出的句长偏差、逻辑吃书点、人物 OOC、串戏词或 AI 套话位置做精准局部外科手术式修改，不破坏已达标的段落。
"""


def build_stage1_outline_to_draft_prompt(
    outline: str,
    scene_type: str,
    target_words: int = 2000,
    story_context: str = "",
) -> str:
    """Pass 1 of Two-Pass writing: focus purely on new story plot, logic, and beats."""
    scene_zh = SCENE_LABELS_ZH.get(scene_type, scene_type)
    ctx_block = f"## 新故事前文/设定摘要\n{story_context.strip()}\n\n" if story_context.strip() else ""
    return f"""# 两阶段写作 · 阶段一：纯剧情骨架与平实草稿（暂不追求文采）

请根据下方新故事细纲，写出一份约 **{target_words} 字**的「平铺直叙剧情草稿」。

## 本阶段唯一目标
1. **100% 聚焦新故事的逻辑自洽、人物动机、信息披露顺序和戏剧冲突推进**。
2. 刻意使用**平白、直给、无修辞**的语言，把每个动作、每句台词的核心意思、每个环境要素交代清楚即可。
3. **不要**刻意堆砌形容词、比喻或抒情，留待「阶段二」专门做目标文风重塑。
4. 本场核心场景定位：`{scene_type}`（{scene_zh}）。

{ctx_block}## 本章/本场新故事细纲
{outline.strip()}

请直接输出平实草稿正文（不要附加解释说明）：
"""


def _format_exemplars_for_prompt(exemplars: list[ExemplarPair]) -> str:
    if not exemplars:
        return "（当前未检索到对照范文，请严格依据文风圣经与量化节奏锚点执行。）"

    blocks: list[str] = []
    for idx, ex in enumerate(exemplars, start=1):
        scene_zh = SCENE_LABELS_ZH.get(ex.scene_type, ex.scene_type)
        blocks.append(
            f"### 对照范文 {idx}（场景：{scene_zh} | 张力：{ex.tension}）\n"
            f"**[平淡白开水骨架（反面输入参考）]**\n"
            f"{ex.plain_skeleton}\n\n"
            f"**[目标文风原汁原味成品（<style_only_do_not_copy_entities> 仅学句法节奏与修辞，严禁复用其中人名/专词）]**\n"
            f"{ex.original_passage}\n\n"
            f"**[改写技法拆解]**\n"
            f"{ex.craft_notes}"
        )
    return "\n\n---\n\n".join(blocks)


def build_stage2_style_rewrite_prompt(
    pack: StyleAssetPack,
    plain_draft: str,
    exemplars: list[ExemplarPair],
    scene_type: str,
    target_words: int = 2000,
    story_context: str = "",
) -> str:
    """Pass 2 of Two-Pass writing: transform plain draft into target authorial prose."""
    scene_zh = SCENE_LABELS_ZH.get(scene_type, scene_type)
    blocked = "、".join(pack.entity_blocklist.all_blocked_terms()[:60]) or "（无）"
    ctx_block = f"## 新故事设定与人名备忘（必须忠实保留）\n{story_context.strip()}\n\n" if story_context.strip() else ""
    bible_excerpt = pack.style_bible_markdown.strip()[:6000]

    return f"""# 两阶段写作 · 阶段二：「{pack.style_name}」文风精修重塑

请将下方的「新故事平实草稿」彻底重塑为目标文风 **「{pack.style_name}」** 的成品正文（目标字数约 **{target_words} 字**，场景类型：**{scene_zh}**）。

## 执行铁律
1. **100% 忠实于新故事剧情、人名、设定与事件顺序**，不得删减核心情节点，不得私自篡改新故事角色关系。
2. **只学改写增量，绝不串戏**：参考下方「对照范文」中从“白开水骨架”升级到“目标文风成品”的句法、动词、感官与留白转换方式，**严禁**出现任何原著专有名词/人名（禁词示例：{blocked}）。
3. **严格遵守量化节奏锚点**：
{_format_cadence_anchors(pack.target_metrics)}
4. **零 AI 味底线**：严禁使用“闪过一丝不易察觉”“空气仿佛凝固”“嘴角勾起一抹”“深吸一口气”“心中掀起惊涛骇浪”“不由得/不禁”高频堆砌与强行抒情总结尾。

---

## 一、目标《文风圣经》核心法则
{bible_excerpt}

---

## 二、同场景动态检索逆向对照范文（Top-{len(exemplars)}）
{_format_exemplars_for_prompt(exemplars)}

---

{ctx_block}## 三、待重塑的新故事平实草稿
{plain_draft.strip()}

请直接输出最终定稿正文（不要输出思考过程、标题外注释或字数统计）：
"""


def build_single_pass_prompt(
    pack: StyleAssetPack,
    outline: str,
    exemplars: list[ExemplarPair],
    scene_type: str,
    target_words: int = 2000,
    story_context: str = "",
) -> str:
    """Single-pass direct generation prompt for fast drafting."""
    scene_zh = SCENE_LABELS_ZH.get(scene_type, scene_type)
    blocked = "、".join(pack.entity_blocklist.all_blocked_terms()[:60]) or "（无）"
    ctx_block = f"## 新故事前文与设定\n{story_context.strip()}\n\n" if story_context.strip() else ""
    bible_excerpt = pack.style_bible_markdown.strip()[:6000]

    return f"""# 单阶段直出：「{pack.style_name}」新故事正文创作

请严格使用目标文风 **「{pack.style_name}」**，根据下方全新故事细纲直接创作约 **{target_words} 字**正文（当前核心场景：**{scene_zh}**）。

## 写作硬性约束
1. **量化节奏目标**：
{_format_cadence_anchors(pack.target_metrics)}
2. **防串戏红线**：下方对照范文仅供学习句式、节奏与修辞转换，**绝对禁止**出现任何原著人名、地名与专有设定（禁词示例：{blocked}）。
3. **去 AI 味红线**：杜绝“闪过一丝不易察觉”“空气仿佛凝固”“嘴角勾起一抹”“深吸一口气”“五味杂陈”等高频 AI 套话，禁止结尾说教升华。

---

## 一、目标《文风圣经》
{bible_excerpt}

---

## 二、同场景动态检索逆向对照范文（Top-{len(exemplars)}）
{_format_exemplars_for_prompt(exemplars)}

---

{ctx_block}## 三、本章/本场全新故事细纲
{outline.strip()}

请直接输出正文（不要附加任何元说明或总结）：
"""


def build_revision_prompt(
    draft_text: str,
    report: EvaluationReport,
    pack: StyleAssetPack,
) -> str:
    """Generate a surgical copy-pasteable revision prompt based on offline gate findings."""
    issues_lines: list[str] = []

    if report.entity_leaks:
        issues_lines.append("### 1. 【严重】检测到原著串戏词（必须 100% 清除并替换为新故事对应表达）")
        for hit in report.entity_leaks:
            sample = hit.snippets[0] if hit.snippets else ""
            issues_lines.append(f"- 禁词 `{hit.term}` 出现 {hit.count} 次（例句：{sample}）")

    if report.ai_cliches:
        issues_lines.append("### 2. 【去 AI 味】检测到高频大模型套话（必须改写为具体动作、停顿或白描）")
        for c in report.ai_cliches:
            sample = c.snippets[0] if c.snippets else ""
            issues_lines.append(
                f"- 套话类型 `{c.pattern_name}` 出现 {c.count} 次（当前 {c.actual_per_10k:.1f}/万字 vs 原著基线 {c.source_baseline_per_10k:.1f}/万字；例句：{sample}）"
            )

    bad_devs = [d for d in report.deviations if d.severity != "ok"]
    if bad_devs:
        issues_lines.append("### 3. 【节奏校准】量化指标偏离原著成熟期基线")
        for d in bad_devs:
            issues_lines.append(
                f"- **{d.label_zh}**：当前 `{d.actual}` vs 目标 `{d.target}`（偏差 {d.delta:+.2f}）→ {d.guidance}"
            )

    if not issues_lines:
        issues_lines.append("- 本稿各项硬性指标已达标，仅需做微弱语流打磨以进一步贴合原著神韵。")

    issues_md = "\n".join(issues_lines)
    return f"""# 精准修稿任务：「{pack.style_name}」文风质检校准（当前综合分：{report.overall_score:.1f}/100）

下方是一段刚生成的新故事正文。经本地量化质检门禁扫描，发现了以下明确偏离点。请你执行**外科手术式精修**：
- **保留全部剧情、人物与新故事设定不变**；
- **逐条消除下方列出的串戏词、AI 套话与节奏偏差**；
- 已经贴合目标文风的自然段落尽量少动，避免越改越像普通 AI 润色稿。

## 需要修正的问题清单
{issues_md}

## 目标节奏基准复核
{_format_cadence_anchors(pack.target_metrics)}

---

## 待修正正文
{draft_text.strip()}

请直接输出修正后的完整正文（不要附带修改说明或客套话）：
"""


def build_llm_judge_prompt(
    generated_text: str,
    reference_exemplars: list[ExemplarPair],
    pack: StyleAssetPack,
) -> str:
    """Prompt for optional LLM-as-a-Judge blind style fidelity scoring."""
    refs = "\n\n---\n\n".join(
        f"[参考样本 {i}]（{SCENE_LABELS_ZH.get(ex.scene_type, ex.scene_type)}）\n{ex.original_passage}"
        for i, ex in enumerate(reference_exemplars[:3], start=1)
    )
    return f"""你是一位严苛的华语文学文体鉴定专家。请对比「目标作者参考样本」与「待测新故事文本」，忽略两者完全不同的题材和剧情，仅从**纯文风还原度**进行严格打分。

请从以下 4 个维度各打 0~25 分（总分 100 分），并给出 3 条最一针见血的改稿建议：
1. 句法与呼吸节奏还原度（0-25）
2. 词汇质地与感官调度相似度（0-25）
3. 叙事距离、留白与对话潜台词神韵（0-25）
4. 去 AI 味自然度与零串戏纯净度（0-25）

## 目标作者参考样本（仅看笔法）
{refs}

## 目标文风核心量化特征
{_format_cadence_anchors(pack.target_metrics)}

## 待测新故事文本
{generated_text.strip()}

请输出简洁的 Markdown 评审报告（含总分与 3 条可执行改稿建议）。
"""
