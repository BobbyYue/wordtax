# WordTax · 表达税（v3.4.0）

**简体中文** · [English](README.en.md)

**核心定位**：WordTax 把文档的**内容含金量（`内容分 C`）**与**读者吸收率（`有效读懂率 E_eff`）**拆开测量，算出糟糕表达吞掉的价值损耗（**`表达税 = C − C × E_eff`**），并按预计提分（`ΔV`）给出 1 对 1 改稿处方。

全仓仅用 **Python 3.9+ 标准库**，零第三方依赖，支持 Codex、Claude Code、Cursor 与 Antigravity；在 44 篇跨语种公开样稿上达成 **`21/21` 双盲胜负一致**。

路线：[真实案例](#真实诊断案例) → [安装与用法](#一分钟安装) → [计分与防刷原理](#三明治算分闭环) → [深度交互手册](#交互原理手册) → [适用边界与导览](#适用边界与局限)。

---

## 真实诊断案例

所有报告均为**零外部依赖的单文件 HTML**，下载后直接用浏览器离线打开，即可查看总分瀑布图与 1 对 1 改稿处方：

| 案例类型 | 核心痛点与验证点 | 得分拆解（`V = C × E`） | 原文与离线报告 |
| :--- | :--- | :--- | :--- |
| **高矿差壳改稿** | 测算扎实但困于 600 字逗号墙，仅靠结构重组夺回 `+47` 分 | 初稿 `87 × 45% = 39`<br>改后 `89 × 97% = 86` | [初稿](examples/zh-warehouse-decision/draft.md) · [改后稿](examples/zh-warehouse-decision/revised.md)<br>[初稿 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/draft-diagnosis.html) · [对比 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/revision-comparison.html) |
| **漂亮空壳防刷** | 排版精致（`E = 92%`），但环比算错且无证据强下唯一根因 | `1.9 × 92% = 1.8`<br>（触发暂缓发布） | [样稿](examples/zh-pretty-slop-trap/document.md)<br>[诊断 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-pretty-slop-trap/diagnosis-report.html) |
| **英文故障复盘** | 因果反证扎实，精准揪出行动项双重否定缓冲句与漏排期 | `88 × 94% = 82`<br>（表达税 `−6`） | [English RFC](examples/en-cache-postmortem/document.md)<br>[Report HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/en-cache-postmortem/diagnosis-report.html) |

---

## 一分钟安装

**第 1 步 · 克隆到通用技能目录**（无需 `pip install` 任何包）：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

**第 2 步 · 在对话中直接调用**（报告语言自动对齐提问语言）：

```text
用 wordtax 给下面这篇方案打分诊断，生成离线 HTML 报告，并列出提分最高的两处修改：
（粘贴正文、本地文件路径，或已授权的在线文档链接）
```

- **其他宿主目录**：Claude Code、Codex 或 Cursor 用户，可克隆或软链至 `~/.claude/skills/wordtax`、`~/.codex/skills/wordtax` 或 `.cursor/skills/wordtax`。
- **本地无模型自检**：在仓库根目录运行 `python3 -B -m unittest discover -s tests -p 'test_*.py'`，即可跑完 554 项回归测试。

---

## 四种常用用法

在对话中直接交代目标即可，Agent 会按需加载对应手册，不会把无关规则塞进上下文：

| 使用目标 | 直接这样对 AI 说 | 后台执行机制 |
| :--- | :--- | :--- |
| **单篇诊断打分** | “用 `wordtax` 面向跨团队同事给这篇方案打分，出 HTML 报告。” | 静态几何与算术预扫 → 探针原文取证 → Python 算分与提分排序 |
| **手术刀改稿** | “按 `wordtax` 处方改一版，禁编造数据，出前后对比 HTML。” | 篇幅限制 `≤ 1.05×`，拦截虚抬内容分与表格样式丢失 |
| **低税从零起草** | “按 `wordtax` 标准把实验记录写成决策复盘，写完自测。” | 加载 [写前高分规范](references/authoring-checklist.md) 起草，静态自检过线后交付 |
| **物理抽删盲测** | “对这篇长文跑 `wordtax` 抽删盲测，看删掉背景段有无损失。” | 挖掉疑似注水段交给隔离子 Agent 盲答，实测锁死干货上限 |

---

## 三明治算分闭环

**核心机制**：大模型直接打总分极易受“排版光环、跨维双扣、加权漂移”干扰；WordTax 强制**大模型只做取证记账，Python 独占全部算分公式**。

```mermaid
flowchart LR
    A["1. Python lite-scan<br/>测字墙/算术/长句卡点<br/>下发单场景契约"] --> B["2. AI Agent 精读取证<br/>贴原文逐字引句<br/>填四维客观计数账本"]
    B --> C["3. Python lite-score<br/>核验引文真伪与防双扣<br/>公式算分 + 提分模拟"]
    C --> D["4. 离线 HTML 报告<br/>总分瀑布图 + 三轨处方"]
```

- **上下文按需隔离**：运行入口 [SKILL.md](SKILL.md) 仅 7.5 KB（81 行），`README`、示例与实证附录均不进入模型上下文。
- **报错自愈防双扣**：大模型填完 `assessment.json` 后，若同一原句在内容和表达两边重复扣分，Python 当场报错打回修正。
- **逐项反事实排优先级**：`scoring.py` 逐一把每个短板单独拉到健康值重算总分，按真实提分 `ΔV` 排出改稿先后顺序。

---

## 统一三因子内容分

**公式设计**：排除了低分会断崖归零的“加减法混合扣分”，采用严格保正梯度的三因子连乘架构（`< 10` 分自动保留 1 位小数）：

$$C = \operatorname{round}\!\left(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}\right)$$

$$C_{\text{ladder}} = W_1 r_1 + W_2 \tilde{r}_1 r_2 + W_3 \tilde{r}_1 \tilde{r}_2 r_3, \quad G_{\text{purity}} = \frac{C_{\text{ladder}}}{C_{\text{ladder}} + 1.5 P_{\text{bloat}}}, \quad G_{\text{trust}} = e^{-0.19(n_{\text{core}} + 1.8 n_{\text{over}})^{1.5}} \cdot 0.15^m$$

| 内容因子 | 核心参数与触发机制 | 解决的真实评分痛点 | 双盲标定出处 |
| :--- | :--- | :--- | :--- |
| **三阶嵌套底盘** | 门控 $\tilde{r}_1, \tilde{r}_2$，`90%` 饱和 | 基础必答不过关时锁死高阶刷分，达标即满分 | [附录 G](appendix/G-nested-ladder-v3/)（`0/15` 逆序） |
| **信噪比纯度门** | 系数 `λ = 1.5`，`≤ 10%` 免罚 | 容忍自然过渡，超标车轱辘话按信噪比平滑衰减 | [附录 J](appendix/J-unified-3factor-v33/README.md)（`R² = +0.985`） |
| **连续可信度门** | 越权权重 `1.8`，捏造乘 `0.15` | 统一惩罚算术硬伤与无证据强下结论，保正梯度 | [附录 J](appendix/J-unified-3factor-v33/README.md)（`21/21` 一致） |

- **高阶认知强制验真**：申报“归因层”或“决策层”高分时，正文必须精确匹配到机制引句、排除的替代解释与反转条件，否则代码自动降级。

---

## 阅读漏斗与句法解耦

**正交解耦原理**：模拟读者“看首屏 → 扫左缘 → 解码句子”的真实漏斗，并将**宏观整段废话**与**微观单句绕弯**彻底切开：

$$V = C \times E_{\text{eff}}, \qquad E_{\text{eff}} = \left(E_{\text{top}}^{\alpha_s} \cdot \left(P_{\text{skim\_stay}}^{\gamma_{\text{stay}}(s, L)} \cdot P_{\text{decode}}\right)^{1 - \alpha_s}\right)^{\gamma_{\text{cd}}(s)}$$

| 读懂率环节 | 度量对象 | 关键门禁与自适应弹性 | 双盲实证结果 |
| :--- | :--- | :--- | :--- |
| **首屏切题 $E_{\text{top}}$** | 前 3 行主结论与路线 | 首屏塞未定义英文缩写或巨幅画板时，程序自动压顶 | [附录 H](appendix/H-fpattern-causal-readability/)（`0/41` 逆序） |
| **扫读留存 $P_{\text{skim\_stay}}$** | 标题导航、左缘锚词与字墙 | 篇幅 $L$ 越长，留存弹性 $\gamma_{\text{stay}}(s,L)$ 自动收紧 | [附录 D](appendix/D-layout-thresholds-120/README.md)（125 字墙阈值） |
| **句法解码 $P_{\text{decode}}$** | 术语解释、衔接与分句流畅 | `句式流畅度 s_syntax` 以 `+0.25` 刚性封顶解码上限 | [附录 K](appendix/K-orthogonality-syntax-decoupling-v34/README.md)（`r = 0.989`） |
| **场景弹性 $\gamma_{\text{cd}}(s)$** | 矿石与外壳的取舍权重 | 决策分析 `0.85` 保干货，执行 `1.00`，短消息 `1.05` 重扫读 | [附录 I](appendix/I-asymmetric-elasticity/README.md)（`0/15` 逆序） |

- **消除跨模块双扣（`v3.4` 升级）**：整段空话只归内容纯度扣分；`s_syntax` 按呼吸分句只抓超 32 字长分句、多层“的”字链、多重否定与汉字长数字，跨模块相关从 `+0.947` 降至 **`+0.162`**。

---

## 交互原理手册

想深挖完整数学推导、大模型训练局限对比或共线性体检过程，可下载以下三部**零外部依赖的离线 HTML 手册**直接阅读：

| 手册名称 | 核心内容范围 | 适合读者 | 离线文件与下载 |
| :--- | :--- | :--- | :--- |
| **全景架构指南** | 22 子场景路由，CLI 与测试样例 | 使用者与接入者 | [源码](appendix/reports/wordtax_guide.html) · [下载](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_guide.html) |
| **数学原理白皮书** | 训练局限，三因子推导与试算器 | 算法与方法审视者 | [源码](appendix/reports/wordtax_math_principles.html) · [下载](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_math_principles.html) |
| **正交体检教科书** | 协方差，VIF 与互信息实测过程 | 指标设计研究者 | [源码](appendix/reports/wordtax_orthogonality_collinearity_textbook.html) · [下载](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_orthogonality_collinearity_textbook.html) |

---

## 适用边界与局限

为避免误用评分数字，使用前请确认以下 4 条真实能力边界：

- **外部事实需给源材料**：静态 `lite-score` 只核验文内算术闭合与引句匹配，不会联网查证未提供出处之外的商业事实真伪。
- **同域专文需声明专家受众**：内部高门槛技术 RFC 若默认按 `peer` 跨团队受众评测，专业行话会被计入解码阻力；对口评审请指定 `--audience expert`。
- **文学创作切勿套用功能档**：小说、散文与特写请使用 `--profile literary`，自动豁免倒金字塔首屏、125 字段落墙与职场术语限制。
- **盲测标定与真人样本边界**：附录中大样本跨模型双盲用于锁定公式单调性与防串扰斜率；当前独立人工盲排基线为 12 场（见 [附录 C](appendix/C-expression-weights-and-human-ranking/README.md)），更大规模真人分行业基准仍需持续扩充。

---

## 仓库导览与许可

| 目录 / 文件 | 运行时加载 | 职责说明 |
| :--- | :--- | :--- |
| [`SKILL.md`](SKILL.md) / [`config/`](config/) | **是（核心）** | 7.5 KB 渐进披露入口与 `scoring.json`、`lenses.json` 唯一参数真源 |
| [`scripts/`](scripts/) / [`assets/`](assets/) | **是（按需）** | 纯标准库扫描、校验、算分、HTML 渲染引擎与离线字词频表 |
| [`references/`](references/) | **按需单篇** | [评分规范](references/grading.md)、[术语表](references/glossary.md)、[改稿保真](references/rewrite-and-feishu.md)、[抽删盲读](references/ablation-and-spotcheck.md) |
| [`examples/`](examples/) / [`appendix/`](appendix/README.md) | **否（零开销）** | 3 组示例报告，11 组附录与 5 份手册 |
| [`tests/`](tests/) / [`evals/`](evals/README.md) | **否（开发 CI）** | 554 项纯标准库回归测试、DOM 快照测试、[仓库门禁](tools/check_repository.py)与[版本记录](CHANGELOG.md) |

原创代码、计分模型与方法文档采用 [MIT License](LICENSE)；`assets/` 内置公开语言学词表遵循各自目录内的原始开源许可声明。
