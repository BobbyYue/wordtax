# 减少重复，不缩减评价

完整正文、来源、全部适用指标、独立两路评阅、原始回答、严格缺测记录和最终重核均保留。提速不靠抽样代替全文、不靠省略事实或页面检查、不靠默认通过。

## 先完成取证，再冻结本轮程序

同一修订的飞书全文只取一次；用`lark_ingest.py`生成正文、原生结构和统计配置。内嵌表读完整范围并检查实际行列、截断提示、has_more；文件获取成功或声明了范围不证明数据完整。图片和画板仍实际读取。已知不可得的资源先列清，不把缺失材料反复派给专业评阅者。

长任务使用：

```bash
python3 <skill>/scripts/grader.py prepare --artifact candidate.md --task task.json --run-dir run-01 --source evidence.txt --metrics-input metrics-input.json --measurement-policy task --freeze-runtime
```

输出`evaluator`是本轮冻结程序文件路径，`evaluator_dir`是包目录；以下命令的`<evaluator>`指这个目录。后续questions、verdict-packet、finish、render和verify都用冻结包；维护中的新版本不再迫使旧轮重新绑定会话。冻结包保留方法和资源，不保留作者聊天。原文、来源或任务变化仍需按原规则开新run；程序冻结不允许复用过期判断。暂不冻结的既有调用仍支持。

## 两路并行，按依赖接续

| 阶段 | 做法 | 仍必须完成 |
|---|---|---|
| 专业与读者首轮 | 同时启动实际独立会话，主流程不先另做一份完整评分 | 专业通读适用全文、来源和实页；读者不收答案、检查线索或专业材料 |
| 读者续答 | 初读一返回就用questions封存，再交同一读者，不等专业 | 两阶段不能合并，原始回答不改写 |
| 专业终评 | 同一会话只看新读者反馈与受影响证据 | 关键任务、开头、正文、使用和依据仍逐项核对 |
| 缺口处理 | 一次定向补测或取证；不可得的资源明确保留 | 不把缺源当虚假、不把未测当不适用、不循环换评委 |

每阶段一次派发输入、输出路径及停止条件；等待使用已有任务状态，不反复追加催促。只有任务变化或明确卡住才中断旧工作。一次评测不重跑整套Skill维护测试。

## 少生成原文副本，保持精确绑定

`prepare`提供未填的`forms/professional.json`及`forms/input-templates.json`。前者承载判断，后者说明opening、events等易错字段形状。所有pending、空理由、未提供清单仍会拒绝；示例形状不是评阅结果。

正文单元可以写`{"$unit":"S00001"}`作为原文span；已绑定来源的精确文字可以写：

```json
{"$text":{"file":"inputs/02-source.txt","start":120,"end":460}}
```

在专业或终评返回的`source_quote`、`quote`等位置使用上述对象，程序从本轮冻结输入展开，再按完整旧契约检查。正文Unicode码点起止不变；未知文件、越界位置及通过引用提供身份均拒绝。保留原始传输返回和展开记录，判断、理由、未知项不由程序补写。不要通过专业引用格式向盲读者暴露隐藏材料。

维护时可机械压缩一份已有返回以做无损对照：

```bash
python3 <evaluator>/scripts/review_io.py compact --run RUN --input professional-full.json --output professional-compact.json
```

专业角色仍须实际读完材料；引用只减少重复抄写，不能证明已读。

## 一次列出格式问题

交接前由原角色或协调者检查草稿，不增加评委：

```bash
python3 <evaluator>/scripts/grader.py check-draft --run RUN --role professional --input professional.json
```

opening形状、缺事件字段、未知异常枚举等独立结构问题一次列出。结构通过后继续执行完整证据与覆盖检查；`ready-to-submit`不等于已封存或全部指标通过，待核记录仍待核。结构修正只改传输字段，不替作者或评阅者改变判断；语义不确定仍按原来的补测次数和待评规则处理。终评同样可用`--role verdict`。

## 大材料定向读取与编辑

大专业包默认自动索引：超过256 KiB时保留正文、60项标准、适用编号和重点候选，来源与单元位置改成有摘要的文件索引。小任务和`--professional-packet-mode full`继续支持；不能读文件的宿主写前选full。

```bash
python3 <evaluator>/scripts/review_io.py source --run RUN --file inputs/02-source.txt --start 0 --count 8000
python3 <evaluator>/scripts/review_io.py units --run RUN --ids S00001..S00020 B00001..B00005 --spans-only
```

`source`返回绝对起止和next_start，按需接续到实际范围末尾；`units --spans-only`不再打印已读正文。连续编号范围精确展开后仍检查缺号、越界、重复、互斥和证据重合；没有all或默认通过。

终评默认只传缺口摘要与行摘要，不重复所有原句。完整记录封存在`gap-details.json`，按需要读取：

```bash
python3 <evaluator>/scripts/review_io.py gap --run RUN --id claim_support --start 0 --count 5
```

返回本轮实际统计、原因、组级判断和精确位置，必要时加`--full-quotes`；next_start不为空时继续。缺口文件与终评包摘要一起核对。`verdict-packet --packet-mode full`恢复完整内联材料；判断依据没变，不能把摘要模式当成只检查摘要。

大返回按字段检查和定向编辑，保留既有命令：

```bash
python3 <evaluator>/scripts/review_io.py inspect --input professional.json --summary
python3 <evaluator>/scripts/review_io.py inspect --input professional.json --pointer /measurement_completion/annotations/grammar/groups --start 0 --count 8
python3 <evaluator>/scripts/review_io.py patch --base professional.json --expect-sha256 HASH --changes changes.json --output professional-next.json
```

patch只接受明确替换列表，拒绝未知路径、重叠改动、旧摘要、身份变化、覆盖旧文件或写封存目录。inspect默认列表10项、字符串8000字符；超大输出报错而不截断。一个真实理由才合组；不同语义不合并。

## 终评继承与报告生成

没有专业判断变化时只返回`professional_delta:{base_sha256:实际初检摘要}`。需要改变的维度、问题、长处和限制按原delta契约提供；移除／修改旧问题仍需withdrawals依据。原tasks、paths、ratings、constraints、reader_limits与overall_reason继续新判，不能用继承跳过读者反馈。已有精确证据可用本包E编号，不跨版本借用。

```bash
python3 <evaluator>/scripts/grader.py finish --run RUN --verdict verdict.json
python3 <evaluator>/scripts/grader.py render --run RUN --out-dir NEW_REPORT --title '实际评测标题'
```

finish仍执行封存和独立verify。render先重核正式结果，再从同一成绩单生成HTML、全部60项、原句CSV、问题／证据、原始读者返回与完整下载，不让模型重写同一份统计和评分。目录、筛选和窄屏滚动内置，已有特别设计要求仍可定制。生成后仍按delivery.md核对实际文件和浏览器状态；访问被拒不绕过，文件生成不等于视觉验收。

## 耗时怎么读

CLI自动写`RUN/performance/commands.jsonl`与`handoffs.jsonl`，不保存消息正文，也不参与评分或放行。命令记录包含文本统计、共享语义聚合、覆盖契约、证据位置及评分计算的次数和耗时；嵌套计时不能相加成总耗时。

交接记录区分“两路包准备好、初读接收／中性题准备好、两路结果接收／终评准备好、终评接收”。交接间隔包含调度、模型处理与协调，不能冒充纯模型推理时间。60项语义检查共用一次专业阅读，无法从共享时长客观拆出每项独立LLM耗时；保留共享组，而非平均摊派。

比较提速时分别报告端到端耗时、包大小、生成字节、格式返工和程序秒数。回放可证明传输无损、程序耗时和产物一致；不能据此宣称新的模型评阅更快或固定倍速。真实材料只放私有工作目录，通用测试使用虚构材料。
