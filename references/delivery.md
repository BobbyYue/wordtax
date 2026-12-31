# 评测完成与交付完成

先使用该run原来的冻结包执行`verify`，不要用刚升级的代码重核旧摘要或把旧报告改标成新版本。

```bash
python3 <current-skill>/scripts/delivery_audit.py \
  --run VERIFIED_RUN --skill FROZEN_EVALUATOR_PACKAGE \
  --html report/report.html --browser-qa browser-qa.json --out delivery-audit.json
```

没有HTML时省略`--html`，仅核对正式结果。HTML的每项使用`tr.metric-row`与`data-state`，第一列是正式指标名称；推荐同时写`data-metric-id`。总分放在`section#judgment`的`h2`。`assets/`包含原始`grade.json`、`metrics.csv`、`sentences.csv`、`metrics-details.md`、`report.md`、`gap-recovery.json`。若自定义模板使用其他结构，应先明确适配，不能静默跳过完整性检查。

程序检查：指标身份、重复／遗漏、执行状态、非空统计值与口径栏、总分、下载文件字节、可点击明细入口及本地资源／锚点。它不证明任意自然语言解读正确或实际版式好看；仍在原编辑环节核对摘要、数字含义和原句归属。每个指标至少有统计值、状态、范围／方法三个数据单元格，不交只有指标名称的空表。

新版报告的结果栏使用[指标解读](metric-reading.md)，原值和计算另展开。每行带`data-reading-version="1"`及result/meaning/action/score_effect四个`data-reading-part`；`assets/metric-readings.json`绑定实际grade摘要。交付检查逐字段对照，不接受仅有裸比例、通用“诊断”或与原数据不符的解释。旧报告不因缺新版结构而追认失败；历史检查沿用冻结版本。

区分以下四件事：

| 结果 | 处理 |
|---|---|
| 适用指标有缺测 | 按`gap-recovery.json`交给对应采集或评阅环节，不记成零 |
| 诊断候选未逐条复核 | 保留总候选、已复核、未复核数量；重点范围按原规则完成，不能冒称每个候选无问题 |
| 真人等项目不适用 | 保留指标及理由，不当成缺测，也不为凑数量生成假数据 |
| HTML预览受限 | 单列为交付检查未完成，不撤销已核的原文分数，也不称为浏览器测试通过 |

浏览器记录示例：`{"status":"blocked","reason":"实际访问限制"}`。只有实际验证后才写`verified`，并附当前HTML的`html_sha256`及`evidence:[{"path":"实际证据文件","sha256":"实际摘要"}]`。代码核对文件和绑定，宿主保证这些测试确实发生。

遇到访问或协议策略拒绝后停止该动作。不得换浏览器、调试端口、CDP路径或临时服务器绕过；可以继续不涉及被拒动作的文件、链接和数据核对，交付已验证的报告及明确的剩余限制。需要无交互版本时，附上原始Markdown成绩单，不能把它冒充HTML实测。

更新原报告时，先保存基线；仅在目标未被并发修改时替换，发布后核对与已查版本的字节一致。公开发布另需授权。真实材料、截图、会话与来源全文不进入通用Skill或公开测试样例。
