# 反事实盲测抽删、轻量三阶盲读抽查、策略 B 取证与 RLVR 导出

当任务需要**实证核定注水比例（物理抽删盲测）**、**对高风险稿件做轻量盲读抽查**、**核查高阶认知跃迁取证细节**，或**导出大模型后训练 Rubric** 时，按本手册执行。

---

## 一、端到端反事实物理抽删闭环（实锤注水比例）

用于客观裁决“某段话到底是删了毫不影响理解的纯注水，还是必要的认知台阶”：

1. **生成物理抽删与中性盲测包**
   ```bash
   python3 "${SKILL_DIR}/scripts/grader.py" ablation-prepare \
     --artifact doc.md --out-dir pack/ [--questions-json q.json] [--max-candidates 6]
   ```
   自动生成 `original.md`、`ablated_all.md`、单块变体 `variants/without_*.md` 以及零泄露中性文件名盲测包（`doc_a.md` / `doc_b.md` + `blind_packet_*.json`）。

2. **上下文隔离双盲作答（宿主中立原则）**
   - 若当前 Agent 环境支持创建**上下文隔离的子任务**（如 Claude `Task`、Codex 子会话、Antigravity `invoke_subagent`），启动两个互不可见、且未加载评分标准的独立读者子会话，分别只读 `doc_a.md` 与 `doc_b.md` 回答冻结必答题。
   - 若当前为不支持隔离子任务的单会话 CLI，请将盲测题包交由外部独立会话完成后再继续，**严禁在同一会话内自问自答伪造盲测结果**。

3. **折算实证干货上限并强制锁死**
   ```bash
   python3 "${SKILL_DIR}/scripts/grader.py" ablation-score \
     --manifest pack/ablation_manifest.json --results results.json --out pack/ablation_verdict.json
   ```
   - 自动保护导致理解下降的认知台阶块（`comprehension_drop` / `is_cognitive_scaffolding` 不计注水），反推 `empirical_r_dry_cap = 1 − confirmed_fluff_ratio`。
   - 随后在 `lite-score` 中传入 `--ablation-verdict pack/ablation_verdict.json`，程序将确定性截断 `content.r_dry ≤ empirical_r_dry_cap` 并在报告 Tab 3 渲染实证卡片。

---

## 二、轻量三阶盲读抽查（高风险决策稿推荐）

无需跑全套 60 项 Strict 流程，用 2–3 道隔离题快速检验真实可读性：

1. **生成三阶抽查题模板**（事实核对 / 固定混杂变量的换条件推演 / 取舍判断）：
   ```bash
   python3 "${SKILL_DIR}/scripts/grader.py" spot-check-template \
     --scenario decision --sub-scenario biz_data_analysis
   ```
2. **隔离盲答**：将原稿与生成的 2–3 道题交给 1 个上下文隔离的独立子任务作答（单会话无子任务环境保持默认 `unmeasured`，不伪造盲读）。
3. **带入算分与复评防退化**：
   - 初评：`lite-score ... --spot-check spot_check.json`（关键题未通过时自动将档位覆写为「暂缓发布」并在首屏亮红灯警示，读者原答归入 Tab 3）。
   - 复评：加传 `--baseline-spot-check`（或由 `--baseline-score` 自动提取），若任意单题从通过降至部分/未通过，自动触发「单题理解退化告警」。

---

## 三、策略 B 认知跃迁取证门禁与核心问题证据表

在 `decision`、`persuasion`、`comprehension` 三类分析场景中（`execution` / `aesthetic` 自动豁免）：

- **四阶核定与离散封顶**：`认知起点(B) → 事实层(I) → 归因层(R) → 决策层(D)`。
  - 核定在 `B`：`机制层 ≤ 40%`、`行动层 ≤ 30%`；
  - 核定在 `I`：`机制层 ≤ 65%`、`行动层 ≤ 55%`；
  - 核定在 `R`：`行动层 ≤ 75%`。
- **高阶强制原文举证**：
  - 申报 `R（归因层）`：须附命中正文的 `mechanism_quote` 与 `alternative_ruled_out`；
  - 申报 `D（决策层）`：须再补命中正文的 `decision_quote`、`alternative_option` 与 `reversal_condition`；引句未命中或缺项时程序自动降级核定。
  - 完全漏填 `cognitive_gain` 时按策略 B 保守压顶并拦截「可直接发布」（标示「待补阶梯核验」）；若读者起点确实未知，可显式声明 `baseline_source: "unknown"`。
- **核心问题×证据支撑表（`question_ledger`）**：支持列出 2–4 道核心问题及其支撑状态（`supported | partial | insufficient | overclaimed`）与三轨动作；任一关键题判 `overclaimed` 即触发越界衰减（等效 `1.8` 条核心硬伤）与「暂缓发布」，并压顶行动层 `≤ 50%`。
- **外部调研 vs 已有数据推导二分**：在 `cognitive_gain.external_research_gap_pts` 标明仅因外部数据/实验缺失锁死的分数后，原稿已有数据未做拆解/未写反转条件的缺口将自动划回「当前改稿可赚空间」。

---

## 四、大模型后训练 / Eval 蒸馏出口（RLVR Rubric Export）

需要导出供 GRPO / RLVR 后训练或批量自动评测使用的「Stage A 确定性惩罚上限 + Stage B 二值化对抗探针」JSON 时运行：

```bash
python3 "${SKILL_DIR}/scripts/grader.py" rubric-export --profile functional --scenario decision
```
