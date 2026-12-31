# WordTax 统一中英文术语对照表（Single Source of Truth）

> **强制命名规范**：面向人类读者、对话汇报、HTML/Markdown 报告与宣讲材料时，**一律使用本表中的「标准中文名」或「标准英文全称」**（如 `口径严谨 / Data & Scope Rigor`、`干货占比 / Substance Ratio`），**严禁向读者裸露内部 JSON/代码变量缩写**（如 `C_rigor`、`r_dry`、`E1.lead_hit`、`P_bloat`、`truth_gate`）。代码变量名仅限脚本与 JSON 接口内部使用。

---

## 一、顶层总分与核心概念（6 项）

| 标准中文名 | 标准英文全称 | 一句话说明 | 内部代码字段（仅开发对照） |
|---|---|---|---|
| **实际得分** | Final Score | 内容总分 × 读懂率（0–100 分；Lite 为静态预估，Strict 结合盲读验收） | `V` |
| **内容总分** | Content Score | 文章本身有多少真东西（0–100 分） | `C` |
| **读懂率** | Readability Rate | 基于稿面特征估算的读者等效读懂比例（0%–100%）：两层因果动态柯布-道格拉斯 $E_{\text{raw}}^{\,\gamma_{\text{cd}}(s)}$，其中篇幅弹性 $\gamma_{\text{stay}}(s, L)$ 仅作用于结构跳读留存门，节内解码保持 1.0 刚性 | `E` |
| **矿石/空壳画像** | Ore / Shell Profile | 自动区分「高潜矿石稿（内容硬、表达差，宜做手术去税）」与「空壳包装稿（排版好、干货薄，必先补内容）」 | `ore_shell_profile` |
| **阅读结果** | Reader Outcomes | 关键题与全部题的完成情况、误解原答与验收状态。Lite 未测。 | `reader_outcome` |
| **表达税** | Word Tax | 因表达摩擦白白折损的分数 = 内容总分 − 实际得分 | `tax` |
| **当前改稿上限** | Rewrite Ceiling | 不做新研究、只靠改稿最高能拿到的分数 = `100 − (场景研究满分 − 研究价值得分)` | `rewrite_cap` |

---

## 二、内容总分的三阶嵌套阶梯 + 两条零分段乘法因子

| 标准中文名 | 标准英文全称 | 权重 / 机制 | 一句话说明 | 内部代码字段 |
|---|---|---|---|---|
| **第 1 阶 · 事实层** | Tier 1 · Facts & Data | 场景动态满分 $W_1$（如决策 44 / 执行 32） | 必答覆盖、出处支持与数字闭合；作为底座决定上层放行系数 $\tilde{r}_1 = \min(1, r_1/0.90)$ | `C_facts` |
| **第 2 阶 · 机制层** | Tier 2 · Mechanism & Bounds | 场景动态满分 $W_2$（如决策 26 / 科普 48 / 执行 0） | 机制洞见（排除替代解释）与边界诚实；乘底座放行系数生效 | `C_reasoning` |
| **第 3 阶 · 行动层** | Tier 3 · Decisions & Action | 场景动态满分 $W_3$（如决策 30 / 执行 68） | 判断取舍、反转条件与可执行性；乘前两阶传导系数生效 | `C_action` |
| **下层传导折损** | Lower-Tier Nesting Drag | `C_flat − C_ladder`（下层 ≥90% 时为 0） | 下层事实或机制低于 90% 时对上层结论自动产生的折损（防“空中楼阁”高分） | `nesting_drag` |
| **纯度留存（信噪比）** | Purity Retention (SNR) | `G_purity = C_ladder / (C_ladder + 1.5 · P_bloat)`（注水 ≤10% 免罚） | 注水噪声强度按 1.5 次方递增，通过信噪比公式对内容底座平滑稀释：空壳稿按比例缩水更狠、全程单调且恒大于 0 | `G_purity` / `P_bloat`（`C_lean=0`） |
| **可信度衰减（硬伤与越界）** | Trust Decay (Core Flaw & Overclaim) | `G_trust = e^(-0.19 · (n_core + 1.8 · n_over)^1.5) · 0.15^m` | 将核心硬伤、结论越界（双盲标定 1.8 倍等效权重）与根基伪造合并为单条平滑衰减曲线；全程无断崖归零，同时触发 ≥5 核心硬伤/伪造「拒绝发布」与越界「暂缓发布」行动红线 | `G_trust` / `n_trust_eff`（兼容 `accuracy_cap` / `overclaim_cap`） |

---

## 三、全部 22 项底层评测指标（内容 9 项 + 表达 13 项）

### A. 内容底层指标（8 项评分 + 硬伤封顶）

| 所属阶梯 / 闸门 | 标准中文名 | 标准英文全称 | 量程与权重 | 一句话说明 | 内部代码字段 |
|---|---|---|---|---|---|
| 第 1 阶·事实层 | **必答覆盖率** | Answer Coverage | `0%–100%`（按场景配权） | 写前核心必答问题的实质覆盖比例 | `cov_req` |
| 第 1 阶·事实层 | **出处支持率** | Source Backing | `0%–100%`（按场景配权） | 关键外部事实绑定可读来源、链接与口径归属的比例 | `r_claim` |
| 第 1 阶·事实层 | **数字闭合率** | Number Accuracy | `0%–100%`（按场景配权） | 正文、表格与图表数字的算术闭合与口径一致度 | `r_numeric` |
| 第 2 阶·机制层 | **机制/启发深度** | Mechanism / Insight Depth | `0–10 分`（按场景配权） | 超越常识与表象的真实归因拆解与替代解释排除 | `s_insight` |
| 第 2 阶·机制层 | **边界诚实度** | Boundary Honesty | `0%–100%`（按场景配权；执行类归入行动层） | 时间窗、适用门槛、前提与反例交代是否诚实 | `r_boundary` |
| 第 3 阶·行动层 | **判断清晰度** | Judgment Clarity | `0–10 分`（按场景配权） | 是否给出明确结论、选项取舍与反转条件，不和稀泥 | `s_judgment` |
| 第 3 阶·行动层 | **可执行性** | Actionability | `0–10 分`（按场景配权） | 读者读完能否直接落地行动、无需猜测下一步 | `s_action` |
| 横切·纯度闸门 | **干货占比** | Substance Ratio | `0%–100%`（纯度闸门 `0..−41` 分） | 去掉废话后的有效内容占比（注水 ≤10% 免罚；>10% 按 1.5 次方统一扣减） | `r_dry` |
| 横切·硬伤闸门 | **硬伤封顶** | Accuracy Cap | `0–100`（5 步比例加速封顶） | 仅计核心硬伤 0–4 条 + ≥5 条/伪造归零；局部瑕疵不计入 | `accuracy_cap` |

### B. 表达（读懂率）四维 13 项底层指标

| 所属维度（中/英） | 标准中文名 | 标准英文全称 | 维内权重 | 一句话说明 | 内部代码字段 |
|---|---|---|---:|---|---|
| **入口（Entry）** | **开头结论** | Lead Clarity | 40% | 首屏是否一眼交代核心结论 | `lead_hit` |
| **入口（Entry）** | **结构导览** | Structure Preview | 32% | 开篇是否预告全文板块顺序与跳读入口 | `roadmap_preview` |
| **入口（Entry）** | **目录跳读** | Heading Navigation | 28% | 标题层级是否清楚、支持跳读定位 | `heading_nav` |
| **结构（Structure）** | **格式统一** | Format Consistency | 40% | 并列章节、条目与表格是否采用统一模板 | `r_uniform` |
| **结构（Structure）** | **逻辑连贯** | Logical Flow | 40% | 推进顺序、因果衔接、前后自洽与指代清晰（跨章重复归干货占比，不在此重复扣分） | `r_coherence` |
| **结构（Structure）** | **一节一事** | Section Focus | 20% | 每节是否聚焦单一主题、不杂糅多话题 | `r_one_job` |
| **版面（Layout）** | **文字墙率** | Text Wall Rate | 36%（反向） | 超长密集段落占可见正文比例（越低越好，0% 满分） | `r_wall` |
| **版面（Layout）** | **视觉锚点 × 左缘前置** | Visual Anchors & Left-Edge Front-Loading | 24% | 加粗密度落在健康区间（5%–28%）且锚点置于 F 型行首左缘热区（含精炼无弱前缀标题与紧凑表首列） | `s_anchor` + `f_left_edge` |
| **版面（Layout）** | **版面密度** | Layout Density | 24% | 首屏字数、表格格长、呼吸感与视觉换气节奏 | `s_layout` |
| **版面（Layout）** | **图表实页** | Visuals & Page | 16% | 配图/画板 4 项快检与原稿语义标色/留白保真度 | `s_page` |
| **文字（Wording）** | **例子从属** | Example Discipline | 30% | 例子是否简短从属观点、不抢正戏 | `r_example_sub` |
| **文字（Wording）** | **句式流畅度** | Sentence Clarity | 40% | 单呼吸子句多层嵌套、多重否定、汉字长数字、指代歧义与绕弯病句（整段废话注水唯一归口干货占比，禁止跨模块重复扣分） | `s_syntax`（兼容 `s_purity`） |
| **文字（Wording）** | **术语易懂** | Term Clarity | 30% | 面向目标读者时生僻词/专业术语是否就地解释 | `r_term` |

---

## 四、可证伪对抗探针与联动重罚规则（7 探针 + 4 联动）

### A. 7 根可证伪对抗探针

| 层级 | 标准中文名 | 标准英文全称 | 核验焦点 | 内部代码 ID |
|---|---|---|---|---|
| 通用核心 | **删掉会怎样？** | Trim Test | 抽删疑似注水块后必答题是否零受损 | `delete_impact` |
| 通用核心 | **是不是正确的废话？** | Insight Value Test | 能否举出原文引文支撑非显而易见洞察 | `non_obvious` |
| 通用核心 | **边界、口径、反例呢？** | Bounds & Claims Check | 时间窗、口径、前提与反例是否自洽诚实 | `boundary_counterexample` |
| 通用核心 | **读者读完卡在哪一步？** | Reader Friction Check | 首次读者从首屏到落地的首个猜测卡点 | `reader_bottleneck` |
| 垂类·决策 | **分母与基线探针** | Denominator & Baseline Check | 涨幅与排名是否附分母、基数与统一对比周期 | `denominator_baseline` |
| 垂类·方案 | **取舍与失败模式探针** | Tradeoffs & Rollback Check | 是否写清放弃的代价与失败降级/回滚路径 | `tradeoff_failure_mode` |
| 垂类·观点 | **换主语测试** | Subject Swap Test | 主语换成竞品后核心论断是否依然成立（专杀套话） | `subject_swap_test` |

### B. 4 条联动重罚规则（Compound Caps）

| 标准中文名 | 标准英文全称 | 触发条件与封顶效果 | 内部代码 ID |
|---|---|---|---|
| **双严谨探针联动** | Dual Rigor Cap | 「边界、口径、反例」+「分母与基线」同未通过 → **口径严谨 ≤ 11 / 20** | `dual_rigor_fail` |
| **空洞注水联动** | Empty Fluff Cap | 「删掉会怎样？」+「是不是正确的废话？」同未通过 → **研究价值 ≤ 22 / 40 且 内容总分 ≤ 45** | `empty_fluff_combo` |
| **双核心探针联动** | Two-Core-Fail Cap | ≥ 2 项通用核心探针未通过 → **内容总分 ≤ 68**（禁止进 70+ 良稿区） | `multi_core_fail_2` |
| **三核心探针联动** | Three-Core-Fail Cap | ≥ 3 项通用核心探针未通过 → **内容总分 ≤ 55 且 实际得分 ≤ 50** | `multi_core_fail_3` |

### C. 认知跃迁阶梯、核心问题证据表与轻量盲读抽查

| 标准中文名 | 标准英文全称 | 含义与角色 | 内部代码 ID |
|---|---|---|---|
| **认知起点** | Reader Baseline | 评阅原点声明（读者阅读前已知什么、未解决什么；作为增量参照零点，不占独立维度分） | `cognitive_gain.baseline_assumption` |
| **认知跃迁阶梯** | Cognitive Transition Ladder | 有向跃迁 `认知起点 → 事实层 → 归因层 → 决策层`；策略 B 强制原文取证核验，驱动单项封顶与阶梯离散上限（报告层禁裸露单字母） | `cognitive_gain.reached_rung` |
| **核心问题证据表** | Key Question Evidence Matrix | 逐题核对「核心问题 × 证据支撑状态（已支撑/部分支撑/证据不足/结论越界）× 三轨动作」，越界即触发越界闸门 | `question_ledger` |
| **已有数据补推理缺口** | Existing-Data Derivation Gap | 用原稿已有材料补齐拆解或反转条件即可赚回的分数（不锁死改稿上限） | `ceilings.derivation_editable_gap` |
| **轻量三阶盲读抽查** | 3-Tier Blind Spot-Check | 面向高风险稿件的 2–3 题隔离盲读（事实核对 / 换条件推演 / 取舍判断），关键题未通过强制「暂缓发布」且复评检查单题防退化 | `reader_outcome.source=lite_spot_check` |
