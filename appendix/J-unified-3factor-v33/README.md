# 附录 J · v3.3.0 统一三因子内容公式与双盲参数标定（44 篇外部公开样稿）

本目录归档 WordTax **v3.3.0** 将内容分升级为统一三因子连乘架构

$$C = \operatorname{round}\!\left(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}\right)$$

背后的全部外部公开评测数据、双模型成对盲排投票及两轮独立超参数双盲标定记录。所有样稿均来自外部公开领域与合成技术/商业场景，不包含任何内部组织数据。

---

## 1. 核心验证结论

1. **44 篇外部公开文档（22 组成对盲排：16 组中文 + 6 组英文）**：
   - 双盲评审（Flash + Pro）达成一致的 **21 组对决中，v3.3.0 命中 `21/21`（`100%`）**；与 Pro 独立盲排达成 **`22/22`（`100%`）** 完全一致。
   - 彻底消除旧版加减法混合架构在低分区间出现的“负分截断归零、烂稿之间失去梯度”缺陷，确保任意非红线稿件均具备严格正梯度（$C \in (0, 100]$）。
2. **信噪比纯度门控系数 $\lambda = 1.5$ 独立双盲标定（`N = 16`）**：
   - 在 $G_{\text{purity}} = \frac{C_{\text{ladder}}}{C_{\text{ladder}} + \lambda \cdot P_{\text{bloat}}}$ 下，双盲跨模型评分信度 `Pearson r = 0.9991`（`MAE = 1.38`）。
   - $\lambda = 1.5$ 取得 **`r = 0.9929`、Identity $R^2 = +0.9848$、`MAE = 2.39`、成对胜负 `4/4`**，与全局网格最优解 $\lambda = 1.6$（$R^2 = 0.9861$）几乎重合且具备最清晰的物理信噪比解释。
3. **无证据越权结论相对危害权重 $w_{\text{over}} = 1.8$ 独立双盲标定（`N = 16`）**：
   - 在统一连续可信度衰减 $G_{\text{trust}} = \exp\!\left(-0.19 \cdot (n_{\text{core}} + w_{\text{over}} \cdot n_{\text{over}})^{1.5}\right) \cdot 0.15^m$ 下，$w_{\text{over}} = 1.8$ 实证对齐双盲读者对“单处局部事实硬伤 vs 核心问题无证据强下结论”的惩罚比值（`4/4` 关键成对检验全过）。

---

## 2. 目录文件清单

| 文件 | 说明 |
| :--- | :--- |
| `public_manifest_p01_p10.json` / `public_manifest_p11_p22.json` | 22 组（44 篇）外部公开跨语种评测对的元数据与篇幅分布 |
| `wordtax_assessments_p01_p10.json` / `wordtax_assessments_p11_p22.json` | 44 篇样稿的结构化评估账本输入 |
| `deterministic_p01_p10.json` / `deterministic_p11_p22.json` | `lite-scan` 确定性版面与校验测量快照 |
| `blind_flash_p01_p10.json` / `blind_pro_p01_p10.json` | P01–P10 双模型隔离成对盲排原始投票 |
| `blind_flash_p11_p22.json` / `blind_pro_p11_p22.json` | P11–P22 双模型隔离成对盲排原始投票 |
| `unsealed_p01_p10_results.json` / `unsealed_p11_p22_results.json` | 启封后的成对准确率与分差对照结果 |
| `lambda_calibration_summary.json` / `sealed_lambda_map.json` | $\lambda = 1.5$ 信噪比纯度系数双盲标定汇总与匿名映射表 |
| `blind_flash_lambda.json` / `blind_pro_lambda.json` | $\lambda$ 标定集双模型独立盲评原始打分 |
| `sealed_w_over_map.json` / `blind_flash_w_over.json` / `blind_pro_w_over.json` | $w_{\text{over}} = 1.8$ 越权结论危害权重双盲标定映射与原始打分 |
