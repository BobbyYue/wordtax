# WordTax · 表达税（v3.4.0）

**简体中文** · [English](README.en.md)

面向 Codex、Claude Code、Cursor、Antigravity 等主流 AI Agent 的**文档价值评分、表达税诊断、手术刀改稿与低税起草工具**（原名：`the-grader`）。

一份文档写得再扎实，只要读者扫读 15 秒找不到结论、被长定语和文字墙卡住，真实传递出去的价值就会打折。WordTax 把**内容本身值多少分（`内容分 C`）**与**目标读者能读懂几成（`有效读懂率 E_eff`）**拆开度量，算出被糟糕表达白白吞掉的损耗——**`表达税 = C − C × E_eff`**，并按预计提分幅度（`ΔV`）给出 1 对 1 可直接替换的改稿处方。

[效果示例与交互教科书](#效果示例与交互教科书) · [一分钟安装与试用](#一分钟安装与试用) · [四种常用用法](#四种常用用法) · [为什么算得准且防刷分](#为什么算得准且防刷分) · [实证附录与许可](#实证附录与许可)

---

## 效果示例与交互教科书

所有报告与教科书均为**零外部 CDN 依赖的单文件 HTML**，下载后直接用本地浏览器打开即可离线交互查阅：

### 1. 三类真实诊断与改稿报告（`examples/`）

| 典型场景 | 发生了什么 | 评分拆解（`实得总分 V = C × E_eff`） | 查看原文与离线 HTML 报告 |
| :--- | :--- | :--- | :--- |
| **[高矿差壳 · 手术刀改稿前后对比](examples/zh-warehouse-decision/)** | 财务测算与风控边界极扎实，但被 600 字一逗到底字墙、文末埋结论与双重否定吞掉超一半价值；不编造任何新事实，仅做结构重组即夺回 **`+47 分`** | 初稿：`C = 87` × `E = 45%` → **`V = 39`**（表达税 `−48`）<br>改后：`C = 89` × `E = 97%` → **`V = 86`**（表达税 `−3`） | [初稿](examples/zh-warehouse-decision/draft.md) · [改后稿](examples/zh-warehouse-decision/revised.md)<br>[初稿诊断 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/draft-diagnosis.html) · [复评对比 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/revision-comparison.html) |
| **[低矿好壳 · 漂亮空壳防刷分](examples/zh-pretty-slop-trap/)** | Markdown 标题、加粗与表格极度精致（`E = 92%`），但暗藏环比减法算错（`84.0%→78.5%` 写成 `-7.5pp`）、无证据断言“唯一根因”与整段黑话口号 | `C = 1.9` × `E = 92%` → **`V = 1.8`**（低分区保留一位小数梯度，触发暂缓发布红线） | [样稿](examples/zh-pretty-slop-trap/document.md)<br>[防刷分诊断 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-pretty-slop-trap/diagnosis-report.html) |
| **[英文技术复盘（`--lang en`）](examples/en-cache-postmortem/)** | 缓存雪崩故障因果链与反证清晰，精准揪出行动项中的英文双重否定官僚缓冲句（`not unreasonable... to consider`）与缺失排期 | `C = 88` × `E = 94%` → **`V = 82`**（表达税 `−6`） | [English Postmortem](examples/en-cache-postmortem/document.md)<br>[English Diagnosis HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/en-cache-postmortem/diagnosis-report.html) |

### 2. 三部自包含交互原理手册（`appendix/reports/`）

- **[《WordTax v3.4 全景使用与架构指南》](appendix/reports/wordtax_guide.html)**（[下载离线 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_guide.html)）：覆盖 5 大场景 × 22 子场景路由、三明治执行闭环、CLI 参数与手动测试方法。
- **[《WordTax 中的数学原理》](appendix/reports/wordtax_math_principles.html)**（[下载离线 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_math_principles.html)）：从大模型交叉熵与 RLHF/RLVR 训练局限讲起，完整推导统一三因子公式、五次大版本架构演进、可证伪探针与专家挑刺视角下的局限边界（内嵌实时试算器）。
- **[《正交性、相关性与多重共线性：WordTax 公式数学体检教科书》](appendix/reports/wordtax_orthogonality_collinearity_textbook.html)**（[下载离线 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_orthogonality_collinearity_textbook.html)）：从协方差、内积与夹角余弦讲到 FWL 偏相关、VIF、距离相关 `dCor` 与 KSG 互信息，完整呈现 `v3.3 → v3.4` 消除跨模块重复扣分的实测证据。

---

## 一分钟安装与试用

全仓仅依赖 **Python 3.9+ 标准库**，**无需 `pip install` 任何第三方包**，开箱支持 Codex、Claude Code、Cursor、Antigravity 等兼容 `SKILL.md` 的 AI 宿主。

**1. 克隆到通用技能目录：**

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

**2. 打开对话直接诊断或改稿：**

```text
用 wordtax 给下面这段方案打分诊断，生成离线 HTML 报告，并告诉我先改哪两处提分最多：
（粘贴你的文档正文、本地文件路径，或已授权的飞书文档链接）
```

<details>
<summary>其他宿主目录（Claude Code / Codex / Cursor）、命令行直跑与更新方式</summary>

- **宿主专属目录**：若你的宿主从 `~/.claude/skills`、`~/.codex/skills` 或项目内 `.cursor/skills` 发现技能，将克隆目标换为对应目录下的 `wordtax`（或建立软链接 `ln -s ~/.agents/skills/wordtax ~/.claude/skills/wordtax`）即可。
- **命令行静态预扫与试跑**：无需启动大模型，可在仓库根目录直接运行纯标准库基准验证：
  ```bash
  python3 -B scripts/grader.py list-scenarios
  python3 -B evals/benchmark.py controls
  python3 -B -m unittest discover -s tests -p 'test_*.py'
  ```
- **版本更新**：在安装目录执行 `git pull --ff-only`。

</details>

---

## 四种常用用法

在对话里用自然语言交代目标即可，Agent 会自动按需加载对应模块，不会一次性把无关规范塞进上下文：

| 你想做的事 | 直接这样对 AI 说 | 触发的执行路径 |
| :--- | :--- | :--- |
| **给现成文章算分、查表达税** | “用 `wordtax` 给这篇技术方案面向跨团队同事（`peer`）打分，出 HTML 诊断书。” | **单轮快评轨**：`lite-scan` 静态几何与算术核验 → 对抗探针举证 → `lite-score` 确定性算分与 ROI 排序 |
| **按处方做手术刀改稿并复评** | “按刚才 `wordtax` 的处方帮我改一版，不准编造新数据，改完出前后对比 HTML。” | **Judge → Fix 改稿轨**：篇幅受控在 `≤ 1.05×`，自动拦截“未补外部证据却虚抬内容分”及样式/表格丢失 |
| **从零起草低表达税文档** | “参考 `wordtax` 标准，把这份实验记录写成给业务负责人看的决策复盘，写完自测。” | **写前导航 + 写后自检**：先加载 [写前高分规范](references/authoring-checklist.md) 起草，再跑 `lite-score` 达标后交付 |
| **抽水检验或隔离读者盲测** | “帮我对这篇长文跑 `wordtax` 物理抽删盲测（或三阶盲读抽查），看看删掉背景段影不影响读懂。” | **反事实隔离盲测轨**：物理挖掉疑似注水段交给无记忆隔离子 Agent 盲答，用实测阅读损失锁死干货上限 |

---

## 为什么算得准且防刷分

大模型直接当裁判给文章打分，极易陷入**“看排版漂亮就给高分、一处语病连带扣光内容分、算术加权随心情漂移”**三大通病。WordTax v3.4.0 从工程架构与数学公式两层做了硬解耦：

- **大模型只取证记账，Python 独占全部算分公式**：
  - 入口 [SKILL.md](SKILL.md) 压缩至 **7.5 KB（81 行）**；第一步 `grader.py lite-scan` 在本地完成跨格式版面几何、表格/正文算术闭合与呼吸分句卡点预扫，并动态吐出当前单场景专属的**即时填表契约（`jit_contract`）**。
  - 大模型只负责填写带原文逐字引文的对抗探针与四维客观计数账本；最终加权、封顶、总分折算与每项改稿动作的提分模拟（`rank_rewrite_roi`）**100% 由 [scripts/scoring.py](scripts/scoring.py) 确定性执行**。
- **统一三因子连乘内容公式（低分不断崖归零，烂稿也有清晰梯度）**：

  $$C = \operatorname{round}\!\left(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}\right)$$

  - **三阶条件嵌套阶梯 $C_{\text{ladder}}$**：基础覆盖不过关时自动锁死高阶洞见刷分通道，`≥ 90%` 达标即进入满分饱和平台，不逼作者为凑满分硬塞废话。
  - **信噪比纯度门控 $G_{\text{purity}} = \frac{C_{\text{ladder}}}{C_{\text{ladder}} + 1.5 P_{\text{bloat}}}$**：`≤ 10%` 润滑铺垫免罚，超出部分按信噪比双盲标定曲线平滑衰减。
  - **连续可信度衰减 $G_{\text{trust}} = e^{-0.19(n_{\text{core}} + 1.8 n_{\text{over}})^{1.5}} \cdot 0.15^m$**：统一整合事实硬伤与无证据强下结论（`overclaimed`），彻底消除旧减法模型在低分段归零丧失区分度的问题（44 篇外部公开文档双盲成对一致率 **`21/21`**）。
- **分句级句法解耦 + 双层动态非对称读懂率（消除跨模块双重扣分）**：

  $$V = C \times E_{\text{eff}}, \qquad E_{\text{eff}} = \left(E_{\text{top}}^{\alpha_s} \cdot \left(P_{\text{skim\_stay}}^{\gamma_{\text{stay}}(s, L)} \cdot P_{\text{decode}}\right)^{1 - \alpha_s}\right)^{\gamma_{\text{cd}}(s)}$$

  - **正交边界切割**：整段车轱辘话唯一归口内容纯度 `r_dry`；表达第四维 **`句式流畅度（E4.s_syntax）`** 按呼吸分句仅统计超 32 字无停顿长分句、`≥ 3` 层“的”字链、多重否定与核心数字汉字长串，并以 `s_syntax + 0.25` 刚性封顶解码率 $P_{\text{decode}}$。跨模块相关系数从 `+0.947` 降至 **`+0.162`**，2×2 正交双盲集达到 **`r = 0.9886`、`2/2` 关键对决全过**。
  - **场景动态弹性**：长文自动收紧扫读留存门 $\gamma_{\text{stay}}(s, L)$；分析决策场景（$\gamma_{\text{cd}} = 0.85$）保护“高矿微瑕稿”胜过“漂亮空壳”，即时消息场景（$\gamma_{\text{cd}} = 1.05$）优先奖惩一眼扫读效率。
- **三级防手软硬门禁**：
  - **引文子串硬核验**：高阶认知跃迁（归因层 `R` / 决策层 `D`）与探针 `pass` 必须在原文精确匹配到机制引句、排除替代解释与反转条件，贴不出真引文由代码自动降级封顶。
  - **单缺陷唯一归属**：`validate_defect_ledger` 强制同一原文片段只能归属单一维度，跨模块重复记账直接报错打回自愈。

---

## 仓库结构

```text
wordtax/
├── SKILL.md                  # 跨宿主渐进式披露入口（7.5 KB，启动仅加载 154 字摘要）
├── config/                   # 唯一参数真源：scoring.json (v3.4.0)、22 子场景 lenses.json、probes.json
├── scripts/                  # 纯标准库确定性引擎：grader.py、scoring.py、metrics.py、content_verifiers.py、report_template.py
├── references/               # 按需加载专题手册：grading.md、glossary.md、rewrite-and-feishu.md、ablation-and-spotcheck.md 等
├── assets/                   # 离线字词频表与语言学规范参考（通用规范汉字表 TGH-2013、NGSL、CMUdict）
├── examples/                 # 3 组中英文开箱样稿与实机渲染的离线单文件 HTML 诊断/复评报告
├── evals/                    # 纯标准库对照基准与盲评协议工具（benchmark.py）
├── appendix/                 # A–K 共 11 组心理物理与双盲标定实证附录 + 5 份离线 HTML 教科书/打标台
├── tests/                    # 550+ 项纯标准库回归测试与 Node DOM 快照测试
└── tools/check_repository.py # 版本同步、渐进披露预算、断链与公开隐私边界自动门禁
```

---

## 实证附录与许可

[技能总纲](SKILL.md) · [评分公式规范](references/grading.md) · [中英术语真源](references/glossary.md) · [改稿与保真规范](references/rewrite-and-feishu.md) · [抽删与盲读规范](references/ablation-and-spotcheck.md) · [11 组实证标定附录（A–K）](appendix/README.md) · [评价基准](evals/README.md) · [版本记录](CHANGELOG.md)

原创代码、公式设计与方法文档采用 [MIT License](LICENSE)；`assets/` 内置的公开语言学词表（TGH-2013、NGSL、CMUdict、NLTK tagger model）遵循各自目录内的原始开源/公开许可声明。
