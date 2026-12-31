# 改稿闭环、复评对比与飞书实页保真规范（Judge → Fix）

当用户要求**基于诊断结果修改/重写文档**、**对比修订前后得分**，或输入源为**飞书云文档（含样式 XML / `<sheet>` / `<whiteboard>` / `<img>`）**时，动笔前必须完整遵守本手册。

---

## 一、改稿五条硬底线（动笔前逐条核对）

1. **先选改稿模式（局部手术 vs 推倒重写）**
   - 当 `内容分 ≥ 70` 且 `结构 ≥ 70%`（或原稿含精排表格、画板、内嵌表资产）时，**强制走「基于原骨架精准手术」**。
   - 动笔前先列**实页资产清单**（`<sheet>` / `<whiteboard>` / `<img>` / 精排 `<table>` / 原目录风格），原样移植高质量块，只修首屏结论、口径断层、句法卡点与失效图表。
   - 仅当 `内容分 < 55` 且 `结构 < 70%` 且无精排资产时，才允许推倒重写。

2. **防「防御性免责反射」、保「认知台阶」与「开头一图定调」**
   - **首屏反事实测试**：只有会颠覆方向判断的大前提才放首屏；数据分区、时间窗、分母口径等审计细节一律下沉到对应图表旁或注脚，严禁塞进首屏（否则触发 `opening_disclaimer_alert` 反扣 `−0.15`）。
   - **只砍同义重复，不砍认知台阶**：严禁为了减字数删掉自创公式的完整展开、逐用户算例，以及「总览画板 + 明细表」的跨模态互补（反事实抽删中 `comprehension_drop` / `is_cognitive_scaffolding` 自动保护不计注水）。
   - **区分堵屏大画板与开头总览主图**：复杂架构/多分支流程大画板移入正文；但数据洞察类文档应在开头 3 句核心结论下方保留或配齐 **1 张低解码门槛的「一图定调」总览主图**（正文仅放分维下钻图，严禁把同一张图在开头和正文重复贴两遍）。

3. **保住飞书/富文本实页视觉工艺**
   - **飞书采集规范**：读取飞书文档时优先获取完整样式 XML，并运行 `"${SKILL_DIR}/scripts/lark_ingest.py"` 生成 `import.json`（记录标色、留白与 `visual_fingerprint.pacing`），在 `lite-scan --import-json import.json` 中传入。
   - **宿主原生目录与表格保护**：
     - 使用 `4–12` 字**无序号**短标题；原稿无标题序号时，勿滥加 3–4 级 `seq="auto"` 撑爆窄目录栏（防 `toc_numbering_regression`）。
     - 原样保留原表**垂直居中、数字右对齐、热力底色梯度、多组彩色表头**（防 `table_craft_regression`）。
     - 未实看内容前**严禁删除原稿内嵌 `<sheet>`**（流失 ≥50% 触发 `sheet_loss_regression`）。
   - **图表必实看**：凡含 `<img>` 或 `<whiteboard>` 必须下载/导出实看并做单图 4 项快检（主标题 / 单位与基数 / 无文字断层重叠 / 与正文算术闭合）；未实看不得给 `图表实页` 高分，纯装饰配图不计入有效视觉换气。

4. **字数预算（加一减一）**
   - 除非原稿明显残缺，改稿后总字数默认控制在 **`≤ 1.05 × 原稿字数`**。每新增一块摘要或表格说明，必须同步精简旧废话段或表格文字墙。

5. **复评防重复计奖（Anti-Double-Counting）**
   - 纯表达减税改写（未新增外部实测数据、实验结果或新论点）默认锁定 `机制/启发深度（s_insight）` 不涨；禁止把首屏结论、目录跳读、句式理顺等已计入**读懂率**的改动再算进内容分。
   - 内容分仅允许因「消除宏观注水（`r_dry`）、修复算术与口径冲突（`r_numeric` / `r_boundary`）、消解多真源歧义（`s_judgment` / `s_action` ≤ `+0.8`、`r_claim` ≤ `+0.05`、`cov_req` ≤ `+0.04`）」合理上调。
   - 确有新增外部事实时传 `--new-external-evidence`；基于原稿已有数据补齐缺失的归因推导或反转条件（伴随真实认知阶跃）时传 `--new-derivation`。

---

## 二、三轮收敛顺序与复评命令

1. **Round 1（止血）**：若存在核心事实硬伤或结论越界，最优先修正事实与边界口径，解除可信度衰减。
2. **Round 2（降表达税）**：按 `rank_rewrite_roi()` 预计提分从高到低推进（常见最高 ROI 顺序：补开头结论与结构导览 → 拆段落/表格文字墙 → 消解多重否定/超长修饰链句法卡点与未解释专词 → 统一并列结构）。
3. **Round 3（挤水分与通断点）**：删去“删掉会怎样”判定的宏观注水段落提升 `G_purity`，补齐责任人×时限×验收标准行动断点。

### 修订前后复评对比标准命令

```bash
python3 "${SKILL_DIR}/scripts/grader.py" lite-score \
  --artifact revised.md \
  --assessment revised_assessment.json \
  --profile functional --audience peer --scenario decision \
  --baseline-artifact original.md \
  --baseline-score baseline_score.json \
  --baseline-import baseline_import.json \
  --current-import revised_import.json \
  --lang zh --out-md revision_report.md --html-out revision_report.html --title "修订复评"
```

> 复评报告须并列汇报修订前后的 `内容分`、`读懂率`、`实际得分`、`表达税`、`总字数变化`、`千字得分` 与原稿标色/留白保留状态；若原稿带 `--baseline-spot-check`，需同步检查单题理解防退化门禁。
