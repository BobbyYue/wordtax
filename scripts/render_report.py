"""Render verified records without regenerating scores, prose or statistical data."""
import base64
import html
import json
from pathlib import Path
import shutil

CSS = """
*{box-sizing:border-box}html,body{margin:0;padding:0;background:#ffffff;color:#1d2523}
body{--tg-bg:#ffffff;--tg-ink:#1d2523;--tg-muted:#4d5b56;--tg-rule:#d4ddd7;--tg-accent:#186246;--tg-alert:#9c303b;--tg-soft:#f1f5f3;background:var(--tg-bg);color:var(--tg-ink);font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;overflow-wrap:anywhere}
.layout{max-width:1240px;margin:auto;display:grid;grid-template-columns:180px minmax(0,1fr);gap:40px;padding:32px 24px}
aside{position:sticky;top:24px;align-self:start}nav a{display:block;padding:6px 0}main{min-width:0}h1{font-size:30px;line-height:1.4}h2{font-size:24px;line-height:1.5}h3{font-size:19px}h1,h2,h3{letter-spacing:0}
section{padding:28px 0;border-top:1px solid var(--tg-rule);scroll-margin-top:20px}p{margin:10px 0}a{color:var(--tg-accent)}small,.note,figcaption{font-size:14px;color:var(--tg-muted)}
.table-wrap{overflow-x:auto;overflow-y:auto;max-height:600px;margin:18px 0}table{border-collapse:collapse;width:100%;font-size:15px;text-align:left}th,td{padding:12px;vertical-align:top;border-bottom:1px solid var(--tg-rule)}th{background:var(--tg-soft)}
article{padding:16px 0;border-bottom:1px solid var(--tg-rule)}article:last-child{border-bottom:0}blockquote{margin:12px 0;padding:8px 16px;border-left:3px solid var(--tg-accent);white-space:pre-wrap}details{margin:12px 0}summary{cursor:pointer;font-weight:600}summary:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--tg-accent);outline-offset:3px}
.severity{color:var(--tg-alert);font-size:14px}.downloads{display:flex;flex-wrap:wrap;gap:16px}figure{margin:20px 0}img{max-width:100%;height:auto}input,select{font:inherit;max-width:100%;padding:6px;border:1px solid var(--tg-rule);background:var(--tg-bg);color:var(--tg-ink)}.filters{display:flex;flex-wrap:wrap;gap:18px}.filters label{display:grid;gap:4px}code{font-family:ui-monospace,monospace}pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:760px){.layout{display:block;padding:16px}aside{position:static;padding-bottom:16px}nav{display:flex;flex-wrap:wrap;gap:12px}h1{font-size:25px}h2{font-size:21px}table{min-width:640px}}
@media print{aside,.filters{display:none}.layout{display:block;padding:0}details{display:block}.table-wrap{overflow:visible;max-height:none}section{break-before:auto}article{break-inside:avoid}}
"""
JS = """(()=>{const rows=[...document.querySelectorAll('.metric-row')],query=document.querySelector('#metric-search'),state=document.querySelector('#metric-status');function filter(){const q=query.value.toLocaleLowerCase(),s=state.value;let n=0;for(const row of rows){const show=row.textContent.toLocaleLowerCase().includes(q)&&(s==='all'||row.dataset.filter===s);row.hidden=!show;if(show)n++;}document.querySelector('#metric-count').textContent=n+' / '+rows.length;}query.addEventListener('input',filter);state.addEventListener('change',filter);filter();})();"""


def metric_row(row, view, raw, previous=None, method=None):
    e = lambda value: html.escape(str(value), quote=True)
    state = "not_applicable" if row["state"] == "not_applicable" else "measured" if row.get("execution_complete") else row["state"]
    filt = ("na" if state == "not_applicable" else "pending" if not row.get("execution_complete")
            else "problem" if row.get("assessment") == "fail" else "measured")
    summary = "待补及影响" if view["kind"] == "missing" else "解释与改法"
    raw_text = (f'<p>原结果：{e(previous)}</p><p>本轮原始值：{e(raw)}</p>' if previous is not None else f'<p>{e(raw)}</p>')
    text = "".join(f'<p data-reading-part="{key}">{e(view[key])}</p>' for key in ("meaning", "action", "score_effect"))
    return (f'<tr class="metric-row" data-metric-id="{e(row["id"])}" data-metric="{e(row["id"])}" '
            f'data-state="{state}" data-filter="{filt}" data-reading-version="1"><th scope="row">{e(row["label"])}</th>'
            f'<td><p data-reading-part="result">{e(view["result"])}</p><small>{e(view["status"])}</small></td>'
            f'<td><details><summary>{summary}</summary>{text}</details></td>'
            f'<td><details><summary>原始数值与口径</summary>{raw_text}'
            f'<p>{e(row.get("calculation", row.get("formula", "")))}</p><p>{e(row.get("standard", ""))}</p>'
            f'<p>{e(row.get("scope", ""))}</p>' + (f'<p>{e(method)}</p>' if method else "") + '</details></td></tr>')


def render(g, run, output, title):
    if output.exists(): raise ValueError("Use a new report directory; preserve the previous report")
    if run == output or run in output.parents: raise ValueError("Keep rendered delivery outside the sealed evaluation")
    grade = g.load(run / "grade.json")
    e = lambda x: html.escape(str(x), quote=True)
    p = lambda x: e(x).replace("\n", "<br>")
    output.mkdir(parents=True)
    assets = output / "assets"
    assets.mkdir()
    score = "正式总分暂缓" if grade.get("evaluation_status") == "blocked" else "整体分待评" if grade["overall_score"] is None else str(grade["overall_score"]) + "/100"
    cov = grade["quantitative_details"]["coverage"]
    coverage = f"登记{cov['registered']}项；适用{cov['applicable']}项，已测完{cov['execution_complete']}项，待核{len(cov['pending_ids'])}项；不适用{cov['not_applicable']}项。"
    downloads = []
    for name, label in (("grade.json","完整成绩单"),("report.md","文字报告"),("metrics.csv","全部指标CSV"),
                        ("sentences.csv","全部原句CSV"),("metrics-details.md","完整量化明细"),("gap-recovery.json","缺口与补齐动作")):
        shutil.copy2(run / name, assets / name)
        downloads.append(f'<a download href="assets/{name}">{label}</a>')
    for name in ("reader-free.json", "reader-tasks.json"):
        path = run / "reviews" / name
        if path.exists():
            shutil.copy2(path, assets / name)
            downloads.append(f'<a download href="assets/{name}">{"初读原答" if name == "reader-free.json" else "中性问题原答"}</a>')
    labels = {"basis":"事实与论证依据","value":"内容价值","structure":"组织与阅读顺序","expression":"语言表达","presentation":"实际呈现"}
    severity = {"critical":"影响关键判断","material":"需要实质修改","minor":"局部完善"}
    def evidence(items):
        parts=[]
        for item in items:
            if item["kind"] == "quote":
                parts.append('<blockquote>'+p(item['quote'])+'</blockquote><p class="note">'+e(item.get('file','artifact.txt'))+' · '+str(item['start'])+'–'+str(item['end'])+'</p>')
            elif item["kind"] == "absence":
                parts.append('<p>检查范围：'+p(item['scope'])+'；'+p(item['reason'])+'</p>')
            elif item["kind"] == "presentation":
                src = g.inside(run,item['file'])
                name = 'page-' + src.name
                target = assets / name
                if not target.exists(): shutil.copy2(src,target)
                parts.append('<p>'+p(item['observation'])+'</p>')
                if src.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}:
                    mime = {'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp'}[src.suffix.lower()]
                    b64 = base64.b64encode(src.read_bytes()).decode('ascii')
                    parts.append('<figure><figcaption>本次绑定的页面证据</figcaption><img loading="lazy" src="data:'+mime+';base64,'+b64+'" alt="'+e(item['observation'])+'"></figure>')
                else: parts.append('<a href="assets/'+e(name)+'">查看页面证据</a>')
        return ''.join(parts)
    ordered_findings = sorted(grade['findings'], key=lambda f: g.SEVERITIES[f['severity']])
    findings=''.join('<article id="finding-'+e(f['id'])+'"><p class="severity">'+e(f['id'])+' · '+severity[f['severity']]+'</p><h3>'+p(f['root_cause'])+'</h3><p>'+p(f['impact'])+'</p><p><strong>改法：</strong>'+p(f['recommendation'])+'</p><details><summary>原文与证据</summary>'+evidence(f['evidence'])+'</details></article>' for f in ordered_findings)
    dimensions=''.join('<tr><th scope="row">'+labels[d['id']]+'</th><td>'+('待评' if d['status']=='unassessed' else '不适用' if d['status']=='not_applicable' else str(d['score'])+'/100')+'</td><td>'+p(d['rationale'])+'</td></tr>' for d in grade['dimensions'])
    strengths=''.join('<article><p>'+p(s['description'])+'</p><details><summary>对应原文</summary>'+evidence(s['evidence'])+'</details></article>' for s in grade['strengths'])
    rows=[]
    for row in grade['quantitative_details']['rows']:
        view = g.metric_report.reading.explain(row, grade)
        rows.append(metric_row(row, view, g.metric_report.values_text(row)))
    views = g.metric_report.reading.build(grade["quantitative_details"]["rows"], grade)
    (assets / "metric-readings.json").write_text(json.dumps(
        {"version": 1, "grade_sha256": g.digest((run / "grade.json").read_bytes()), "readings": views},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    downloads.append('<a download href="assets/metric-readings.json">指标含义与处理说明</a>')
    tasks=''.join('<details><summary>'+e(t['id'])+' · '+e(t['status'])+'</summary><p><strong>原始读者回答：</strong>'+p(t['reader_answer_quote'])+'</p><p>'+p(t['rationale'])+'</p>'+evidence(t['evidence'])+'</details>' for t in grade['tasks'])
    limits=''.join('<li>'+p(x)+'</li>' for x in grade['reader_limits'])
    opening, v2_cards, v2_e_table, v2_sections = "", "", "", ""
    reader_banner = ""
    no_finding = "本次范围未确认需要修改的问题。"
    nav_items = [('judgment','结论')]
    extra_css = ""
    if grade.get("scoring_model") == "v2" and grade.get("value_model"):
        v2_mod = getattr(g, "v2_model", None)
        if v2_mod is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("render_v2_model", Path(__file__).with_name("v2_model.py"))
            v2_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(v2_mod)
        outcome = grade["reader_outcome"]
        reader_banner = (f'<p id="reader-outcome"><strong>{e(g.reader_summary(outcome))}</strong></p>'
                         '<p class="note">读懂率按稿面特征估算；下方实际得分用于定位改稿空间，完成情况以读者原答为准。</p>')
        if outcome["status"] != "met":
            no_finding = "先回看未通过或待评项目，修订后重新核对。"
            for gap in outcome["gaps"]:
                reader_banner += f'<p>{e(gap["question"])} 读者原答「{e(gap["quote"])}」。{e(gap["rationale"])}</p>'
        blocks = v2_mod.render_v2_blocks_html(grade["value_model"], grade.get("v2_scannability"))
        opening = v2_mod.opening_html(v2_mod.opening_findings(ordered_findings))
        v2_cards = blocks["cards"]
        v2_e_table = blocks["e_table"]
        lenses_html = ""
        if grade.get("v2_lenses"):
            lenses_mod = getattr(g, "v2_lenses", None)
            if lenses_mod is None:
                import importlib.util
                lspec = importlib.util.spec_from_file_location("render_v2_lenses", Path(__file__).with_name("v2_lenses.py"))
                lenses_mod = importlib.util.module_from_spec(lspec)
                lspec.loader.exec_module(lenses_mod)
            lenses_html = lenses_mod.render_lenses_html(grade["v2_lenses"])
            if lenses_html:
                nav_items.append(('lenses','场景路由'))
        v2_sections = lenses_html + blocks["probes"] + blocks["roi"] + blocks["scan"]
        extra_css = v2_mod.V2_EXTRA_CSS + v2_mod.OPENING_CSS
        nav_items.extend([('probes','适用探针'), ('roi','改稿ROI')])
        if blocks["scan"]:
            nav_items.append(('scannability','静态扫读'))
    nav_items.extend([('findings','问题与改法'),('dimensions','评分解释'),('strengths','值得保留'),('reader','阅读反馈'),('metrics','完整检查'),('scope','范围与记录')])
    nav=''.join('<a href="#'+key+'">'+label+'</a>' for key,label in nav_items)
    model_badge = "实际得分 = 内容分 × 读懂率" if grade.get("scoring_model") == "v2" else "AI独立预评"
    document=f'''<!-- Generated by Trae Work -->
<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS + extra_css}</style></head><body><div class="layout"><aside><nav aria-label="报告目录">{nav}</nav></aside><main><header><h1>{e(title)}</h1><p class="note">WordTax（表达税）{e(grade['version'])} · {model_badge} · 非真人阅读实验</p><p>{coverage}</p></header>
<section id="judgment"><h2>{score}</h2>{reader_banner}<p>{p(grade['overall_reason'])}</p>{opening}{v2_cards}{v2_e_table}<p class="note">分数按本次任务解释；尚待核实的事实和呈现范围见后文。</p></section>
{v2_sections}
<section id="findings"><h2>问题与改法</h2>{findings or '<p>'+no_finding+'</p>'}</section>
<section id="dimensions"><h2>评分解释</h2><div class="table-wrap"><table><thead><tr><th>方面</th><th>分数</th><th>依据</th></tr></thead><tbody>{dimensions}</tbody></table></div><p class="note">分项不相加、不平均。评分参照仍待样稿校准。</p></section>
<section id="strengths"><h2>值得保留</h2>{strengths or '<p>见本次已评范围。</p>'}</section>
<section id="reader"><h2>原始阅读反馈与核对</h2>{tasks}</section>
<section id="metrics"><h2>完整检查记录</h2><p>{coverage}</p><p>每项先说明核对对象和结果，再列解释与处理；原始数值、公式和版本保留在展开明细。“已计算”表示完成统计，不等于文章没有问题。</p><details><summary>查看全部指标及具体含义</summary><div class="filters"><label>查找指标<input id="metric-search" type="search"></label><label>显示范围<select id="metric-status"><option value="all">全部</option><option value="pending">待核</option><option value="problem">确认有问题</option><option value="measured">已测完</option><option value="na">不适用</option></select></label></div><p id="metric-count" aria-live="polite"></p><div class="table-wrap"><table><thead><tr><th>指标</th><th>查到了什么</th><th>怎样理解、是否要改</th><th>计算明细</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></details></section>
<section id="scope"><h2>评价范围与原始记录</h2><p>{p(grade['scope'])}</p><ul>{limits}</ul><p class="note">此生成器只排版封存结果；浏览器中的最终布局、图片和交互需另行检查，文件生成不代表页面实测通过。</p><div class="downloads">{''.join(downloads)}</div></section></main></div><script>{JS}</script></body></html>'''
    (assets/'report.css').write_text(CSS + extra_css,encoding='utf-8')
    (assets/'report.js').write_text(JS,encoding='utf-8')
    path=output/'evaluation.html'
    path.write_text(document,encoding='utf-8')
    return {"html":str(path),"html_sha256":g.digest(path.read_bytes()),"metric_rows":len(rows),"browser_status":"not_checked"}
