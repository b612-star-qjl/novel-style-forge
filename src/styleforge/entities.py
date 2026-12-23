"""Source-novel proper noun & IP entity extraction for anti-bleeding gates."""

from __future__ import annotations

import re
from collections import Counter

from styleforge.models import Chapter, EntityBlocklist

# Top ~160 common Chinese surnames for heuristic person-name boosting
COMMON_SURNAMES = set(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐"
    "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄"
    "和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁"
    "杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍"
    "虞万支柯昝管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉钮龚"
    "程嵇邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓"
    "牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙"
    "叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴鬱胥能苍双"
    "闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍郤璩桑桂濮牛寿通边扈燕冀郏浦尚农"
    "温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘"
    "匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空"
    "曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公上官欧阳司马夏侯"
    "诸葛东方皇甫尉迟公孙慕容宇文长孙令狐轩辕独孤南宫百里"
)

# Common non-name 2-3 character words that often precede speech/action verbs
NON_NAME_STOPWORDS = {
    "众人", "大家", "自己", "对方", "两人", "二人", "三人", "几人", "有人", "无人",
    "此人", "来人", "那人", "这人", "男人", "女人", "少年", "青年", "老者", "老人",
    "少女", "女子", "男子", "小孩", "孩子", "人们", "所有", "旁人", "外人", "敌人",
    "心里", "心中", "内心", "脑海", "脸上", "面上", "眼中", "眼里", "眸中", "口中",
    "嘴里", "手中", "手里", "身上", "脚下", "眼前", "身后", "身旁", "身边", "耳边",
    "声音", "嗓音", "目光", "眼神", "脸色", "神色", "神情", "表情", "眉头", "嘴角",
    "身形", "身影", "脚步", "双手", "拳头", "手指", "手臂", "身体", "呼吸", "心跳",
    "他们", "她们", "我们", "你们", "这里", "那里", "如今", "此刻", "此时", "顿时",
    "忽然", "突然", "接着", "随后", "然后", "片刻", "半晌", "良久", "终于", "已经",
    "只是", "不过", "但是", "然而", "虽然", "如果", "若是", "既然", "难道", "毕竟",
    "其实", "原来", "没有", "不是", "不知", "不能", "不敢", "不想", "不会", "不要",
    "怎么", "什么", "为什么", "如何", "似乎", "好像", "仿佛", "竟然", "居然", "果然",
    "连忙", "急忙", "立刻", "马上", "缓缓", "慢慢", "轻轻", "微微", "默默", "悄悄",
    "直接", "干脆", "索性", "再次", "一边", "一面", "同时", "顿时", "只见", "只听",
    "却见", "忽听", "忽见", "此时", "此刻", "这时", "那时", "今天", "明天", "昨天",
    "一夜", "一天", "一时", "一起", "一切", "一直", "一定", "一旁", "一声", "一句",
    "回头", "转身", "抬头", "低头", "点头", "摇头", "伸手", "抬手", "挥手", "皱眉",
    "开口", "起身", "坐下", "站起", "走来", "走去", "离开", "进来", "出去", "回来",
    "明白", "知道", "觉得", "以为", "发现", "看到", "听到", "想到", "感到", "希望",
    "脸色", "情绪", "语气", "话音", "话语", "问题", "事情", "消息", "情况", "结果",
    "时候", "时间", "地方", "世界", "天地", "空气", "四周", "周围", "房间", "大厅",
    "屋内", "门外", "窗外", "街头", "路上", "远处", "近处", "空中", "地上", "水面",
}

GENERIC_WORLD_STOPWORDS = {
    "地方", "国家", "世界", "方法", "功夫", "丹药", "剑法", "刀法", "拳法", "阵法",
    "山峰", "城镇", "村庄", "将军", "大臣", "时候", "方面", "境界", "家族", "王朝",
    "军队", "府邸", "宫殿", "宗门", "门派", "学院", "山谷", "岛屿", "深渊", "森林",
    "街道", "房间", "庭院", "客栈", "酒楼", "茶楼", "城墙", "城门", "山脉", "血脉",
    "经脉", "功法", "秘术", "法术", "神通", "灵丹", "仙丹", "丹炉", "宝剑", "长剑",
    "大刀", "长枪", "长刀", "铁剑", "木剑", "手印", "脚印", "掌印", "指印", "大殿",
    "偏殿", "内殿", "正殿", "后院", "前院", "小院", "内院", "外院", "皇宫", "王宫",
    "地宫", "冷宫", "东宫", "后宫", "官府", "衙门", "军营", "大军", "敌军", "友军",
    "禁军", "侍卫", "护卫", "亲卫", "暗卫", "铁卫", "帝国", "王国", "古国", "大国",
    "小国", "邻国", "本国", "他国", "异界", "外界", "人间界", "修仙界", "武林",
    "江湖", "天下", "人间", "世间", "凡间", "初期", "中期", "后期", "巅峰", "大成",
    "圆满", "前期", "晚期", "时期", "日期", "星期", "假期", "学期", "预期", "近期",
    "长期", "短期", "一重", "二重", "三重", "四重", "五重", "六重", "七重", "八重",
    "九重", "十重", "一阶", "二阶", "三阶", "四阶", "五阶", "六阶", "七阶", "八阶",
    "九阶", "高阶", "低阶", "中阶", "台阶", "石阶", "木阶", "前辈", "后辈", "晚辈",
    "宗主", "掌门", "长老", "师兄", "师姐", "师弟", "师妹", "师父", "师傅", "弟子",
    "门主", "阁主", "殿主", "城主", "谷主", "庄主", "盟主", "教主", "族长", "家主",
    "院长", "楼主", "公子", "小姐", "姑娘", "大人", "先生", "老板", "队长", "老祖",
    "圣女", "圣子", "道友", "殿下", "陛下", "王爷", "太子", "公主", "皇后", "皇帝",
    "仙界", "魔界", "妖界", "鬼界", "冥界", "神界", "灵界", "下界", "上界", "各界",
    "全城", "满城", "入城", "出城", "进城", "京城", "皇城", "王城", "古城", "边城",
    "小城", "大城", "石城", "空城", "孤城", "死城", "全村", "全镇", "小镇", "古镇",
    "山村", "渔村", "村庄", "全军", "三军", "中军", "前军", "后军", "援军", "叛军",
    "官军", "义军", "海军", "陆军", "空军", "将军", "领军", "进军", "撤军", "行军",
    "驻军", "大阵", "剑阵", "杀阵", "法阵", "幻阵", "迷阵", "护阵", "破阵", "布阵",
    "阵眼", "内功", "外功", "轻功", "武功", "气功", "神功", "魔功", "邪功", "心法",
    "剑诀", "刀诀", "心诀", "口诀", "法诀", "秘诀", "灵药", "草药", "毒药", "解药",
    "良药", "麻药", "伤药", "丹药", "药材", "灵符", "符箓", "血族", "魔族", "妖族",
    "人族", "神族", "龙族", "古族", "皇族", "贵族", "宗族", "氏族", "全族", "灭族",
    "本朝", "前朝", "历朝", "当朝", "盛朝", "古朝", "上朝", "退朝", "早朝", "临朝",
    "有司", "上司", "下司", "公司", "总司", "分司", "各司",
}

SPEAKER_VERB_RE = re.compile(
    r"(?:^|[\n，,。！？!?：:；;“”「」『』\s])"
    r"([\u4e00-\u9fff]{2,3})"
    r"(?:冷声道|沉声道|轻声道|低声道|大声道|淡淡道|微笑道|冷笑道|嗤笑道|笑道|叹道|喝道|怒道|问道|答道|说道|道[：:，,]|"
    r"开口|皱眉|皱了皱眉|微微一笑|冷哼|嗤笑|反问|冷声|沉声|抬眼|抬头|抬起头|转身|转过身|起身|摇头|摇了摇头|点头|点了点头|"
    r"看着|看了看|盯着|挥了挥手|按住|拔剑|拔刀|暴退|反手|顿了顿|推门|独自|没碰|收剑)"
)

TITLE_PERSON_RE = re.compile(
    r"([\u4e00-\u9fff]{1,2})"
    r"(师兄|师姐|师弟|师妹|长老|掌门|宗主|公子|姑娘|前辈|大人|将军|队长|先生|老祖|道友|殿下|王爷|阁主|城主)"
)

WORLD_SUFFIX_CHARS = "宗派阁殿宫谷盟教庄楼院府城镇州域界岛峰渊诀功术阵印丹符境脉族司卫"
WORLD_SUFFIX_RE = re.compile(
    rf"([\u4e00-\u9fff]{{2,3}}[{WORLD_SUFFIX_CHARS}])"
)

# Leading/internal function characters that should not start a proper noun
BAD_PREFIX_CHARS = set("这那其各每全本该他她它我你在从向往到于与和及或但而却便就只又再已将把被让叫给为以因由对的了着过是有不没也还都刚曾正要能会想看听问说走来去出入上下左右大小长短前后高低")
BAD_NAME_CHARS = set("的了着过是在有不没也还都将把被让向从于与和及或但而却便就只又再已")


def _try_jieba_entities(text: str) -> tuple[Counter[str], Counter[str]] | None:
    try:
        import jieba.posseg as pseg  # type: ignore
    except ImportError:
        return None

    chars: Counter[str] = Counter()
    world: Counter[str] = Counter()
    for word, flag in pseg.cut(text):
        w = word.strip()
        if len(w) < 2 or len(w) > 5 or not re.fullmatch(r"[\u4e00-\u9fff]+", w):
            continue
        if flag == "nr" and w not in NON_NAME_STOPWORDS:
            chars[w] += 1
        elif flag in ("ns", "nt", "nz") and w not in GENERIC_WORLD_STOPWORDS:
            world[w] += 1
    return chars, world


def extract_entity_blocklist(
    chapters: list[Chapter],
    max_characters: int = 80,
    max_world_terms: int = 100,
) -> EntityBlocklist:
    """Extract high-frequency source-novel characters and world terms to prevent IP bleeding."""
    full_text = "\n".join(ch.text for ch in chapters)
    total_chars = sum(ch.char_count for ch in chapters) or len(full_text)

    # Scale minimum occurrence threshold smoothly from short test fixtures to 2M-word novels
    min_char_hits = max(2, min(8, total_chars // 80000 + 2))
    min_world_hits = max(2, min(10, total_chars // 60000 + 2))

    char_counter: Counter[str] = Counter()
    world_counter: Counter[str] = Counter()
    method = "heuristic"

    # 1. Speaker/action subject heuristic
    for m in SPEAKER_VERB_RE.finditer(full_text):
        cand = m.group(1)
        if cand in NON_NAME_STOPWORDS or cand[0] in BAD_PREFIX_CHARS or any(ch in BAD_NAME_CHARS for ch in cand):
            continue
        weight = 2 if (cand[0] in COMMON_SURNAMES or cand[:2] in COMMON_SURNAMES) else 1
        char_counter[cand] += weight

    # 2. Surname + title anchored names (e.g., "顾长老", "沈清歌姑娘")
    for m in TITLE_PERSON_RE.finditer(full_text):
        stem, title = m.group(1), m.group(2)
        if stem in NON_NAME_STOPWORDS or stem[0] in BAD_PREFIX_CHARS or any(ch in BAD_NAME_CHARS for ch in stem):
            continue
        # For 1-char surname + title (e.g. 顾长老), verify first char is a known surname
        if len(stem) == 1 and stem not in COMMON_SURNAMES:
            continue
        full_title = stem + title
        if full_title not in GENERIC_WORLD_STOPWORDS and len(full_title) >= 3:
            char_counter[full_title] += 2
        if len(stem) >= 2 and stem not in NON_NAME_STOPWORDS:
            char_counter[stem] += 1

    # 3. Domain-suffix world/faction/location/skill terms (works cleanly on unsegmented Chinese)
    raw_world: Counter[str] = Counter()
    for m in WORLD_SUFFIX_RE.finditer(full_text):
        term = m.group(1)
        # Try 3-char and 4-char suffix stems cleanly, stripping any bad leading function char
        candidates_to_add = [term]
        if len(term) == 4:
            candidates_to_add.append(term[1:])
        for cand in candidates_to_add:
            if len(cand) < 3:
                continue
            if cand in GENERIC_WORLD_STOPWORDS or cand in NON_NAME_STOPWORDS:
                continue
            if cand[0] in BAD_PREFIX_CHARS or any(ch in BAD_NAME_CHARS for ch in cand):
                continue
            # Exclude character titles/names ending in 阁/城/长老 etc.
            if cand[-2:] in ("长老", "宗主", "阁主", "城主", "掌门", "公子", "姑娘"):
                continue
            raw_world[cand] += 1

    # Deduplicate overlapping 4-char vs 3-char substrings: prefer the more frequent / cleaner stem
    for cand, cnt in raw_world.items():
        if cnt < min_world_hits:
            continue
        if len(cand) == 4 and raw_world.get(cand[1:], 0) >= cnt:
            # 3-char inner stem appears at least as often -> 4th leading char is accidental context
            continue
        world_counter[cand] += cnt

    # 4. Optional jieba enhancement (sample up to 400k chars for speed on 2M-word novels)
    jieba_sample = full_text[:400_000]
    jieba_res = _try_jieba_entities(jieba_sample)
    if jieba_res is not None:
        method = "jieba+heuristic"
        j_chars, j_world = jieba_res
        for k, v in j_chars.items():
            if v >= min_char_hits and k not in NON_NAME_STOPWORDS:
                char_counter[k] += v
        for k, v in j_world.items():
            if v >= min_world_hits and k not in GENERIC_WORLD_STOPWORDS:
                world_counter[k] += v

    # Count actual occurrences in full_text for clean reporting and prune spurious hits
    final_chars: list[tuple[str, int]] = []
    for cand, score in char_counter.most_common(max_characters * 3):
        if score < min_char_hits:
            continue
        if cand in NON_NAME_STOPWORDS or cand in GENERIC_WORLD_STOPWORDS:
            continue
        # If no surname match and only 2 chars, require higher score
        if (
            cand[0] not in COMMON_SURNAMES
            and cand[:2] not in COMMON_SURNAMES
            and score < min_char_hits * 2
        ):
            continue
        exact_cnt = full_text.count(cand)
        if exact_cnt >= min_char_hits:
            final_chars.append((cand, exact_cnt))
        if len(final_chars) >= max_characters:
            break

    char_set = {c for c, _ in final_chars}
    final_world: list[tuple[str, int]] = []
    for cand, _ in world_counter.most_common(max_world_terms * 3):
        if cand in char_set or cand in GENERIC_WORLD_STOPWORDS or cand in NON_NAME_STOPWORDS:
            continue
        exact_cnt = full_text.count(cand)
        if exact_cnt >= min_world_hits:
            final_world.append((cand, exact_cnt))
        if len(final_world) >= max_world_terms:
            break

    final_chars.sort(key=lambda x: (-x[1], x[0]))
    final_world.sort(key=lambda x: (-x[1], x[0]))

    return EntityBlocklist(
        character_names=final_chars,
        world_terms=final_world,
        extraction_method=method,
    )
