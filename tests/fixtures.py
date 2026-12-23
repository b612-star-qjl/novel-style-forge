"""Synthetic multi-chapter Chinese novel and simulated Gemini Web reply fixtures for testing."""

from __future__ import annotations

import zipfile
from pathlib import Path


def build_synthetic_novel_text() -> str:
    """Build a 12-chapter Chinese novel with clear early-vs-mature drift, entities, and 5 scene types."""
    chapters: list[str] = []

    # Early chapters (1-3): intentionally long, descriptive sentences and lower dialogue ratio
    early_body = (
        "暮春时节的细雨沿着青石屋檐缓缓滑落，在庭院中央那口布满苔藓的古井旁积起了一层泛着微光的浅水，"
        "远方天墟城的轮廓被厚重的晨雾遮掩得模模糊糊，几乎辨认不出高耸城楼上常年悬挂的青铜风铃。\n"
        "沈孤鸿独自站在青霜宗外门的长廊尽头，默默注视着廊下不断滴落的雨水，心中回想着三年前初入山门时师长曾反复叮嘱过的每一句规矩，"
        "那些漫长而沉闷的修行岁月如今看来虽然平淡无奇，却也让他养成了凡事三思而后行的稳重性情。\n"
        "不远处传来一阵缓慢而有节奏的脚步声，陆青衣撑着一把绘有云纹的油纸伞从竹林小径走出，"
        "她今天依旧穿着青霜宗内门弟子特有的素白长衫，腰间佩着一块从九霄阁带回来的温润玉佩，神情看上去比往常更加沉静。\n"
        "两人沿着湿滑的石阶一路向后山藏经阁走去，沿途只见薄雾缭绕在苍翠的松柏枝头，空气中弥漫着潮湿的泥土气息与淡淡的松针清香，"
        "顾长老早已在阁楼二层的窗前沏好了一壶新茶，正静静等候着他们前来汇报近期关于玄冥诀抄本流落民间的详细调查经过。\n"
    ) * 3

    for i in range(1, 4):
        chapters.append(f"第{i}章 雾锁青霜\n{early_body}")

    # Mature chapters (4-12): terse, punchy short sentences, high dialogue conflict, action, psychology, atmosphere, transition
    mature_blocks = [
        # dialogue_conflict
        (
            "茶凉了。沈孤鸿没碰。\n"
            "“名单呢？”陆青衣冷声道。\n"
            "“烧了。”沈孤鸿抬眼。\n"
            "“你敢？”陆青衣按住剑柄，“九霄阁要的是活口，不是灰！”\n"
            "“那你去问顾长老。”沈孤鸿嗤笑，“问问他，青霜宗的账，怎么算到了天墟城头上。”\n"
            "屋里静了一瞬。灯花爆开。\n"
            "“你在威胁我？”陆青衣反问。\n"
            "“谈交易罢了。”沈孤鸿起身，“条件你定，底线我划。”\n"
        ),
        # action_combat
        (
            "风骤然停了。瓦片碎裂。\n"
            "黑影扑下！刀光劈落。\n"
            "沈孤鸿暴退半步。拔剑。格挡。\n"
            "火星炸开！玄冥诀的劲力撞在石柱上，碎石四溅。\n"
            "来人拧身疾刺。剑锋擦颈而过。\n"
            "沈孤鸿反手一记横斩，逼退对手三尺。脚步未停。纵身跃上屋檐。\n"
            "血花落进泥水。那人冷哼，翻滚避开第二剑，转瞬没入暗巷。\n"
        ),
        # psychology
        (
            "他却没急着追。心头反而沉了下来。\n"
            "那一剑留了三分力。不是杀招，是试探。\n"
            "沈孤鸿顿了顿，索性收剑入鞘。念头转过三圈，疑点反倒更清晰。\n"
            "顾长老昨日才离山。今日天墟城就有人动用玄冥诀。巧合？他素来不信巧合。\n"
            "若陆青衣早已知情，她方才为何还要逼问名单？除非，九霄阁里也有人想借刀杀人。\n"
            "沉默良久。他只觉得掌心发冷。这局棋，终究还是落到了自己脚下。\n"
        ),
        # atmosphere
        (
            "夜色压得很低。寒风刮过天墟城的长街，吹得檐下灯火忽明忽暗。\n"
            "青石板覆着一层薄霜。残月隐在厚云后，只漏出几道惨白的光斑。\n"
            "街角无人。只有远方打更的梆子声，隔着冷雾一声声撞在空巷里。\n"
            "潮湿的腥味顺着风飘来，混着茶铺散尽的炭火余温，透着说不出的萧瑟。\n"
        ),
        # pacing_transition
        (
            "次日清晨，消息传开了。\n"
            "青霜宗外门封山三日。任何人不得进出。\n"
            "沈孤鸿推门走出客栈，顺手将那封未署名的信件塞进袖口。\n"
            "线索断在城西码头。他索性雇了辆旧马车，准备午后启程。\n"
            "临行前，顾长老派来的小童敲门送来一枚铁印。只留了一句话。\n"
            "“戌时三刻，旧渡口见。”\n"
        ),
    ]

    for i in range(4, 13):
        rotated = mature_blocks[(i - 4) % len(mature_blocks) :] + mature_blocks[: (i - 4) % len(mature_blocks)]
        body = "\n".join(rotated) * 2
        chapters.append(f"第{i}章 寒锋暗涌{i}\n{body}")

    return "\n\n".join(chapters)


def write_synthetic_epub(epub_path: Path, chapters: list[tuple[str, str]]) -> Path:
    """Create a valid minimal EPUB3 archive for stdlib parser verification."""
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""

    manifest_items = []
    spine_items = []
    for idx, _ in enumerate(chapters, start=1):
        manifest_items.append(f'<item id="ch{idx}" href="ch{idx}.xhtml" media-type="application/xhtml+xml"/>')
        spine_items.append(f'<itemref idref="ch{idx}"/>')

    opf_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>霜刃测试录</dc:title>
  </metadata>
  <manifest>
    {''.join(manifest_items)}
  </manifest>
  <spine>
    {''.join(spine_items)}
  </spine>
</package>"""

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        for idx, (title, body) in enumerate(chapters, start=1):
            paras = "".join(f"<p>{p}</p>" for p in body.split("\n") if p.strip())
            xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>{title}</title></head>
<body><h1>{title}</h1>{paras}</body>
</html>"""
            zf.writestr(f"OEBPS/ch{idx}.xhtml", xhtml)

    return epub_path


SIMULATED_MAP_REPLY_1 = """好的，以下是本批切片的微观文风解剖与逆向对照范文：

```json
{
  "batch_id": 1,
  "style_observations": [
    "冲突对话采用极短问答与动作插白交替，几乎省略多余情绪形容词，靠灯花爆开、按剑柄等物理细节承载压迫感。",
    "动作场面大量使用2~5字单句断拍（如'拔剑。格挡。'），大幅压缩逗号分句长度以制造凌厉速度感。"
  ],
  "anti_ai_contrasts": [
    "写谈判僵局时不写'空气仿佛凝固'，改写'屋里静了一瞬。灯花爆开。'用声响反衬寂静。",
    "写人物讥讽时不写'嘴角勾起一抹冷笑'，直接用简短反问与干脆的'嗤笑'带过。"
  ],
  "exemplars": [
    {
      "id": "B01-01",
      "scene_type": "dialogue_conflict",
      "tension": "high",
      "source_chapter": "第4章",
      "plain_skeleton": "两人在房间里谈判对质。女方质问男方名单在哪里，男方冷淡回答已经烧了。女方愤怒地威胁说上级要的是活口，男方反过来嘲讽她去问长辈账目问题，最后强硬表示这只是交易，底线由自己定。",
      "original_passage": "茶凉了。沈孤鸿没碰。\\n“名单呢？”陆青衣冷声道。\\n“烧了。”沈孤鸿抬眼。\\n“你敢？”陆青衣按住剑柄，“九霄阁要的是活口，不是灰！”\\n“那你去问顾长老。”沈孤鸿嗤笑，“问问他，青霜宗的账，怎么算到了天墟城头上。”\\n屋里静了一瞬。灯花爆开。\\n“你在威胁我？”陆青衣反问。\\n“谈交易罢了。”沈孤鸿起身，“条件你定，底线我划。”",
      "craft_notes": "开篇用'茶凉了。没碰。'六个字定调冷场；台词砍掉一切寒暄和心理说明；僵持瞬间用'灯花爆开'替代抽象心理描写。",
      "tags": ["冷峻对话", "谈判博弈", "短句压迫"]
    },
    {
      "id": "B01-02",
      "scene_type": "action_combat",
      "tension": "high",
      "source_chapter": "第5章",
      "plain_skeleton": "夜里突然有刺客从屋顶袭击主角。主角后退拔剑挡住劈砍，双方交手力量震碎石头。刺客再次刺向主角脖子，主角反手横砍逼退对方并跳上屋顶，刺客受伤后逃进暗巷。",
      "original_passage": "风骤然停了。瓦片碎裂。\\n黑影扑下！刀光劈落。\\n沈孤鸿暴退半步。拔剑。格挡。\\n火星炸开！玄冥诀的劲力撞在石柱上，碎石四溅。\\n来人拧身疾刺。剑锋擦颈而过。\\n沈孤鸿反手一记横斩，逼退对手三尺。脚步未停。纵身跃上屋檐。\\n血花落进泥水。那人冷哼，翻滚避开第二剑，转瞬没入暗巷。",
      "craft_notes": "全段几乎零形容词修饰，连续使用主谓极简短句切拍，靠动词连击和火花/血花视觉落点完成高燃动作推进。",
      "tags": ["凌厉动作", "短句断拍", "零形容词"],
    }
  ]
}
```
"""

SIMULATED_MAP_REPLY_2 = """```json
{
  "batch_id": 2,
  "style_observations": [
    "心理博弈段善用'却''索性''终究'等克制虚词推进推理，以设问句替代冗长内心剖白。",
    "环境渲染控制在四句以内，通过温度、霜雪、远方声响快速立起冷峻孤寂的氛围，绝不堆砌华丽辞藻。"
  ],
  "anti_ai_contrasts": [
    "写人物起疑时不写'心中掀起惊涛骇浪'，只写'心头反而沉了下来'与'掌心发冷'。"
  ],
  "exemplars": [
    {
      "id": "B02-01",
      "scene_type": "psychology",
      "tension": "medium",
      "source_chapter": "第6章",
      "plain_skeleton": "主角没有追击刺客，而是冷静思考刚才交手的破绽。他意识到对方留手只是试探，并且联想到长辈刚离开就有人使用特定武功，怀疑背后有内鬼借刀杀人，感到形势严峻。",
      "original_passage": "他却没急着追。心头反而沉了下来。\\n那一剑留了三分力。不是杀招，是试探。\\n沈孤鸿顿了顿，索性收剑入鞘。念头转过三圈，疑点反倒更清晰。\\n顾长老昨日才离山。今日天墟城就有人动用玄冥诀。巧合？他素来不信巧合。\\n若陆青衣早已知情，她方才为何还要逼问名单？除非，九霄阁里也有人想借刀杀人。\\n沉默良久。他只觉得掌心发冷。这局棋，终究还是落到了自己脚下。",
      "craft_notes": "用短句拆解逻辑链条，夹杂自问短句'巧合？'制造冷峻智感，收尾用触觉'掌心发冷'具象化危机。",
      "tags": ["冷峻推理", "心理博弈", "克制虚词"]
    },
    {
      "id": "B02-02",
      "scene_type": "atmosphere",
      "tension": "low",
      "source_chapter": "第7章",
      "plain_skeleton": "晚上天气很冷，刮着寒风，街上灯光昏暗，地上结了薄霜，月亮躲在云层后面。街上没有人，只有远处的打更声和潮湿的气味，显得非常萧瑟。",
      "original_passage": "夜色压得很低。寒风刮过天墟城的长街，吹得檐下灯火忽明忽暗。\\n青石板覆着一层薄霜。残月隐在厚云后，只漏出几道惨白的光斑。\\n街角无人。只有远方打更的梆子声，隔着冷雾一声声撞在空巷里。\\n潮湿的腥味顺着风飘来，混着茶铺散尽的炭火余温，透着说不出的萧瑟。",
      "craft_notes": "依次调度视觉（灯火/薄霜/光斑）、听觉（梆子声）、嗅觉（腥味/炭火余温），全段白描收束，克制抒情。",
      "tags": ["冷峻夜景", "多感官白描", "短段留白"]
    }
  ]
}
```
"""

SIMULATED_REDUCE_BIBLE = """# 《冷峻短句测试文风》文风圣经（纯文风 DNA 版）

## 一、叙述视角与信息披露策略
- 采用冷静克制的有限第三人称，镜头贴近角色动作与感官，严禁上帝视角长篇说教。
- 情绪一律藏在物理动作、停顿与简短反问之后，留白比例保持高位。

## 二、句法与节奏指纹（附量化硬指标）
- 句均字数严格贴近成熟期短促节奏，多用 4~12 字干脆短句切拍，关键冲突处允许 2~4 字单句成段。
- 逗号分句保持精炼呼吸感，杜绝冗长欧化长定语。

## 三、词汇质地与感官调度
- 高动词密度、极低形容词密度；环境渲染依次调用视觉、听觉、触觉/嗅觉白描。
- 适度运用“却、索性、终究、罢了、顿了顿”等克制功能词。

## 四、对话机制与动作插白
- 台词直指利益与立场，去寒暄化；对话间穿插极简小动作（抬眼、起身、按器物）替代“愤怒地说/冷静地说”。

## 五、五类典型场景切换手册
- 对话冲突：极短问答 + 声响/小动作制造冷场压迫。
- 动作紧张：主谓极简断句连击，以物理结果收尾。
- 心理博弈：逻辑短句拆解 + 单句反问 + 躯体冷感收束。
- 环境烘托：四句以内冷色调白描，绝不堆砌辞藻。
- 日常推进：时间点明快切换，章尾留一句冷硬钩子。

## 六、绝对红线：防串戏与去 AI 味禁忌表
- 严禁出现任何原著专名与体系词。
- 严禁出现“闪过一丝不易察觉”“空气仿佛凝固”“嘴角勾起一抹冷笑”“深吸一口气”“心中掀起惊涛骇浪”“五味杂陈”“总而言之”。
"""
