---
name: wordtax
description: "WordTax（表达税）写作诊断、打分、改稿与高分起草工具：按场景与低表达税标准起草文档，或计算实际得分（内容分×读懂率）与表达税，定位干货缺口、硬伤与阅读阻力，输出按预计提分排序的改稿处方及复评对比。适用于参考 WordTax 写高分文档、给文章打分、诊断表达税、挤水分瘦身、优化可读性或提及 WordTax / 表达税 / the-grader。"
---

# WordTax（表达税）v3.4.0 · 跨平台执行手册

给出有原文证据的 **实际得分（`内容分 × 读懂率`）**、**核心归因诊断**、**表达税（`内容分 − 实际得分`）** 与按预计提分（ROI）排序的改稿处方。所有公式计算、封顶门禁与单文件离线 HTML 渲染均由 `scripts/grader.py` 确定性完成，**严禁模型手算分数**。

---

## 一、每次执行必守的 4 条全局铁律

1. **输出语言跟随用户提问**：中文提问传 `--lang zh`；英文提问传 `--lang en`（输出全英文 Markdown 与 HTML，零中文混杂）；用户显式指定语言时优先遵循。
2. **禁止裸露内部代码字段名**：面向读者一律用标准中文名或英文全称（如 `干货占比 / Substance Ratio`、`句式流畅度 / Sentence Clarity`），**严禁出现 `r_dry`、`C_rigor`、`P_bloat`、`E1.lead_hit`、`s_purity` 等变量名**（见 [references/glossary.md](references/glossary.md)）。
3. **逐字原文举证与跨模块零双扣**：
   - `accuracy_flaws`（`local | core | fabricated`）、`probes` 与 `cognitive_gain` 引文须逐字命中原稿。
   - **职责硬切分**：整段铺垫、套话与重复**唯一归口内容分 `干货占比`**；单子句多层嵌套、多重否定、汉字长数字与指代绕弯**唯一归口表达 `文字 · 句式流畅度`**，严禁跨模块重复扣分。
4. **视觉素材必实看与诚实边界**：含 `<img>` 或 `<whiteboard>` 须下载/导出实看并做 4 项快检（主标题 / 单位基数 / 无重叠 / 算术闭合），未实看不得给 `图表实页` 高分；未读材料如实记入未测边界。

---

## 二、默认单轮快评流水线（Lite 模式 · 3 步闭环）

设 `SKILL_DIR` 为本 `SKILL.md` 所在目录（路径务必加双引号兼容空格目录）。

### Step 1 · 路由上下文并运行 `lite-scan`

先识别 3 个路由参数（未指定时按正文自动判定并在报告明示）：
- `--profile`：`functional`（常规文档）｜`message`（即时消息）｜`literary`（文学叙事）｜`creative`（创意传播）
- `--audience`：`general`（大众）｜`peer`（跨团队同行）｜`expert`（同域专家）｜`esl_or_youth`（非母语/低龄）
- `--scenario`：`decision`｜`execution`｜`comprehension`｜`persuasion`｜`aesthetic`（推荐跑 `grader.py list-scenarios` 选精确 `--sub-scenario`）。

执行静态扫描（stdout 自动返回版面统计、算术核验、句法卡点候选，以及针对当前场景裁剪的 `jit_contract` 与 `assessment_template`）：

```bash
python3 "${SKILL_DIR}/scripts/grader.py" lite-scan \
  --artifact candidate.md --profile functional --audience peer \
  --scenario decision --lang zh
```

### Step 2 · 按 `lite-scan` 输出的 `jit_contract` 填写 `assessment.json`

1. **Probe-First**：先填 `probes`（`verdict: "pass"|"partial"|"fail"` + 原文 `evidence`），再填 `jit_contract.active_content_rubric` 中的启用项（关闭项留空）。
2. **客观计数账本优先**：在 `readability` 中优先填 `entry_ledger`、`structure_ledger`、`layout_ledger`、`wording_ledger`（`syntax_traps` 句级解码卡点，禁计整段注水）与 `defect_ledger`，由脚本折算，防主观串扰。
3. **高阶认知取证**：分析型场景按 `jit_contract.strategy_b_cognitive_gain` 填 `cognitive_gain` 与 `question_ledger`。
4. **结构化摘要与三轨配对处方**：
   - `executive_summary` 必填：`headline`（`≤38` 字直指最痛 2–3 点，禁套话）、`core_issues`（`≤3` 条）、`top_actions`（`≤3` 条）、`keep`（2–3 条保留项）。
   - `prescriptions` 分 `"content" | "expression" | "research"` 三轨；多子项时 `before` 与 `after` **必须等长且按索引 1 对 1 对应**（各以 `短标签：` 开头）。

### Step 3 · 运行 `lite-score` 校验、出报告并交付

```bash
python3 "${SKILL_DIR}/scripts/grader.py" lite-score \
  --artifact candidate.md --assessment assessment.json \
  --profile functional --audience peer --scenario decision \
  --lang zh --out-md report.md --html-out report.html --title "文档标题"
```

- **报错即自愈**：若 `lite-score` 报字段、引文或跨模块重复归责错误，按报错提示修正 JSON 后重跑。
- **宿主中立交付**：先报 **实际得分**、**核心归因**、**表达税** 与前 2–3 项提分抓手，附上离线单文件 `report.html` 路径（若宿主支持 HTML 富预览面板则同步展示，纯终端直接返回路径）。

---

## 三、按需加载分支表（命中对应任务时，执行前必须先读相对路径手册）

常规单篇 `Lite` 初评**无需**读取下表文件；一旦请求命中以下任一分支，**动笔或跑命令前必须先读对应手册**：

| 触发任务场景 | 必须先读取的相对路径手册 | 手册解决的核心约束 |
| :--- | :--- | :--- |
| **写前起草 / 参考 WordTax 标准写出高分文档** | [references/authoring-checklist.md](references/authoring-checklist.md) | 场景三阶必答骨架、首屏 15 秒契约、F 型左缘前 8 字锚点、子句零卡顿防八股红线，及写后 `lite-scan` 静态自检 |
| **改稿 / 重写 / 修订复评对比 / 飞书文档采集** | [references/rewrite-and-feishu.md](references/rewrite-and-feishu.md) | 局部手术 vs 推倒重写、字数预算 `≤1.05×`、飞书 `lark_ingest.py` 与 `<sheet>`/表格工艺防退化、复评防双奖、`--baseline-*` |
| **物理抽删注水 / 盲读抽查 / 策略 B / RLVR 导出** | [references/ablation-and-spotcheck.md](references/ablation-and-spotcheck.md) | `ablation-prepare` → 双盲 → `ablation-score`、`spot-check-template` 三阶抽查（含无子 Agent 降级）、`rubric-export` |
| **正式双盲封存验收（`--mode strict`）** | [references/execution.md](references/execution.md) · [references/delivery.md](references/delivery.md) | `prepare` 冻结、独立读者/专业双会话隔离、`verdict-packet`、`finish` 与 `delivery_audit.py` |
| **追问算分公式、场景权重、解码弹性或探针封顶** | [references/grading.md](references/grading.md) | 内容三因子公式、两层因果动态柯布-道格拉斯读懂率、7 探针与 4 联动封顶数学定义 |
| **核查标准中英文指标名 / 查阅历史盲测标定依据** | [references/glossary.md](references/glossary.md) · [references/calibration.md](references/calibration.md) | 22 项指标唯一标准中英文名称、680+ 场盲测标定溯源（原始实验在 `appendix/README.md`，日常运行禁读） |

---

## 四、相关技能协作边界

短职场消息发送前快审交 `hit-send`；长文档通用读者视角重构交 `reader-seat`；长文提炼为“一句话 + 一张总览图 + 3–5 问表”决策简报交 `3080-brief`；`wordtax` 专责统一打分、表达税诊断、提分排序、修订复评，以及点名按 WordTax 标准的高分低税起草。
