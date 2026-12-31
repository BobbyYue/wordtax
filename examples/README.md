# WordTax v3.4 开箱示例集（Examples）

本目录收录 3 组完全基于公开/虚构业务场景构建的端到端诊断与改稿样例。所有 `.html` 报告均由 `python3 scripts/grader.py lite-score` 实机生成，**零外部 CDN 依赖**，下载后直接用本地浏览器打开即可查看交互式瀑布图、22 项审计徽章与三轨 1 对 1 对照处方。

| 示例目录 | 典型画像与演示重点 | 核心得分拆解（`V = C × E_eff`） | 原文与离线 HTML 报告 |
| :--- | :--- | :--- | :--- |
| **[`zh-warehouse-decision/`](zh-warehouse-decision/)** | **高矿差壳 → Judge → Fix 手术刀改稿**：财务与敏感性测算扎实，但被 600 字一逗到底字墙、末尾埋结论与双重否定吞掉一半价值；改稿在不编造任何新事实的前提下净夺回 `+47` 分 | 初稿：`C = 87` × `E = 45%` → **`V = 39`**（表达税 `−48`）<br>改后：`C = 89` × `E = 97%` → **`V = 86`**（表达税 `−3`） | [初稿](zh-warehouse-decision/draft.md) · [改后稿](zh-warehouse-decision/revised.md)<br>[初稿诊断 HTML](zh-warehouse-decision/draft-diagnosis.html) · [前后复评对比 HTML](zh-warehouse-decision/revision-comparison.html) |
| **[`zh-pretty-slop-trap/`](zh-pretty-slop-trap/)** | **低矿好壳 · 漂亮空壳防刷分**：Markdown 标题、加粗与表格极度工整（`E = 92%`），但暗藏环比减法算错、无证据断言“唯一根因”与整段黑话口号，被确定性门禁精准刺穿 | `C = 1.9` × `E = 92%` → **`V = 1.8`**（`< 10` 分保留一位小数梯度，触发暂缓发布红线） | [样稿](zh-pretty-slop-trap/document.md)<br>[防刷分诊断 HTML](zh-pretty-slop-trap/diagnosis-report.html) |
| **[`en-cache-postmortem/`](en-cache-postmortem/)** | **英文技术故障复盘（`--lang en`）**：因果链与监控反证清晰，精准定位行动项中的英文双重否定官僚缓冲句（`not unreasonable... to consider`）与缺失排期 | `C = 88` × `E = 94%` → **`V = 82`**（表达税 `−6`） | [English RFC](en-cache-postmortem/document.md)<br>[English Diagnosis HTML](en-cache-postmortem/diagnosis-report.html) |

---

## 本地复跑命令

在仓库根目录可直接用标准库 Python 重跑任意示例：

```bash
# 复跑中文初稿诊断
python3 -B scripts/grader.py lite-score \
  --artifact examples/zh-warehouse-decision/draft.md \
  --assessment examples/zh-warehouse-decision/draft-assessment.json \
  --profile functional --audience peer --scenario decision --sub-scenario proposal_prd --lang zh

# 复跑 Judge -> Fix 改稿前后复评对比
python3 -B scripts/grader.py lite-score \
  --artifact examples/zh-warehouse-decision/revised.md \
  --assessment examples/zh-warehouse-decision/revised-assessment.json \
  --baseline-artifact examples/zh-warehouse-decision/draft.md \
  --baseline-score examples/zh-warehouse-decision/draft-score.json \
  --profile functional --audience peer --scenario decision --sub-scenario proposal_prd --lang zh
```
