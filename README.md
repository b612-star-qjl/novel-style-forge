# StyleForge：200万字中文小说文风提炼与 Gemini 调用工具链

**StyleForge** 是一套面向长篇中文小说的**纯文风 DNA 提炼、防串戏资产打包、离线场景 RAG 检索与质量门禁工具链**。核心设计目标是：**用一部 200 万字小说的文风去创作全新故事与全新题材，做到神韵还原、节奏贴合、零原著串戏、零大模型 AI 味。**

> **默认零 API 费用！** 核心引擎仅依赖 Python 3.10+ 标准库，专为 **「本地预处理 + Gemini 网页版 / AI Studio / Gems 接力」** 优化；同时也保留了可选的 `google-genai` API 自动化接口方便日后一键扩展。

---

## 为什么不能直接把 200 万字丢给 AI 总结文风？

1. **中段遗忘与空泛总结**：直接喂超长文本，模型往往只总结出“文笔细腻、节奏明快”等无用形容词，抓不住微观句长、逗号呼吸感和留白习惯。
2. **前中后期文风漂移**：200 万字长篇的前 50 章和第 400 章往往笔法差异巨大，直接混在一起提炼会稀释成熟期质感。
3. **原著串戏污染**：直接拿原著段落当 Few-Shot，写新故事时极易混入原著人名、宗门、体系词。
4. **长文写着写着“返祖”为 AI 味**：单次直出 2000 字时，模型到后半段容易滑回“闪过一丝不易察觉”“空气仿佛凝固”“嘴角勾起一抹冷笑”等套话。

**StyleForge 的四层解法**：
- **本地全量量化指纹（零 API）**：数秒扫完 200 万字，提取句长、分句长、短句占比、对话占比、段落均长、标点密度与前/中/后期文风演变曲线。
- **成熟期加权 + 五类场景分层切片**：默认以 30%~95% 成熟期为基准，均衡覆盖「对话冲突 / 动作打斗 / 心理博弈 / 环境烘托 / 日常推进」。
- **逆向对照范文库（白开水草稿 → 原著成品）**：保留原著原汁原味的语流，为每段范文逆向构造“平铺直叙的白开水骨架”，让 Gemini 学会**精准的改写增量**；同时自动抽取原著人名/专名黑名单做 100% 串戏拦截。
- **两阶段精修 + 离线质检门禁**：写完一章本地跑一遍质检，立刻打出 0~100 还原分并生成可直接回喂 Gemini 的**精准修稿 Prompt**。

---

## 快速安装

核心零依赖模式无需安装任何第三方库：

```bash
cd novel-style-forge
pip install -e .

# （可选）安装 jieba 增强中文人名/专名识别
pip install -e ".[nlp]"

# （可选）安装 google-genai 启用 API 一键自动化与 Context Caching
pip install -e ".[api]"
```

也可以不安装，直接通过 `PYTHONPATH=src python3 -m styleforge ...` 运行。

### 启动可视化本地 Web 写作工作台（类 Scrivener 三栏编辑器）

```bash
# 在已有工作区或空目录（加 --demo 自动注入完整示例小说便于立刻体验）启动本地工作台：
PYTHONPATH=src python3 -m styleforge web ./my_style_ws --port 8765 --demo
```

启动后在本地浏览器打开 `http://127.0.0.1:8765`，即可使用：
- **左栏**：三层大纲树（总纲/分卷/章节与 Scene 细纲点选扩写）、伏笔逾期提醒板、双线时间轴、灵感起名箱；
- **中栏**：写前 3 分支并排对比挑选、正文宣纸编辑器（**划选任意文本自动弹出「扩写注水 / 去 AI 味 / 情绪放大 / 3版对比」浮动工具栏**，支持一键原地替换）；
- **右栏**：结构化 Wiki 设定卡片（按需召回当前章节命中的角色/伤势/立场盲区/道具/地理耗时）、动态状态变更一键确认队列、交稿前全项体检（穿帮 + 手机端节奏/闷水曲线 + 平台敏感词合规 + 文风打分）。

---

## 零 API 实战：本地脚本 + Gemini 网页版 / AI Studio / Gems 五步走

### 第 1 步：本地全量量化分析与防串戏词表提取（零 API）
自动兼容 UTF-8 / GB18030 / GBK 的 `.txt`、标准 `.epub` 以及分章目录：

```bash
styleforge analyze /path/to/你的200万字小说.txt -o ./my_style_ws
```

产物位于 `./my_style_ws/analysis/`：
- `stylometry_report.md`：全书量化节奏锚点 + 前/中/后期文风演变诊断
- `entity_blocklist.json`：自动提取的原著人名与世界观专词黑名单（可随时手工增删）

### 第 2 步：成熟期分层抽样，打包网页版接力文件（零 API）
```bash
# 适配 Gemini 网页版（每批 ~1.6 万字，4~5 个文件）
styleforge pack ./my_style_ws --target web --era mature --style-name "冷峻克制笔法"

# 或适配 Google AI Studio（每批 ~5.5 万字，2 个文件）
styleforge pack ./my_style_ws --target aistudio --era mature --style-name "冷峻克制笔法"
```

打开 `./my_style_ws/relay/WORKFLOW_GUIDE.md` 即可看到傻瓜式操作清单：
1. 将 `relay/map_batches/map_batch_01.md` ~ `map_batch_NN.md` 依次上传到新开的 Gemini 对话中（推荐使用 Gemini 2.5 Pro）；
2. 将每次回复保存至 `relay/map_outputs/map_output_01.md` ~ `map_output_NN.md`。

### 第 3 步：一键汇总生成 Reduce 合成文件，产出《文风圣经》
```bash
styleforge build-reduce ./my_style_ws
```
将生成的 `relay/reduce_prompt_ready.md` 上传给 Gemini，保存回复到 `relay/reduce_output.md`。

### 第 4 步：导入资产包 & 一键导出 Gemini Gems 知识库
```bash
styleforge import ./my_style_ws
styleforge export-gems ./my_style_ws
```

打开 `./my_style_ws/gems_bundle/`：
- 复制 `00_GEM_INSTRUCTIONS.md` 粘贴进 Gemini **新建 Gem → 指令（Instructions）**；
- 上传 `01_style_bible.md`、`02_few_shot_dialogue_action.md`、`03_few_shot_psychology_atmosphere.md`、`04_anti_bleed_and_anti_ai_guard.md` 到 Gem **知识（Knowledge）**（共 4 个文件，远低于 10 文件上限）。

### 第 5 步：写全新故事（单/双阶段）+ 离线质检门禁

**方式 A：直接在 Gemini Gem 里对话创作**（最省事），写完一章把正文保存为 `ch01.txt`。

**方式 B：用本地离线场景 RAG 精准组装两阶段写作 Prompt**（还原度最高）：
```bash
# 阶段一：把新故事细纲先写成平实剧情骨架
styleforge compose ./my_style_ws --mode two-pass --outline new_story_ch01_outline.txt

# 阶段二：把 Gemini 输出的平实草稿，结合离线 RAG 召回的同场景逆向范文，组装成精修 Prompt
styleforge compose ./my_style_ws --mode two-pass --draft ch01_plain_draft.txt

# 或单阶段直出
styleforge compose ./my_style_ws --mode single-pass --outline new_story_ch01_outline.txt
```

**每章定稿前跑一遍离线质检门禁（0.1 秒出分，零 API）**：
```bash
styleforge evaluate ./my_style_ws --text ch01_styled.txt
```
输出：
- 0~100 综合文风还原分（节奏 50 + 防串戏 25 + 去 AI 味 25）
- 精准高亮任何泄露的原著人名/专词、超基线的 AI 套话及句长偏差
- 自动生成 `evaluations/ch01_styled_revision_prompt.md`，直接复制回 Gemini Gem 即可完成外科手术式精修！

---

## 长篇新故事连载引擎（世界观 + 人物立场对话 + 写前分支挑选 + 定期换对话 + 每 4 章编辑审校）

提炼好文风资产包后，你可以直接用 `styleforge story` 驱动整部长篇新书的连载，**全程零 API 网页接力即可运行**（任意步骤加 `--api` 也可自动调用 Gemini API）：

### 1. 初始化新书并生成世界观与主线大纲
```bash
styleforge story init ./my_style_ws --title "寒潮纪事" --premise "极寒纪元下，一座地下能源城的审计员发现供暖配额暗账" --genre "冷峻悬疑/权谋群像" --rotate-every 4 --audit-every 4

# 产出世界观与大纲 Prompt → 发给 Gemini → 导入回复自动拆分为 world_bible.md & main_outline.md
styleforge story worldbuild ./my_style_ws
styleforge story worldbuild ./my_style_ws --import-file world_reply.md
```

### 2. 生成人物小传与「立场-话术-信息差」矩阵
```bash
styleforge story characters ./my_style_ws --count 6
styleforge story characters ./my_style_ws --import-file chars_reply.md
```
每位角色都会以结构化卡片保存（核心利益、当前立场、说话腔调、已知秘密、**认知盲区 blindspots**），后续写每一章时自动按出场名单注入，确保**每句台词都严格站在各自立场发言、绝不提前说漏嘴**。

### 3. 写前推演 3 条故事分支，由你拍板挑选走向
```bash
# 生成第 1 章的 A/B/C 三条差异化走向分支
styleforge story branch ./my_style_ws --chapter 1 --focus "开局先抛出配额缺口悬念"
styleforge story branch ./my_style_ws --chapter 1 --import-file br1_reply.md

# 查看 story/branches/ch_001_branches.md 后拍板（支持选 A/B/C 或追加 --custom 混合微调）
styleforge story pick-branch ./my_style_ws --chapter 1 --choice B --custom "保留B的暗查路线，但让副城主提前试探主角"
```

### 4. 按锁定分支 + 出场人物立场 + 离线文风 RAG 写作与入库
```bash
# 自动注入：已选分支细纲 + 本章出场人物立场矩阵 + 权威事实账本 + 同场景逆向对照范文
styleforge story write ./my_style_ws --chapter 1 --mode two-pass

# 定稿后入库，更新权威事实账本与人物最新情报/状态
styleforge story commit ./my_style_ws --chapter 1 --text ch01_final.md --title "霜降账本"
styleforge story commit ./my_style_ws --chapter 1 --import-canon canon_ch01.md
```

### 5. 每 4 章资深编辑审校 + 定期换新对话防吃书
每累计入库满 **4 章**（可在 `init` 时自定义），`story commit` 与 `story status` 会自动提醒执行两步防吃书闭环：
```bash
# ① 打包第 1~4 章 + 世界观 + 人物立场 + 事实账本，新开一个干净对话交给“资深主编”严查矛盾、吃书、信息差穿帮与 OOC
styleforge story audit ./my_style_ws --start 1 --end 4
styleforge story audit ./my_style_ws --import-file audit_1_4_reply.md
# 导入后会自动为每个有问题的章节生成外科手术式返修 Prompt（story/audits/fix_chNNN_prompt.md）！

# ② 生成轻量「新对话防吃书交接包」，在 Gemini / Gem 中新开干净对话上传，彻底杜绝上下文过长导致的吃书与文风退化
styleforge story handoff ./my_style_ws --from-chapter 5
```

---

## 六大网文人机共创工作台命令速查（全部零 API 可运行）

| 模块 | 核心命令示例 | 解决的问题 |
| :--- | :--- | :--- |
| **1. 世界观 Wiki 设定库** | `styleforge wiki add-char / add-item / add-location / add-faction`<br>`styleforge wiki diff <ws> --chapter 5 --text ch05.md`<br>`styleforge wiki confirm <ws> --all`<br>`styleforge wiki recall <ws> --query ch06_outline.md` | 角色卡/道具损耗/地理移动耗时防吃书；每章动态状态变更待作者一键确认入库；按章按需召回命中词条 + 最近3章滑动窗口摘要 |
| **2. 三层大纲/伏笔/时间轴** | `styleforge outline scenes <ws> --chapter 6 --goal "带伤反杀"`<br>`styleforge outline hook <ws> --chapter 2 --summary "残玉秘密" --payoff 10`<br>`styleforge outline hook <ws> --chapter 10 --check-overdue`<br>`styleforge outline timeline <ws> --chapter 6 --in-story-time "第3天子时" --location "黑市" --event "反杀"` | 总纲→分卷→3~5个Scene细纲拆解；伏笔逾期未填坑自动提醒；现实章节号↔剧情内时间双线对照 |
| **3. 强可控写作与划词指令** | `styleforge edit scene <ws> --chapter 6 --scene-id S1 --visual 5 --dialogue 3 --action 5`<br>`styleforge edit golden-three <ws> --chapter 1 --genre system`<br>`styleforge edit hooks --text ch06.md`<br>`styleforge edit shortcut --action expand/de-ai/amplify --text draft.txt` | 分场景扩写滑块（画面感/对话/动作）；黄金三章与章末3版断章钩子；扩写/去AI味/情绪放大（更嚣张/压抑/搞笑/燃） |
| **4. 8大流派与1-3章快速克隆** | `styleforge edit genres`<br>`styleforge edit clone-author ch1.txt ch2.txt -o ./my_clone --genre mystery` | 内置玄幻/都市/悬疑/言情/轻小说/系统/无敌/无限8大流派模板；1~3章作者样章秒级克隆手机端短段排版与文风 |
| **5. 交稿前综合质检与合规** | `styleforge check <ws> --text ch06.md --platform fanqie` | 离线检测右手骨折却拔剑/已死角色诈尸/已耗道具复用/地理闪现 + 手机端砖块长段与连续1200字闷水预警 + 平台敏感词合规替换建议 |
| **6. 起名/快照回滚/发布导出** | `styleforge toolbox names --category person --style xianxia --count 10`<br>`styleforge toolbox titles --chapter 6 --keyword "供暖暗账"`<br>`styleforge toolbox snapshot <ws> --chapter 6 --rollback snap_001`<br>`styleforge toolbox publish ch06.md -o ch06_publish.txt` | 离线批量起名与吸睛标题备选；章节快照回滚（回滚前自动备份）与段落3版对比；一键去Markdown+全角首行缩进+精准计字导出 |

---

## 可选：Gemini API 全自动模式

如果你后续配置了 `GEMINI_API_KEY` 并安装了 `pip install -e ".[api]"`，可直接一键跑完全流程：

```bash
export GEMINI_API_KEY="your-key"

# 1. 一键全自动提炼 + 构建 Gemini Embedding + 导出 Gems 包
styleforge run-api /path/to/你的200万字小说.txt -o ./my_style_ws --style-name "冷峻克制笔法"

# 2. 两阶段 API 写作 + Context Caching + 未达标自动精修一轮 + LLM 盲测评审
styleforge compose ./my_style_ws --mode two-pass --outline outline.txt --api --use-cache --auto-revise --judge

# 3. 故事连载任意步骤同样支持 --api（如自动生成分支、自动每4章主编审校）
styleforge story branch ./my_style_ws --chapter 5 --api
styleforge story audit ./my_style_ws --start 1 --end 4 --api
```

