# WordTax（表达税）独立评阅与命令（v3.4.0 Lite & Strict）

使用Python标准库，无需安装运行依赖。以下`<skill>`指当前包目录，不能假设安装目录一定叫某个名字。调用命令只传已获准的文件，不自动搜索私人资料。

## Lite 模式（单轮快评、改稿与轻量盲读抽查 CLI · v3.4.0）

日常写改一体化无需建双盲目录，直接用以下命令完成静态扫描、算分、修订对比与可选三阶盲读抽查：

```bash
# 1. 场景路由 + 静态扫描（自动输出默认认知目标阶梯 target_rung 与读者基线假设；按用户提问语言传 --lang zh 或 --lang en）
python3 <skill>/scripts/grader.py lite-scan --artifact candidate.md --profile functional --audience peer --scenario decision --lang zh --import-json ingested/import.json

# 2. 可选：生成轻量三阶盲读抽查包（事实核对 / 换条件推演 / 取舍判断），交给 1 个隔离读者作答
python3 <skill>/scripts/grader.py spot-check-template --scenario decision --sub-scenario biz_data_analysis --lang zh

# 3. 计分与出报告（支持 --new-derivation 放行已有数据新推导、--spot-check 挂载轻量盲读原答与一票否决）
python3 <skill>/scripts/grader.py lite-score --artifact candidate.md --assessment v2_assessment.json --profile functional --audience peer --scenario decision --lang zh --baseline-artifact prev.md --baseline-score prev_score.json --baseline-import prev_ingested/import.json --current-import curr_ingested/import.json --out-md report.md --html-out report_html --title "报告标题"
```

> **内置标准模板与离线单文件直出（`scripts/report_template.py`）**：`lite-score --lang zh|en --html-out` 内置三层渐进式高可读性表达税诊断书模板（首屏带分母自然语言税单 + 阶梯 SVG 表达税瀑布图与损耗摘要 + 吸顶导航 + 初评/复评自适应 Tab 1 + 可视化算分推导与带重度低分快筛的 22 项语义色审计账本 + 探针/视觉汇总/卡片化路由 Tab）。评估 JSON 中 `prescriptions` 须标注 `track: "content" | "expression" | "research"`（三轨改稿处方），且 `before[]` 与 `after[]` 等长 1 对 1 配对；复评若确有新增外部实测证据须加传 `--new-external-evidence`（否则自动触发防重复计奖核查）。模板零外部 CDN 依赖、零宿主专属变量，在任意浏览器中在线或离线打开呈现完全一致。

## Strict 模式（双盲隔离与封存验收）

在 `prepare` 时传入 `--scoring-model v2`（及可选 `--audience` / `--scenario` / `--sub-scenario`，或在 `task.json` 中声明 `"scoring_model": "v2"`、`"audience"`、`"scenario"`），使双盲终评与 HTML 渲染全部使用 WordTax `实际得分 = round(内容分 × 读懂率)` + 场景路由模型：

```bash
python3 <skill>/scripts/grader.py prepare --artifact candidate.md --task task.json --run-dir grading/run-01 --scoring-model v2 --audience peer --scenario decision --source source.md
```

- `packets/professional.json` 与 `packets/verdict.json` 自动附带 `v2_scannability`、`v2_probes` 与 `v2_assessment_contract`；`packets/reader-free.json` 保持完全盲读隔离。
- `forms/verdict.json` 自动附带未填写的 `v2_assessment` 模板；终评提交后 `finish` 校验硬伤系数、适用探针与 `实际得分 = round(内容分 × 读懂率)`，`render` 生成含内容分/读懂率/表达税卡片、适用探针与预计提分表的离线 HTML，并由 `delivery_audit.py` 一并核验。

## 输入

先把PDF、Word、飞书或网页按可用的对应工具读取成UTF-8文本；原文件可通过`--original`绑定。HTML可直接输入，但程序只提取文本，不能代替真实渲染。代码、表格和页面关系有实质影响时同时保留原件或截图，交给评审实际查看；仅文本范围须明示。

飞书整篇评阅复用一次授权读取的原生 XML JSON，**必须使用 `--detail full`** 以完整保留行内语义颜色、高亮块样式、表格底纹与空行留白；`scripts/lark_ingest.py` 会同步提取正文、资源标识与 `visual_fingerprint`（写入 `import.json`），不为 Markdown、统计和定位重复拉取同版全文。提取步骤见[运行效率](performance.md)。页面与内嵌资源仍须实际下载查看，不把提取文本代替视觉检查。

任务JSON示例：

```json
{
  "profile": "functional",
  "stage": "final",
  "genre": "技术方案",
  "scope": "全文文字内容",
  "goal": "帮助跨团队同事决定是否采用方案并找到配合事项",
  "reader_goal": "阅读这份方案，判断是否采用以及自己需要配合什么",
  "reader": {"background": "熟悉业务，不熟悉本项目内部约定", "language": "zh-CN"},
  "basis": "user",
  "presentation": "not_applicable",
  "author_context_ids": ["当前作者会话的实际编号"],
  "requirements": [
    {"id": "decision", "question": "当前建议是什么，成立条件是什么？", "critical": true, "expected": "根据原始材料填写可接受的答案和必要限定", "basis": "user"},
    {"id": "coordination", "question": "需要谁配合什么，哪些时间仍待确定？", "critical": true, "expected": "按获准材料填写；材料未给出的必须明确未知", "basis": "supplied_material"}
  ],
  "constraints": []
}
```

`reader_goal`只写读者本来知道的阅读目的，不含预期结论；作者目标含答案时尤其不能原样透传。`basis`可为`user`、`supplied_material`、`provisional`，暂定依据会在报告中标注。`stage`为`prewrite`、`draft`或`final`。`presentation`为`not_applicable`、`available`或`unavailable`；真实页面文件通过`--presentation`绑定，available不得只有口头宣称。
确认原稿实际为空白时才加`confirmed_empty:true`，否则空提取会被拒绝。需要使用100分时，写前另加`full_mark:{basis:"user"或"supplied_material",approval_reference:"真实确认依据",criteria:[{id:"要求编号",description:"满分要求"}]}`，并通过`--benchmark approved-reference.md`绑定已获准的可读参照。二者缺一不可，盲读者不收到参照或满分答案。
约束格式为`{"id":"length","description":"用户明确要求的长度范围"}`，不要把写作偏好全变成硬约束。源文件用`--source`传入，原始二进制用`--original`；截图/页面文件用`--presentation`。PDF、截图仍需相应阅读工具实际打开，不得从文件名补结果。

```bash
python3 <skill>/scripts/grader.py prepare --artifact candidate.md --task task.json --run-dir grading/run-01 --source source.md
```

`prepare`同时封存`metrics.json`和`metric-plan.json`，原方案11类必须完整对应登记指标。已有输入可用`--metrics-input metrics-input.json`绑定，尚缺输入由专业初检同轮补齐；不得把可选参数理解为可选检查。全流程、公式、逐项标准与返回格式见[计算流程与标准](metric-calculations.md)。确实缺资源时说明具体原因与下一步，不搜索未获准私人文件或编造词表、来源、页面、真人数据。

v0.7还生成`measurement-preflight.json`。启动角色前处理资源依赖，实际配置通过`--resources resources.json`加载；普通任务可写前选`--measurement-policy task`，完整验收用strict。未指定的既有调用保持strict；评分矩阵不变。预检、原页面采集、来源质量与一次补测见[测量准备与补测](measurement.md)。

运行目录须是新目录；不允许覆盖原材料。处理敏感消息时不要留下未经同意的长期副本；可在用户允许的临时目录处理、交付后删除本轮临时材料。无落盘许可时在对话中提供范围明确的意见，不冒称已完成程序核对。

每个阶段自动生成`forms/<角色>.json`，绑定本轮原文及对应输入包；复制到运行目录外作为返回文件填写，不编辑已封存的表。表内`pending`、空理由和空答案均不是通过结果，不能直接提交。它只预填结构、编号和已知范围，不生成词表、事实判断、清单内容或满分答案。专业返回的`unit_ids`可用`["S00001..S00010","S00012"]`精确选择；逐项阅读后按同一判断分组，情况不同须拆组。编号格式与原有逐个列表均受相同检查。

## 两个实际独立会话

同时创建专业、读者会话，不继承作者历史。将生成包内容原样交给相应会话；需要的截图通过图像或文件工具附上，不仅给路径。大专业包默认索引来源及单元，专业会话须能读取所列完整原件；不能读文件时在prepare指定`--professional-packet-mode full`。读取、修改大记录用[定向读取与编辑](performance.md#大材料定向读取与编辑)，不反复打印全部JSON。记录实际调用编号，不能编一个“reader-1”声称独立。评阅者只写自己的返回文件，主流程统一串行封存，避免同时改同一运行记录。
专业初检读取`packets/professional.json`及计算标准，返回该包要求的JSON；先封存独立判断，不读取读者结果。包内`review_methods`已按需放入本地方法，落实到既有事件、语义标注与终评，不需重新抓原网址，也不把方法文件当引用证据。它同轮提供`measurement_completion`，完成适用语义项及七类输入清单的全范围审核；程序拒绝漏单元、未知编号、无证据确认、伪造比例及隐去缺测。同时完成`metric_review`，覆盖全部重点候选，可分组说明。确认有问题必须关联同位置finding；必要长句、重复、限定可保留，拿不准保留待确认。读者先读`packets/reader-free.json`，不收到方法、标准答案、提纲、自评、专家意见、量化明细、筛选原句或旧稿反馈。

```bash
python3 <skill>/scripts/grader.py questions --run grading/run-01 --free-result reader-free.json
```

读者返回后立即执行，不等专业初检。该命令保存初读原始返回，再生成`packets/reader-tasks.json`。把新包交给同一读者会话，先前自由复述不覆盖；它继续回答中性任务题。它看到的是问题，不是预期答案。

```bash
python3 <skill>/scripts/grader.py verdict-packet --run grading/run-01 --professional professional.json --reader reader-tasks.json
```

生成`packets/verdict.json`后，将其交回先前专业会话：对照冻结任务、来源、专业初检和未经改写的读者回答作核对。默认`--packet-mode delta`不重复内联全文、来源和已有专业返回，只提供绑定文件与摘要、完整读者反馈及证据编号表。输入内容没有删减或改写；同一专业会话可以按需回读原件。上下文需要完整恢复时，创建该包时选择`--packet-mode full`，它保留原来的完整内联方式；仍须回到同一专业角色，不用摘要替代全文审阅。

若命令先返回`measurement-repair-required`，先把其补测包交原专业会话。它只处理指定缺测并确认每项结果，最多一次；按包内格式返回完整专业记录，再执行同一命令。不可得资源无需重试，原文、写前政策和读者初读不变；不新增评阅会话。
终评推荐返回`professional_delta`，见[增量返回格式](performance.md)：未变维度、问题、长处和内部说明由程序继承；变化项提供完整替换。任务、路径、总评判断、约束、撤回决定及读者范围每次仍须完整核对。允许新增发现；旧发现不得无故消失。判断读者自己补出的答案不等于正文讲清。真实页面未看不得勾选已评。
这一步在原专业会话中完成，不新增一组评委。重要分歧仍不能解决时留下未测或待确认，不通过反复换评委刷高分。

新版返回使用`schema_version:3`。最终返回未提供`metric_review`时复用已封存的专业复核；若处理结论或关联问题改变，提供完整替换，不覆盖原始返回。五项分数从0、20、50、70、85、95及有事前依据的100中选择，未测与不适用仍为null。总评除原有任务、路径、问题与证据外，增加三个有依据的判断，格式均为`{status,rationale,evidence:[]}`：

| 字段 | status取值 | 用途 |
|---|---|---|
| `ratings.validity` | valid／partly_invalid／invalid／unassessed | 确认的错误是否使部分或全部主要结果不成立；关键问题未核实不判为已知错误 |
| `ratings.completion_quality` | basic／full／not_applicable／unassessed | 关键任务完成后，内容是否充分；未完成时用not_applicable |
| `ratings.failure_disclosure` | clear／misleading／not_applicable／unassessed | 关键任务未完成时，影响判断的缺口是否准确说明；完成时用not_applicable |

正常省略`overall_score`，由程序依据任务结果、路径、三个判断与问题上限计算；若填写，必须与计算值完全一致，不自由上下浮动。读者通过常识补出的答案不计完成。关键错误或硬要求失败时validity不能写valid。
0分额外提供`ratings.zero_usable_content:{status:"confirmed",rationale,evidence:[]}`，内容价值分项为0，并以absence覆盖全部关键问题；未知不能变成零分。已确认空白且提取确为空时，依据、结构、表达可记不适用，completion_quality和failure_disclosure也用not_applicable，避免为不存在的内容编造问题。
请求总分100或任一分项100时，另附`full_mark_checks:[{id,status:"met",rationale,evidence:[]}]`，逐项覆盖写前确认的满分要求，每项同时有正文／实页及绑定参照的精确引文。只有总评100时才填`overall_score:100`；普通95不自动升满分。

`reader_limits`为读者需要知道的范围、未知和使用影响；`limits`保留内部完整性与执行记录。两者不要机械复制。程序成绩单不展示字段名、会话编号和内部证据摘要；自然语言判断仍需在交付前读一遍，格式验证不能证明没有术语堆积或套话。

```bash
python3 <skill>/scripts/grader.py finish --run grading/run-01 --verdict verdict.json
```

`finish`完整调用`finalize`后再`verify`，只有后者成功才返回`verification:verified`。两个旧命令保留，可分开执行。原始终评保存为`reviews/verdict.json`，程序还保存展开继承项与证据后的`reviews/verdict-resolved.json`，重核两者一致，不覆盖原始返回。
失败分、低分、部分结果都是正常成绩单。格式或绑定错误先修记录，不改原文凑通过。生成`grade.json`、`report.md`、`metrics-details.md`、`metrics.csv`、`sentences.csv`；主报告含统计与原句预览，完整明细不截断原句，CSV便于筛查。聊天可简述主要评分，仍须提供统计和重点原句以及完整文件入口；外部文档需内嵌或附收件人可读附件。改过输入后新建run，不手工编辑旧hash。`verify`仍逐次核对输入与实现摘要，重算统计并逐字核对输出；本次未放宽完整性检查来换时间。
版本0.8.0保留schema_version:3及60项指标，支持写前明确的替代词表与本地中文词频参照；词频缺失、低频和原词表外分别显示。数字文内计算、事件事实，以及执行、方法、判定的区分继续保留。必需检查由写前政策冻结；必需缺测使整体分待评，诊断缺测仍逐项展示。终评可继承未变的measurement_completion。原评分矩阵、五维检查、编号范围与两阶段盲读不变；旧run保持原样，须用对应旧包重核，不伪装为新版已执行。

版本0.9.0增加逐依赖预检、按责任处理缺口和同稿续评，见[缺口处理与同稿续评](gap-recovery.md)。`finish`额外生成并重核`gap-recovery.json`，不放宽60项指标或既定评分政策。

版本0.10.0增加[按需来源与完整字表](reference-sources.md)：内置8105条带序号的汉字映射，写前明确选择范围；相关指标依据通过资源配置进入冻结来源。短引、独立替代、仅定位原件分别记录；二进制下载不能当已读正文。原60项、评分矩阵、两阶段盲读及缺测政策不变，旧run仍用原包核验。

版本0.10.1补入可正常取得的Purdue原引用与国家标准官方元数据，区分未取页面和真正拒绝；历史清单、读取事件及结构化计数按完整原记录恢复，不把私有实例打进通用包。评分口径、指标和轮次不变。

版本0.10.2将已核对的Purdue时态方法和ISO可用性概念适配为本地方法，自动注入适用专业包并绑定摘要。方法与文中引用的证据分开；原来源短引可按需离线选用，未宣称读过ISO全文。原60项、评分与独立读者流程不变。

版本0.11.0增加[完整原页采集](page-capture.md)：按同修订块清单分段测量，合并去重，逐项检查折叠、完整段距、图表及必要导航；一次全DOM可直接使用。旧局部数值不删除，不自动当全页；缺口交页面采集者一次定向处理，原60项与评分矩阵不变。

## 引文定位与返回格式

```bash
python3 <skill>/scripts/grader.py locate --run grading/run-01 --quote '原文中的精确连续文字'
```

每个包自带返回格式说明及当前标识。专业和最终返回中，适用维度必须有分数、依据与理由；未测项不能有分数。证据可为`{"kind":"quote","start":0,"end":4,"quote":"四个字符"}`，或`{"kind":"absence","requirement_id":"decision","scope":"全文","reason":"说明检索了什么及缺少的必要关系"}`。
会话编号、原始调用和材料边界需要执行环境真实记录；包内程序只能检查声明的编号、hash与内容一致性，不能认证宿主身份。不得把程序PASS等同于真人理解或高质量文章。
