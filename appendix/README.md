# WordTax 实证标定附录（Empirical Calibration Appendix · v2.3–v3.4.0）

本目录归档 WordTax（v2.3–v3.4.0）所有公式参数、阈值、权重、三阶嵌套阶梯、F 型因果读懂率、两层动态非对称柯布-道格拉斯弹性、统一三因子内容公式及分句级句法解耦正交性检验背后的**原始盲测数据、测试样本、复现脚本与方法论教科书**，定位等同于学术论文的补充材料（Supplementary Materials）。

> **运行隔离说明**：日常打分与改稿流程**无需读取**本目录；`scripts/freeze_runtime.py` 仅扫描 `SKILL.md`、`config/`、`references/`、`scripts/`、`assets/` 与 `agents/`，本目录不产生任何运行时上下文开销。

---

## 附录总索引（A–K · 一一对应 `config/scoring.json` 中的标定参数）

| 附录 | 对应标定结论 | 样本与盲测规模 | 核心结果文件 | 复现脚本与样本 |
| :--- | :--- | :--- | :--- | :--- |
| **[A · 读懂率弃读曲线](A-readability-scurve-88/)** | 有效读懂率短板宽容带封顶与 `1.5` 次方加速弃读心理物理形态（$R^2 = 0.955$） | **88 次跨模型盲读**（56 场 + 平衡设计 32 场） | [`round2_balanced_32/summary_joint_88.json`](A-readability-scurve-88/round2_balanced_32/summary_joint_88.json) | 分层统计归档（[`README.md`](A-readability-scurve-88/README.md)） |
| **[B · 注水双形态曲线](B-fluff-psychophysics-126/)** | 整块注水与句内分散注水的心理物理扣减斜率标定 | **126 次跨模型双形态盲测**（54 场 + 72 场） | [`pilot_block_54/summary.json`](B-fluff-psychophysics-126/pilot_block_54/summary.json)<br>[`dual_form_72/summary_path_a.json`](B-fluff-psychophysics-126/dual_form_72/summary_path_a.json) | 分层统计归档（[`README.md`](B-fluff-psychophysics-126/README.md)） |
| **[C · 表达四维权重与防串扰](C-expression-weights-and-human-ranking/)** | 功能文档表达四维权重 `28 / 24 / 28 / 20`；四维客观账本 + 单缺陷唯一归属（跨维评分串扰误扣 `−64%`、64 格跨模型 MAE `0.0266`） | **96 场跨模型盲排 + 12 场人工盲排 + 16 份正交单维退化样本** | [`analysis_summary.json`](C-expression-weights-and-human-ranking/analysis_summary.json)<br>[`wordtax_human_blind_votes_2026-12-09.json`](C-expression-weights-and-human-ranking/wordtax_human_blind_votes_2026-12-09.json) | `secret_key.json`、`raw_subagent_outputs.json`（已脱敏） |
| **[D · 版面物理阈值](D-layout-thresholds-120/)** | 文字墙阈值 `125 字`、表格单格 `20 字`、连续纯文本疲劳阈值 `1,200 字` | **120 场跨模型盲测**（P1 三臂 90 场 + Arm3b 30 场） | [`p1_90/summary_p1_layout.json`](D-layout-thresholds-120/p1_90/summary_p1_layout.json)<br>[`arm3b_30/summary_arm3b.json`](D-layout-thresholds-120/arm3b_30/summary_arm3b.json) | 分层统计归档（[`README.md`](D-layout-thresholds-120/README.md)） |
| **[E · 五大场景内容权重](E-scenario-weights-80/)** | 5 大场景专属评分卡配权（决策评审 / 执行操作 / 深度认知 / 说服提案 / 审美叙事） | **80 场双方法交叉标定**（单维敲除 64 场 + 预算直配 16 场） | [`v2_dual_80/summary_dual_80.json`](E-scenario-weights-80/v2_dual_80/summary_dual_80.json) | 分层统计归档（[`README.md`](E-scenario-weights-80/README.md)） |
| **[F · 反事实抽删与 v2.4 A/B](F-counterfactual-ablation/)** | 反事实物理抽删锁死干货上限（`empirical_r_dry_cap`）与规则 A/B 验证 | 逐块/批量反事实盲测包 + **12 场 Blind A/B** | [`ab_probe_experiment/blind_run_pack/ablation_verdict.json`](F-counterfactual-ablation/ab_probe_experiment/blind_run_pack/ablation_verdict.json)<br>[`v24_blind_ab/ab_results_12.json`](F-counterfactual-ablation/v24_blind_ab/ab_results_12.json) | `results_batch.json` + [`README.md`](F-counterfactual-ablation/README.md) |
| **[G · v3.0.0 三阶嵌套阶梯](G-nested-ladder-v3/)** | 验证三阶条件嵌套阶梯 $C_{\text{ladder}}$（90% 饱和平台）优于平坦加权与纯连乘（业务分析 `Spearman = 1.0000`、`0/15` 逆序；全集 `r = 0.9755`） | **8 篇跨场景匿名样稿 × 双模型独立盲读** | [`formula_scores.json`](G-nested-ladder-v3/formula_scores.json) | `Doc_A–H.md` + `all_8_blind_samples.md` |
| **[H · v3.1.0 F 型左缘前置与因果读懂率](H-fpattern-causal-readability/)** | 验证首屏切题锚点 + 串联非补偿扫读留存门（含确定性左缘前置 $f_{\text{left\_edge}}$）× 节内解码（`0/41` 逆序，`r = 0.969`） | **5 组 10 篇匿名受控样稿 × 双模型体验盲读** | [`blind_flash.json`](H-fpattern-causal-readability/blind_flash.json)<br>[`blind_pro.json`](H-fpattern-causal-readability/blind_pro.json) | `build_exp.py` + `analyze_results.py` + `docs/Doc_01–10.md` |
| **[I · v3.2.0 两层动态非对称柯布-道格拉斯](I-asymmetric-elasticity/)** | 验证篇幅留存弹性 $\gamma_{\text{stay}}(s, L)$ 与顶层场景弹性 $\gamma_{\text{cd}}(s)$（`N = 20` 跨场景 `r = 0.9747`、核心矿石/空壳排序 `0/15` 逆序） | **5 场景 × 4 原型 × 20 篇独立样稿 × 双模型盲读** | [`blind_ratings_n20.json`](I-asymmetric-elasticity/blind_ratings_n20.json)<br>[`README.md`](I-asymmetric-elasticity/README.md) | `verify_v32_n20_joint.py` + `samples/S01–S20.md` |
| **[J · v3.3.0 统一三因子内容公式](J-unified-3factor-v33/)** | 验证 $C = C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}$ 消除低分归零断崖，双盲标定信噪比系数 $\lambda = 1.5$（`r = 0.9929`）与越权结论权重 $w_{\text{over}} = 1.8$ | **44 篇外部公开跨语种文档（22 组成对对决）+ 32 场超参双盲标定** | [`lambda_calibration_summary.json`](J-unified-3factor-v33/lambda_calibration_summary.json)<br>[`unsealed_p01_p10_results.json`](J-unified-3factor-v33/unsealed_p01_p10_results.json)<br>[`unsealed_p11_p22_results.json`](J-unified-3factor-v33/unsealed_p11_p22_results.json) | [`README.md`](J-unified-3factor-v33/README.md) + 22 组盲评与评估账本 |
| **[K · v3.4.0 全公式正交检验与句法解耦](K-orthogonality-syntax-decoupling-v34/)** | FWL / VIF / dCor / KSG-MI 全量正交审计；分句级 `E4.s_syntax` 解耦将 $C \times E4$ 跨模块相关从 `+0.947` 降至 `+0.162`，2×2 正交双盲集从 `r = 0.530, 0/2` 跃升至 **`r = 0.9948, R² = +0.9797, 2/2`** | **44 篇全公式共线性审计 + 8 篇 2×2 正交封存双盲集（Flash + Pro）** | [`sealed_2x2_map.json`](K-orthogonality-syntax-decoupling-v34/sealed_2x2_map.json)<br>[`blind_flash_2x2.json`](K-orthogonality-syntax-decoupling-v34/blind_flash_2x2.json)<br>[`blind_pro_2x2.json`](K-orthogonality-syntax-decoupling-v34/blind_pro_2x2.json) | [`verify_v34_2x2.py`](K-orthogonality-syntax-decoupling-v34/verify_v34_2x2.py) + `samples/Doc_01–08.md` |

---

## 交互式原理教科书与方法手册（`reports/`）

五份零外部依赖的自包含离线 HTML，下载后直接用浏览器打开即可阅读完整推导、交互试算与实证图表（仅供人类读者查阅，不进入 Agent 运行时上下文）：

- **[wordtax_guide.html](reports/wordtax_guide.html)**：《WordTax v3.4 全景使用与架构指南》——面向使用者与工程接入者的完整功能导览、场景路由、三明治流水线与 CLI 手册。
- **[wordtax_math_principles.html](reports/wordtax_math_principles.html)**：《WordTax 中的数学原理（v3.4）》——从大模型交叉熵与 RLHF/RLVR 训练背景出发，系统推导统一三因子内容公式、双层动态读懂率、五次关键架构演进、可证伪探针及专家挑刺局限。
- **[wordtax_orthogonality_collinearity_textbook.html](reports/wordtax_orthogonality_collinearity_textbook.html)**：《正交性、相关性与多重共线性：WordTax 公式数学体检教科书》——从协方差、内积与夹角余弦讲到 FWL 偏相关、VIF、距离相关 `dCor` 与 KSG 互信息，完整呈现 v3.3 → v3.4 正交解耦实测数据。
- **[wordtax_blind_experiment_methodology.html](reports/wordtax_blind_experiment_methodology.html)**：《表达四维权重盲测实验设计、计算全过程与迭代方法论》——详述 Bradley-Terry（条件 Logit）求解、96 场跨模型 vs 12 场人工盲排对比与零和不可识别规避方法。
- **[human_blind_ranking_bench.html](reports/human_blind_ranking_bench.html)**：《文档人工盲排打标台》——离线交互页面，可直接开展人工成对盲排投票并实时拟合四维权重（公开版 `D1` 案例已替换为独立虚构零售 SaaS 周度诊断演示）。

---

## 示例与公开边界

公开仓库遵循严格的脱敏边界：早期标定附录 `A–F` 仅保留纯数值统计汇总与匿名盲排投票矩阵（确保 `python3 -B evals/benchmark.py historical` 完整可复跑），不包含任何内部业务文档原文、客户代号、原始业务字段或内部链接；附录 `G–K` 及 `examples/` 中全部样稿均为独立构建的公开/虚构场景材料。
