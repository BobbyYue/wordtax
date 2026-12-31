"""Explain measured fields without adding judgments, thresholds, or scoring inputs."""
import math


VERSION = 1
LENGTHS = {"sentence_zh": ("中文或混写句", "字符"), "sentence_en": ("英文句", "词"),
           "paragraph": ("正文段", "字符"), "list": ("列表项", "字符"), "cell": ("非空表格格", "字符")}
SEMANTIC = {
    "grammar": ("句", "有确认句法问题"),
    "copyediting": ("文字块", "有确认编校错误"),
    "semantic_repetition": ("句", "有确认的无效近义重复"),
    "coherence": ("文字块", "有确认的衔接或逻辑缺口"),
    "modifier_chains": ("句", "有确认的修饰关系负担"),
    "removable_units": ("文字块", "确认整块可删"),
    "information_value": ("句", "对读者任务有贡献"),
    "claim_support": ("外部事实命题", "已有证据支持"),
    "term_adequacy": ("必要概念", "解释正确、充分且及时"),
    "opening_appeal": ("开头单元", "有符合文体的阅读线索"),
    "visual_obstacles": ("文字块", "有确认的实页阅读障碍"),
    "professional_checks": ("项适用专业检查", "通过"),
}
LANGUAGE = {"zh_char": ("汉字", "字表"), "en_word": ("英文词", "词表"), "zh_words": ("中文词", "词表")}
HUMAN = {"human", "human_comprehension", "human_completion", "human_locating", "human_effort",
         "human_continuation", "human_delayed_recall", "human_preference", "human_rework"}
GEOMETRY = {"screen_chars", "block_lines", "screens", "line_chars", "spacing"}
SEVERITY = {"critical": ("关键判断问题", 55), "material": ("实质问题", 70), "minor": ("局部问题", 85)}


def num(value):
    if value is None:
        return "未测"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite displayed metric")
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def count(values, key):
    return values.get(key, 0) or 0


def pack(result, meaning, action, status, kind="observation"):
    return {"result": result, "meaning": meaning, "action": action, "status": status, "kind": kind}


def is_complete(row):
    if "execution_complete" in row:
        return row["execution_complete"] is True
    value = row.get("values")
    return (row["state"] == "not_applicable" or row["state"] != "unmeasured" and isinstance(value, dict)
            and not any(value.get(key) for key in ("pending", "uncertain", "unreviewed", "missing_records",
                                                   "unchecked", "unassessed"))
            and value.get("complete") is not False)


def _explain(row, context):
    key, value = row["id"], row.get("values")
    if row["state"] == "not_applicable":
        if key in HUMAN:
            return pack("本轮未安排真人实验。", "本项不在本轮 AI 预评范围内，没有生成真人表现数据。",
                        "需要判断真人理解或阅读体验时，再安排实际参与者。", "不适用", "excluded")
        if key in GEOMETRY or key == "visual_obstacles":
            reason = "写前范围不评价实际页面，或没有适用的页面对象。"
        elif key == "readability":
            reason = "本轮文本不在已实现的纯英文公式范围内，或没有适用英文句。"
        elif key == "opening_appeal":
            reason = "本轮不走文学或创意开头的检查路径。"
        elif key == "opening":
            reason = "本轮不要求功能性开头的必答位置检查。"
        else:
            reason = "本次范围没有该项适用对象；不是取得了满分结果。"
        return pack("本轮不适用。", reason, "无需为这项补造内容或数据。", "不适用", "excluded")
    if value is None or row["state"] == "unmeasured":
        if key in GEOMETRY:
            return pack("缺少足够的原页逐行测量数据，尚不能计算。", "没有用字数或截图数量换算页面密度和屏数。",
                        "需要这一判断时，补采同修订原页的实际行框、视口和必要展开状态。", "缺数据", "missing")
        if key in HUMAN:
            return pack("缺少实际参与者记录。", "AI 标注不能代替真人理解、续读或用时。",
                        "按已确定的任务与观察协议补实际记录。", "缺数据", "missing")
        label = {"function_words": "完整词性标注", "zh_words": "完整分词和词表或词频",
                 "zh_char": "适用字表", "en_word": "适用英文词表", "readability": "完整的逐词音节",
                 "terms": "必须解释的术语清单", "sources": "逐项主张及其来源",
                 "quotes": "逐项引文及原件", "numbers": "逐项数字及其来源"}.get(key, "完整检查记录")
        action = row.get("missing", {}).get("action") or row.get("next") or "补齐这项输入后再计算，保留现有记录。"
        return pack(f"缺少{label}，本轮尚未得到结果。", "未测不是零问题，也不是已确认出错。",
                    action, "缺数据", "missing")
    status = "已计算" if is_complete(row) else "已有部分结果"
    if key == "text":
        return pack(f"计入 {num(value['characters'])} 个非空白字符，其中汉字出现 {num(value['han_characters'])} 次；另识别 {num(value['english_words'])} 个英文词。",
                    "字符量与英文词数是不同单位，不能相加；文字多寡本身不说明内容价值。",
                    "是否精简应看哪些内容对当前读者没有作用。", status)
    if key in LENGTHS:
        label, unit = LENGTHS[key]
        return pack(f"统计 {num(value['count'])} 个{label}；长度中位数 {num(value['median'])} {unit}，最长 {num(value['max'])} {unit}。",
                    "这是长度分布，未仅凭长度确认难读；平均值和 P90 等完整计算值见展开明细。",
                    f"需要排查阅读困难时，先查看最长{label}的主体、条件和关系是否清楚。", status)
    if key == "repetition":
        return pack(f"在 {num(value['sentences'])} 个句单元中，发现 {num(value['repeated'])} 次与前句完全重复的后续出现。",
                    "计数保留每组首句；有用途的提醒、引用或文学复现仍可保留，近义重复另查。",
                    "对照前后文确认重复是否有独立作用，再决定删留。", status)
    if key in {"attention", "defensive"}:
        n = value["occurrences"]
        name = "词语提示" if key == "attention" else "限定或否定表达"
        return pack(f"发现 {num(n)} 处{name}候选。", "字面命中只定位复核，尚未把这些位置判成错误或多余表达。",
                    "查看原句的实际作用；限定表达最终删留见“限定或否定表达的复核”。" if key == "defensive" else
                    "对照原句是否空泛、重复或有必要，再作判断。", status, "candidate")
    if key in LANGUAGE:
        if key == "zh_words" and value.get("reference_mode") == "frequency":
            return pack(f"分词得到 {num(value['denominator'])} 个词次；{num(value['known'])} 次查得词频，其中 {num(value['low'])} 次低于本轮筛查起点，另 {num(value['unknown'])} 次未查得。",
                        "低频比例只用查得词频的词次作分母。低频和未收录都不能直接当成读者不认识。",
                        "优先核对低频或未收录词是否为必要术语，以及首次需要它时有没有解释。", status, "candidate")
        label, reference = LANGUAGE[key]
        return pack(f"{num(value['denominator'])} 个{label}出现中，{num(value['outside'])} 次不在本次{reference}内，涉及 {num(value['unique'])} 种不同写法。",
                    "这是相对于所选版本的收录情况，不是生僻率或读者不认识的比例。",
                    "结合读者背景检查表外候选；熟悉的人名和专业词可保留。", status, "candidate")
    if key == "terms":
        n, ok = value["denominator"], value["explained"]
        return pack(f"登记 {num(n)} 个必须解释的术语；{num(ok)} 项在首次出现的同一文字块登记了后续说明，{num(n-ok)} 项未满足这项位置要求。",
                    "未命中可能是解释放在别处，不等于该词没有解释或读者看不懂；准确性和及时性另由概念解释检查判断。",
                    "检查未命中的首次使用处：就地补一句，或提供清楚可达的解释入口；不要只为提高比例搬动内容。", status, "candidate")
    if key in {"names", "delimiters"}:
        subject = "非标准名称写法" if key == "names" else "未配对或顺序错配的括号"
        return pack(f"命中 {num(value['occurrences'])} 处{subject}提示。",
                    "名称仍需确认是否同一对象。" if key == "names" else "括号提示不等于病句，公式和引用要结合原文核对。",
                    "有命中时查看原位置；确认确实写错再修改。", status, "candidate")
    if key == "sources":
        return pack(f"{num(value['denominator'])} 条需证据的登记主张中，{num(value['bound'])} 条已绑定可读来源。",
                    "绑定证明来源可读且有对应记录，不等于来源足以支持结论；未绑定项仍在总数内。",
                    "优先补齐影响核心结论的原始来源；主张支持程度另查。", status)
    if key == "quotes":
        return pack(f"{num(value['denominator'])} 条需直接引文的主张中，{num(value['matched'])} 条能在绑定原件中找到准确引文。",
                    "找到原话与正确理解原话是两回事；派生计算另列，不混入直接引文的分母。",
                    "补缺失原件或准确引文，再核对对象、范围和结论强度。", status)
    if key == "numbers":
        n, matched, pending = value["denominator"], value["matched"], count(value, "pending")
        mismatch = n - matched - pending
        text = f"{num(n)} 个需来源的数字字段中，{num(matched)} 个已与来源字面对齐，{num(pending)} 个待核"
        if mismatch:
            text += f"，另 {num(mismatch)} 个与已登记来源不同"
        return pack(text + "。", "待核不是已确认错误；字面对齐也不证明对象、分母、单位和时间范围一致。",
                    "优先补影响核心判断的数字出处；有已确认差异时核对原字段和统计口径。", status)
    if key == "numeric_consistency":
        return pack(f"登记或识别 {num(value['eligible'])} 项算式；{num(value['matched'])} 项计算一致，{num(value['mismatched'])} 项不一致，{num(value['undefined'])} 项分母为零，{num(value['pending'])} 项待补。",
                    "只证明这些算式的算术关系；输入来源、单位及业务推论仍需各自的证据。",
                    "先处理不一致、除零和缺操作数的项目；算术通过的项目无需为了评分重写。", status)
    if key == "dates":
        return pack(f"登记 {num(value['checked'])} 项日期；{num(value['invalid'])} 项日历值错误，{num(count(value, 'unsupported'))} 项格式尚不能解析。",
                    "格式待核不能当非法日期；合法日期也不能证明事件确实发生。",
                    "修正已确认日历错误，为相对日期或特殊格式补时间参照。", status)
    if key == "date_order":
        return pack(f"{num(value['denominator'])} 条先后约束中，{num(value['conflicts'])} 条冲突，{num(value['unchecked'])} 条尚不可比较。",
                    "区间重叠、日期未解析或时区不明确时保留待核，不猜测顺序。",
                    "对照冲突事件的时间；必要时补日期精度或时区。", status)
    if key == "opening":
        return pack(f"{num(value['denominator'])} 项关键问题中，{num(value['covered'])} 项的完整答案位于本次登记的开头范围内。",
                    "这是答案位置，不是读者在 30 秒内正确理解的比例。",
                    "把开头需要承担的判断和决定性条件放到一起；理解效果看原始读者回答。", status)
    if key in GEOMETRY:
        parts = []
        for page in value:
            state = "默认页" if page["state"] == "default" else "展开页"
            if key == "screen_chars":
                text = ("首屏未观测" if page["first"] is None else f"首屏 {num(page['first'])} 字符")
                text += f"，已观测屏的中位数 {num(page['median'])} 字符，最高 {num(page['max'])} 字符"
            elif key == "block_lines":
                text = f"已观测文字块最长 {num(page['max'])} 个实际显示行"
            elif key == "screens":
                text = f"当次内容高度约为视口高度的 {num(page['screens'])} 倍"
            elif key == "line_chars":
                text = f"每实际显示行的字符中位数 {num(page['median'])}，最长 {num(page['max'])}"
            else:
                paragraph = ("没有适用段落边界" if page.get("spacing_complete") and page["paragraph_ratio_median"] is None else
                             "段间空白尚未测得" if page["paragraph_ratio_median"] is None else
                             f"段间空白/行高的中位数 {num(page['paragraph_ratio_median'])}")
                text = f"行高/字号的中位数 {num(page['line_ratio_median'])}；{paragraph}"
            if not page.get("capture_complete"):
                text += "；采集不完整"
            parts.append(state + "：" + text)
        return pack("；".join(parts) + "。", "这些值只描述实际采集范围；没有通用的数字界线可以直接判定读者疲劳。",
                    "在实际页面检查拥挤、分组和留白；缺采集时先补缺口，不用估算替代。", status)
    if key == "defensive_review":
        n, reviewed, d, pending = (count(value, k) for k in ("candidates", "reviewed", "confirmed_unnecessary", "pending"))
        return pack(f"{num(n)} 处限定或否定表达候选，已复核 {num(reviewed)} 处；确认多余 {num(d)} 处，待核 {num(pending)} 处。",
                    "结论只覆盖当前筛查候选；确认多余为零也不能证明全文没有其他冗余。",
                    "保留必要否定、证据边界和教学引句；只删除已确认且可定位的多余表达。", status)
    if key == "function_words":
        return pack(f"{num(value['denominator'])} 个已标词性词元中，功能词标签命中 {num(value['function'])} 次，介词类标签命中 {num(value['preposition'])} 次。",
                    "没有经校准的比例说明多少才算好。两类可重叠，英文标签也含非介词用法；不据此确认表达问题。",
                    "仅在具体句子关系不清时结合标签定位；没有实际阅读障碍就不为降低比例改写。", status)
    if key in SEMANTIC:
        unit, predicate = SEMANTIC[key]
        n, checked, excluded = count(value, "eligible"), count(value, "checked"), count(value, "excluded")
        denominator, pending, unreviewed = count(value, "denominator"), count(value, "uncertain"), count(value, "unreviewed")
        positive = "passed" if key in {"information_value", "claim_support", "term_adequacy", "opening_appeal", "professional_checks"} else "issues"
        result = f"列入 {num(n)} 个{unit}，已标注 {num(checked)} 个"
        if excluded:
            result += f"，其中 {num(excluded)} 个有理由不适用"
        result += f"；{num(denominator)} 个已标适用单元中，{num(count(value, positive))} 个{predicate}"
        if pending or unreviewed:
            result += f"，{num(pending)} 个待定，{num(unreviewed)} 个未标注"
        meanings = {
            "grammar": "按错误句计，不是按错误个数计；一句多错仍只计一个错误句。",
            "copyediting": "按有错文字块计，另保留去重错误位置；风格偏好不算错误。",
            "semantic_repetition": "只有已确认不增加作用的后续重复才计问题，必要复现可保留。",
            "removable_units": "必须整块删除后仍不损失事实、推理、导航或文学作用，才算可删。",
            "information_value": "贡献可来自解释、示例、导航和文学作用，不只来自新增事实。",
            "claim_support": "这是有原件支持的命题判断；待核仍在已标适用分母内，不当作已证伪。",
            "term_adequacy": "检查解释的含义、充分性与使用时机，不只检查是否就地出现。",
            "visual_obstacles": "仅对实际观察到的呈现作判断；未取得原页的块不能假定没有障碍。",
            "professional_checks": "题目数量是检查记录，不是内容质量百分制。",
        }
        meaning = meanings.get(key, "计数来自逐项原文标注，复算正确不代表语义判断天然客观。")
        action = "先补未查和待定项，再按已确认问题的原文位置与改法处理。"
        if not pending and not unreviewed and positive == "issues" and not count(value, "issues"):
            action = "本轮已查范围未确认这类问题，不为改善统计值额外改写。"
        return pack(result + "。", meaning, action, status, "review")
    if key in {"voice", "structure_roles"}:
        mapping = ({"active": "纯主动", "passive": "纯被动", "mixed": "混合", "other": "其他"} if key == "voice" else
                   {"prose": "正文", "heading": "标题", "list": "列表", "cell": "表格格", "dialogue": "对话",
                    "verse": "诗行单元", "stanza": "诗节单元", "other": "其他"})
        result = "、".join(name + " " + num(count(value.get("categories", {}), k)) for k, name in mapping.items())
        return pack(result + f"；待定 {num(count(value, 'uncertain'))} 个。",
                    "纯主动和纯被动才进入被动比例，没有通用优选比例。" if key == "voice" else
                    "各角色说明文章组成，没有一种角色占比越高就越好。",
                    "结合当前任务决定焦点和结构，不为改变类别比例机械改写。", status)
    if key == "structure_units":
        return pack(f"识别标题 {num(count(value, 'heading'))}、正文段 {num(count(value, 'paragraph'))}、列表项 {num(count(value, 'list'))}、非空表格格 {num(count(value, 'cell'))}。",
                    "这是显式结构的数量，软换行不另算段，也不是实际显示行数。",
                    "检查读者能否定位内容和理解关系，不追求固定的结构数量。", status)
    if key == "tense":
        return pack(f"{num(count(value, 'denominator'))} 个已标适用事件命题中，{num(count(value, 'passed'))} 个时间和状态表达一致，{num(count(value, 'issues'))} 个有确认问题，{num(count(value, 'uncertain'))} 个待定。",
                    "语言前后一致不证明历史事件已发生；合理时态或体貌切换可保留。",
                    "按事件的时间参照、完成状态和条件修正，不要求全文同一时态。", status, "review")
    if key == "event_facts":
        return pack(f"登记 {num(value['eligible'])} 项历史事件；{num(value['checked'])} 项已绑定证据，{num(value['pending'])} 项待核。",
                    "只是证据绑定进度，真实性仍需核对原件；计划、示例和虚构不混入。",
                    "补实际事件记录，不用当前实现或语言一致倒证历史。", status)
    if key in {"reader_tasks", "all_required_answers"}:
        label = "关键问题" if key == "reader_tasks" else "全部必答问题"
        return pack(f"{num(value['denominator'])} 项{label}中，{num(value['met'])} 项完成、{num(value['partial'])} 项部分完成、{num(value['failed'])} 项失败、{num(value['unassessed'])} 项未评。",
                    "依据独立 AI 读者原答和正文支持核对；不是成功读者人数比例，也不直接换算成百分制。",
                    "优先补齐未完成关键问题所需的答案、条件和依据，保留必要的不确定性。", status, "outcome")
    if key == "material_findings":
        return pack(f"按问题编号去重，确认关键判断问题 {num(value['critical'])} 项、实质问题 {num(value['material'])} 项。",
                    "同一根因命中多项指标仍算同一问题；问题数量本身不逐项扣分。",
                    "先处理破坏关键判断的问题，再处理实质修改。", status, "outcome")
    if key == "reading_burden":
        return pack(f"确认 {num(value['barriers'])} 项阅读障碍、{num(value['extra_burden'])} 项额外寻找或拼接负担；{len(value.get('pending_paths', []))} 条阅读路径待核。",
                    "按独立问题编号计数，路径数不当问题数；必要推理或文学慢读不自动算额外负担。",
                    "查看读者在哪一步被阻断或需要回找，先修必要路径。", status, "outcome")
    if key == "readability":
        return pack(f"按同范围 {num(value['words'])} 个英文词、{num(value['sentences'])} 个句单元及 {num(value['syllables'])} 个音节，算得 Flesch Reading Ease {num(value['score'])}。",
                    "公式分不是写作质量分或理解率，不套用于中文或混写，也不强行截成 0–100。",
                    "结合英文目标读者看长句和多音节词的实际作用，不为追分机械替换。", status)
    if key in HUMAN:
        n = value.get("participants")
        if key == "human":
            result = f"已完成 {num(value.get('completed_methods'))}/{num(value.get('methods'))} 类真人测量；各类结果分别记录。"
        elif key in {"human_comprehension", "human_delayed_recall"}:
            result = f"{num(value['denominator'])} 个冻结答题槽位中，{num(value['correct'])} 个答对；{num(value['unanswered'])} 个明确未答，{num(value.get('missing_slots'))} 个缺记录。"
        elif key == "human_completion":
            result = f"{num(value['denominator'])} 位已开始者中，{num(value['completed'])} 位完成冻结任务。"
        elif key == "human_locating":
            result = f"{num(value['denominator'])} 位已开始者中，{num(value['success'])} 位成功定位；有用时记录的成功者中位用时 {num(value['median_seconds'])} 秒。"
        elif key == "human_effort":
            result = f"收到 {num(value['n'])} 人的 1–7 费力评分，中位数 {num(value['median'])}，范围 {value['range']}。"
        elif key == "human_continuation":
            result = f"{num(value['eligible'])} 位适用者中，{num(value['continued'])} 位在约定窗口实际继续阅读。"
        elif key == "human_preference":
            result = f"实际盲评中胜 {num(value['win'])}、平 {num(value['tie'])}、负 {num(value['loss'])}；另 {num(value['unassessable'])} 次不可判断。"
        else:
            result = f"{num(value['denominator'])} 位已开始者中，{num(value['completed'])} 位完成返工；完成组主动用时中位数 {num(value['median_active_seconds'])} 秒。"
        return pack(result, "这些是实际观测，须结合写前协议、样本量和缺记录解释；没有通用质量达标线。",
                    "按事前约定目标判断，不混淆成功率、自报费力、偏好与理解。", status, "human")
    raise ValueError("Missing reader interpretation for metric: " + key)


def explain(row, context=None):
    context = context or {}
    result = _explain(row, context)
    result["metric_id"], result["version"] = row["id"], VERSION
    if result["kind"] in {"missing", "excluded"}:
        result["score_effect"] = ("本轮未对这项计分。" if result["kind"] == "excluded" else
                                 "这项缺测限制可确认的范围；是否阻断总分取决于缺口是否影响关键任务。")
    else:
        findings = {f["id"]: f for f in context.get("findings", [])}
        links = [findings[fid] for fid in row.get("finding_ids", []) if fid in findings]
        links = [f for f in links if f.get("severity") in SEVERITY]
        if links:
            worst = min(links, key=lambda f: SEVERITY[f["severity"]][1])
            label, ceiling = SEVERITY[worst["severity"]]
            description = worst.get("root_cause") or worst.get("impact") or label
            result["score_effect"] = f"关联 {worst['id']}：{description}。其{label}对应总分上限 {ceiling}，同一问题不重复扣分。"
            result["action"] = worst.get("recommendation") or result["action"]
        elif row["id"] in {"reader_tasks", "all_required_answers"}:
            decision = context.get("score_decision") or context.get("decision") or {}
            matrix = decision.get("matrix_score")
            result["score_effect"] = ("任务完成状态进入档位判断" + (f"，本次对应基础档 {matrix}" if matrix is not None else "") +
                                      "；不能把完成比例直接乘以 100。")
        elif row["id"] == "defensive_review" and not count(row["values"], "confirmed_unnecessary") and not count(row["values"], "pending"):
            result["score_effect"] = "当前候选复核未确认多余表达，没有据此新增评分问题。"
        elif row["id"] == "numeric_consistency" and not count(row["values"], "mismatched") and not count(row["values"], "undefined"):
            result["score_effect"] = "已算项目未确认算术错误；这不能替代方案有效性或输入可靠性的判断。"
        elif row["id"] == "numbers" and count(row["values"], "pending"):
            result["score_effect"] = "待核数字未当作错误扣分；涉及核心结论时仍须补源。现有已确认问题另按其读者影响评分。"
        elif row["id"] == "terms":
            result["score_effect"] = "位置未命中先定位回找成本；要结合解释充分性和读者原答，才能确认评分问题。"
        else:
            result["score_effect"] = "本项统计不直接换分；只有关联到具体误读、任务缺口或阅读障碍，才改变档位或问题上限。"
    if result["kind"] == "excluded":
        result["priority"] = "scope"
    elif not is_complete(row) or row.get("assessment") == "fail" or row.get("finding_ids") or row.get("needs_review"):
        result["priority"] = "attention"
    elif row["id"] == "defensive_review" and count(row.get("values") or {}, "confirmed_unnecessary"):
        result["priority"] = "attention"
    else:
        result["priority"] = "detail"
    for name in ("result", "meaning", "action", "score_effect"):
        if not isinstance(result.get(name), str) or not result[name].strip():
            raise ValueError("Empty reader interpretation: " + row["id"] + "." + name)
    return result


def build(rows, context=None):
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate metric interpretation")
    return [explain(row, context) for row in rows]
