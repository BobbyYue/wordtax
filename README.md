# WordTax · 表达税

**简体中文** · [English](README.en.md)

面向 Codex、Claude Code、Cursor、Antigravity 等主流 AI Agent 的**文档价值评分、表达税诊断、手术刀改稿与低税起草工具**（原名：`the-grader`）。

一份方案写得再扎实，只要读者扫读 15 秒找不到结论、被大段文字墙和绕弯长句卡住，真实传递出去的价值就会打折。WordTax 把**内容本身值多少分（`内容分`）**与**目标读者能吸收几成（`有效读懂率`）**拆开度量：

> **`实得总分 = 内容分 × 有效读懂率`**　｜　**`表达税 = 内容分 − 实得总分`**（被糟糕表达白白吞掉的价值）

[效果示例](#效果示例) · [一分钟安装与试用](#一分钟安装与试用) · [四种常用用法](#四种常用用法) · [为什么算得准且防刷分](#为什么算得准且防刷分) · [参考与许可](#维护与许可)

---

## 效果示例

所有诊断书均为**零外部依赖的单文件 HTML**，下载后直接用本地浏览器打开即可查看总分瀑布图、22 项审计徽章与 1 对 1 可直接替换的改稿处方：

| 典型场景 | 发生了什么 | 评分拆解（`实得总分 = 内容分 × 读懂率`） | 原文与离线 HTML 报告 |
| :--- | :--- | :--- | :--- |
| **[高矿差壳 · 手术刀改稿前后对比](examples/zh-warehouse-decision/)** | 财务测算与风控边界极扎实，但被 600 字一逗到底字墙、文末埋结论与双重否定吞掉过半价值；不编造任何新事实，仅做结构重组即夺回 **`+47 分`** | 初稿：`87` × `45%` → **`39 分`**（表达税 `−48`）<br>改后：`89` × `97%` → **`86 分`**（表达税 `−3`） | [初稿](examples/zh-warehouse-decision/draft.md) · [改后稿](examples/zh-warehouse-decision/revised.md)<br>[初稿诊断 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/draft-diagnosis.html) · [复评对比 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/revision-comparison.html) |
| **[低矿好壳 · 漂亮空壳防刷分](examples/zh-pretty-slop-trap/)** | Markdown 标题、加粗与表格极度工整（读懂率 `92%`），但暗藏环比减法算错（`84.0%→78.5%` 写成 `-7.5pp`）、无证据断言“唯一根因”与整段黑话口号 | `1.9` × `92%` → **`1.8 分`**（低分段保留一位小数梯度，触发暂缓发布红线） | [样稿](examples/zh-pretty-slop-trap/document.md)<br>[防刷分诊断 HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-pretty-slop-trap/diagnosis-report.html) |
| **[英文技术复盘（`--lang en`）](examples/en-cache-postmortem/)** | 缓存雪崩因果链与监控反证清晰，精准揪出行动项中的英文双重否定官僚缓冲句（`not unreasonable... to consider`）与缺失排期 | `88` × `94%` → **`82 分`**（表达税 `−6`） | [English Postmortem](examples/en-cache-postmortem/document.md)<br>[English Diagnosis HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/en-cache-postmortem/diagnosis-report.html) |

---

## 一分钟安装与试用

全仓仅使用 **Python 3.9+ 标准库**，**无需 `pip install` 任何第三方包**，开箱支持 Codex、Claude Code、Cursor、Antigravity 等兼容 `SKILL.md` 的 AI 宿主。

**1. 克隆到通用技能目录：**

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

**2. 打开对话直接诊断或改稿：**

```text
用 wordtax 给下面这篇方案打分诊断，生成离线 HTML 报告，并告诉我先改哪两处提分最多：
（粘贴你的文档正文、本地文件路径，或已授权的在线文档链接）
```

<details>
<summary>其他宿主路径（Claude Code / Codex / Cursor）、版本更新与本地自检</summary>

- **其他宿主目录**：若你的宿主从 `~/.claude/skills`、`~/.codex/skills` 或项目内 `.cursor/skills` 读取技能，把克隆目标换为对应目录下的 `wordtax`（或建立软链接 `ln -s ~/.agents/skills/wordtax ~/.claude/skills/wordtax`）即可。
- **如何更新**：在安装目录运行 `git pull --ff-only`。
- **命令行自检**：无需调用大模型，可在仓库目录运行 `python3 -B -m unittest discover -s tests -p 'test_*.py'` 跑完全套回归测试。

</details>

---

## 四种常用用法

在对话中直接用自然语言交代目标即可，Agent 会按需加载对应模块，不会一次性把无关规范塞进上下文：

| 你想做的事 | 直接这样对 AI 说 | 对应工作方式 |
| :--- | :--- | :--- |
| **给现成文章算分、查表达税** | “用 `wordtax` 给这篇技术方案面向跨团队同事打分，出 HTML 诊断书。” | **单轮快评轨**：本地程序先查排版几何与数字加总，大模型取证记账，Python 确定性算分并按提分幅度排优先级 |
| **按处方做手术刀改稿并复评** | “按刚才 `wordtax` 的处方帮我改一版，不准编造新数据，改完出前后对比 HTML。” | **Judge → Fix 改稿轨**：篇幅受控在原文 `1.05×` 以内，自动拦截“未补新证据却虚抬内容分”及表格/样式丢失 |
| **从零起草低表达税文档** | “参考 `wordtax` 标准，把这份实验记录写成给业务负责人看的决策复盘，写完自测。” | **写前导航 + 写后自检**：按 [写前高分规范](references/authoring-checklist.md) 起草，跑分过线后再交付 |
| **抽水检验或隔离读者盲测** | “帮我对这篇长文跑 `wordtax` 物理抽删盲测（或三阶盲读抽查），看删掉背景段影不影响读懂。” | **反事实隔离盲测轨**：物理挖掉疑似注水段交给无记忆隔离子 Agent 盲答，用真实阅读损失锁死干货上限 |

---

## 为什么算得准且防刷分

大模型直接当裁判给文章打分，极易出现**“看排版漂亮就给高分、一处语病连带扣光内容分、每次算术加权随心情漂移”**三大通病。WordTax 从工程与计分机制两层做了硬约束：

- **大模型只取证记账，Python 独占全部算分公式**：入口 [SKILL.md](SKILL.md) 仅 7.5 KB；本地程序先完成段落字墙、表格算术闭合与长句卡点预扫，再向大模型下发当前单场景专属的填表契约。大模型只填“第几段见结论、有几处绕弯句、贴哪句原文当证据”，所有加权、封顶与每条改稿动作的提分测算 **100% 由本地 Python 代码确定性完成**。
- **内容分过三道关，漂亮排版刷不出干货分**：内容分由**任务阶梯底盘 × 信噪比干货纯度 × 事实可信度**连乘得出。基础必答项没答全时自动锁死高阶洞察刷分通道；存在算术硬伤或无证据强下“唯一根因”会触发指数衰减与暂缓发布红线，同时在 10 分以下保留小数梯度，烂稿之间也能分出高下。
- **宏观废话与单句绕弯分家，拒绝一处毛病扣两遍分**：整段车轱辘话唯一归入**内容干货纯度**扣减；表达维度的**句式流畅度**只管单句层面的多层长定语、双重否定和核心数字汉字长串，并直接限制读者的逐句解码上限。同一原文片段跨模块重复记账会被程序当场拦截打回。
- **高阶得分必须贴出原文真引句**：申报“归因层”或“决策层”高分时，必须附带能在原文精确匹配到的机制解释、已排除的替代原因及改主意边界条件；贴不出真引句由代码自动降级封顶。

---

## 维护与许可

[技能执行总纲](SKILL.md) · [评分公式与参数规范](references/grading.md) · [中英术语表](references/glossary.md) · [写前高分规范](references/authoring-checklist.md) · [改稿与保真规范](references/rewrite-and-feishu.md) · [抽删与盲读规范](references/ablation-and-spotcheck.md) · [评价基准](evals/README.md) · [数学推导与双盲标定归档](appendix/README.md) · [版本记录](CHANGELOG.md)

原创代码、计分模型与文档采用 [MIT License](LICENSE)；`assets/` 内置的公开语言学词表遵循各自目录内的原始开源/公开许可声明。
