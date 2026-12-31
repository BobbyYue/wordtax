"""Build 10 controlled F-pattern & skimming test documents (5 pairs), anonymize & shuffle, and scan metrics."""
import json
import pathlib
import random
import re
import sys

EXP_DIR = pathlib.Path("<scratch>/155e5dd4-a1d6-4721-8beb-80eb2193a3a6/scratch/fpattern_readability_exp")
EXP_DIR.mkdir(parents=True, exist_ok=True)
(EXP_DIR / "docs").mkdir(exist_ok=True)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import metrics  # noqa: E402

CFG = json.loads(pathlib.Path("metrics.json").read_text("utf-8"))

DOCS = [
    # PAIR 1: Front-loaded F-pattern (Layer-Cake) vs Tail-buried Anti-F-pattern (SAME bold ratio ~14%!)
    {
        "id": "P1_FrontLoaded",
        "pair": "P1_FPattern",
        "scenario": "decision",
        "role": "跨团队商业化负责人（距下场会只有 3 分钟）",
        "tasks": [
            "Q4 建议立刻停掉哪一类补贴？",
            "哪种补贴的 ROI 最高，且重新启动普惠满减的触发门槛是什么？",
        ],
        "text": """# 双 11 补贴复盘与 Q4 预算调整

**核心结论**：Q4 立刻**停发普惠满减**（ROI 仅 0.62，净亏 180 万），将 600 万预算转投**高潜客户定向阶梯补贴**（ROI 2.45）；仅当行业大盘客单价同比跌超 12% 且普惠测试 ROI ≥ 1.15 时才考虑重启。

## 四类补贴实测表现（11/01–11/11）

| 补贴类型 | 消耗预算 | 增量 ROI | 30 日留存变化 | Q4 动作 |
|---|---:|---:|---:|---|
| **普惠满减** | 420 万 | 0.62 | −1.2pp | 立刻关停 |
| **定向阶梯** | 280 万 | 2.45 | +6.4pp | 预算扩至 600 万 |
| **老客召回** | 150 万 | 1.38 | +2.1pp | 维持观察 |
| **新客首单** | 110 万 | 1.05 | +0.4pp | 收紧门槛 |

## 核心归因（按影响排序）

- **普惠补贴被羊毛党吃干**：71% 核销集中在近 90 天零复购账号，未拉动自然复购，反而拉低客单价 8.4%。
- **定向阶梯精准撬动中腰部**：面向近 30 天有浏览无下单的高潜客户，转化率从 4.1% 抬升至 11.8%，且无明显退单反弹。
- **老客召回出现边际递减**：单客户领券超过 2 次后增量 ROI 从 1.80 掉至 0.91，需限制频次。

## Q4 执行动作与改判边界

- **11/18 关停普惠入口**（策略运营负责）：释放 420 万剩余额度，同步切流至定向阶梯池。
- **11/20 上线频次封顶**（产品研发负责）：老客召回单季限领 2 次，验收标准为重复领券占比 < 5%。
- **重启普惠的反转条件**：仅当大盘客单价同比下跌超过 12% 且小流量普惠测试 ROI 回到 1.15 以上时，才允许重新立项。
""",
        # Sub-metrics (grounded, honest)
        "e_inputs": dict(
            lead_hit=1.0, roadmap_preview=0.75, heading_nav=1.0,
            r_uniform=1.0, r_coherence=0.95, r_one_job=1.0,
            s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=1.0,
        ),
    },
    {
        "id": "P1_TailBuried",
        "pair": "P1_FPattern",
        "scenario": "decision",
        "role": "跨团队商业化负责人（距下场会只有 3 分钟）",
        "tasks": [
            "Q4 建议立刻停掉哪一类补贴？",
            "哪种补贴的 ROI 最高，且重新启动普惠满减的触发门槛是什么？",
        ],
        "text": """# 关于双 11 期间补贴投放表现与后续调整方向的综合观察

经过我们过去两周联合商业化数据团队与一线策略同学对多渠道大盘账单的反复核对与交叉验证，综合考量当前的投入产出比与留存趋势之后，团队初步认为在第四季度应当把原本表现欠佳且净亏 180 万、ROI 仅 0.62 的**普惠满减立刻停发**，同时将腾出的 600 万预算转移投入到实测 ROI 达到 2.45 的**高潜客户定向阶梯补贴**；当然，如果后续出现行业大盘客单价同比跌超 12% 且测试 ROI 回到 1.15 以上的情况，也保留重启评估的可能。

## 关于十一月一日至十一日各类型补贴实际数据情况的汇总表格

| 具体投放项目说明与适用场景口径概述 | 消耗预算 | 增量 ROI | 30 日留存变化 | Q4 动作 |
|---|---:|---:|---:|---|
| 面向全量自然流量与活跃用户不设门槛发放的通用型**普惠满减**券 | 420 万 | 0.62 | −1.2pp | 立刻关停 |
| 针对近三十天存在浏览记录但尚未完成下单的腰部用户投放**定向阶梯** | 280 万 | 2.45 | +6.4pp | 预算扩至 600 万 |
| 针对历史付费但近两月活跃度显著回落人群推送的定向**老客召回**券 | 150 万 | 1.38 | +2.1pp | 维持观察 |
| 面向首次注册进入平台且此前无任何消费记录用户的**新客首单**立减 | 110 万 | 1.05 | +0.4pp | 收紧门槛 |

## 对于上述数据变化背后可能存在的原因所做的几点拆解分析

- 通过拉取核销明细并与近 90 天复购日志做逐户比对后可以发现，有高达 71% 的核销集中在零复购账号，不但未能拉动自然复购还拉低客单价 8.4%，说明**普惠补贴被羊毛党吃干**。
- 在观察近 30 天有浏览无下单的中腰部高潜客户群体后我们注意到，其下单转化率从 4.1% 抬升至 11.8% 且无退单反弹，验证了**定向阶梯精准撬动中腰部**。
- 进一步按领券次数拆分层级数据时可以看到，单客户领券超过 2 次后增量 ROI 从 1.80 掉至 0.91，因此判断**老客召回出现边际递减**。

## 关于第四季度后续跟进排期与边界条件的补充说明

- 后续需要由策略运营同学跟进协调，在 11 月 18 日前释放 420 万剩余额度并切流至定向阶梯池，落实**11/18 关停普惠入口**。
- 与此同时产品研发同学需要在 11 月 20 日前将老客召回单季领券限制在 2 次以内且重复领券占比压至 5% 以下，完成**11/20 上线频次封顶**。
- 最后需要补充的是，只有在行业大盘客单价同比下跌超过 12% 并且小流量测试 ROI 回到 1.15 以上时，才满足**重启普惠的反转条件**。
""",
        "e_inputs": dict(
            lead_hit=0.75, roadmap_preview=0.45, heading_nav=0.45,
            r_uniform=0.80, r_coherence=0.90, r_one_job=0.95,
            s_layout=0.55, s_page=1.0,
            r_example_sub=0.90, s_purity=0.65, r_term=1.0,
        ),
    },

    # PAIR 2 (decision): Good Top Bar + Terrible Body vs No Top Bar + Good Body
    {
        "id": "P2_TopGood_BodyBad",
        "pair": "P2_DecAsym",
        "scenario": "decision",
        "role": "技术 VP / 评审负责人（决定是否批准全量切流）",
        "tasks": [
            "本次评审建议是否立刻全量切换新支付网关？",
            "新网关在高并发压测中触发降级的具体 QPS 阈值和回滚条件是什么？",
        ],
        "text": """# 支付路由新网关灰度评审

**核心结论**：**暂缓全量切换**，维持 30% 灰度 7 天；待海外渠道超 18,000 QPS 时的双写漂移问题修复并完成 100ms 熔断压测后再全量。

- **当前收益**：国内主站 P99 耗时从 240ms 降至 115ms（降幅 52%），成功率持平 99.94%。
- **阻断风险**：海外高并发区间存在对账延迟漂移，直接全量可能触发资金对账告警。

## 压测与底层机制记录

关于本次双活切换架构下的 RG-3 路由层在 C-Gate 异步回写模式下产生的状态收敛滞后现象，我们在预发与灰度混合流量池内连续观测了七十二小时并汇总了网关与清算双侧的采样埋点，结果显示当东南亚与欧洲节点叠加瞬时峰值冲破 18,000 QPS 且处于 T-Window 批处理窗口重叠期时，上游幂等键会在 F-Cache 出现约 0.14% 的次级穿透从而引发下游双写漂移窗口扩大至 4.2 秒，虽然国内主站链路因未开启跨区强校验而维持在 115ms 的低延迟水平且未见明显超时，但海外多币种结算集群一旦遇到清分队列积压超过 3,500 笔便会触发 C-Gate 软降级并将部分回调重投至旧通道，若在此状态下未经状态机锁单直接放大至全量流量，账务核对系统将在次日 T+1 凌晨出现不可自动平账的悬空单据，因此目前架构组认为必须先对 RG-3 的幂等租约时长做动态缩容并把回滚触发线钉死在单分钟漂移率超 0.05% 或 P99 连续三分钟超 220ms 才允许放量，否则任何渠道抖动都会被异步重试放大成雪崩式对账异常且现有值班手册并未覆盖双通道同时半开的恢复路径。
""",
        "e_inputs": dict(
            lead_hit=1.0, roadmap_preview=0.40, heading_nav=0.50,
            r_uniform=0.40, r_coherence=0.55, r_one_job=0.60,
            s_layout=0.25, s_page=1.0,
            r_example_sub=0.80, s_purity=0.40, r_term=0.35,
        ),
    },
    {
        "id": "P2_NoTop_BodyGood",
        "pair": "P2_DecAsym",
        "scenario": "decision",
        "role": "技术 VP / 评审负责人（决定是否批准全量切流）",
        "tasks": [
            "本次评审建议是否立刻全量切换新支付网关？",
            "新网关在高并发压测中触发降级的具体 QPS 阈值和回滚条件是什么？",
        ],
        "text": """# 支付路由新网关灰度评审

## 1. 背景与灰度范围

过去 72 小时，我们在支付路由层开启了 30% 流量灰度，对比旧网关与新网关在国内主站和海外多币种通道的表现。

## 2. 性能与对账实测结果

| 观测区域 | 旧网关 P99 | 新网关 P99 | 支付成功率 | 暴露风险 |
|---|---:|---:|---:|---|
| **国内主站** | 240ms | 115ms（−52%） | 99.94% | 无异常 |
| **海外多币种** | 290ms | 185ms（−36%） | 99.91% | 高峰期出现对账延迟 |

## 3. 海外高并发延迟根因（白话拆解）

- **触发阈值（18,000 QPS）**：当东南亚与欧洲高峰叠加超过 18,000 QPS 时，缓存层的防重复扣款锁出现 0.14% 穿透。
- **连锁影响（4.2 秒对账漂移）**：穿透请求被重投至旧通道，导致新旧通道同时写入同一笔订单，对账延迟拉长到 4.2 秒；若清分队列积压超 3,500 笔，网关自动降级回旧通道。
- **直接后果**：若此时强行全量切换，次日凌晨对账系统会产生无法自动平账的悬空单。

## 4. 评审建议与自动回滚条件

- **放量结论**：**暂缓全量切换**，维持 30% 灰度 7 天，等海外高并发重复写入问题修复后再评审。
- **自动回滚红线**：单分钟对账漂移率超过 **0.05%**，或核心接口 P99 连续 3 分钟超过 **220ms**，立即切回旧网关。
- **下一步验收**：研发团队 11/25 前完成防重锁优化，并在 25,000 QPS 压测下实现 100ms 熔断零悬空单。
""",
        "e_inputs": dict(
            lead_hit=0.10, roadmap_preview=0.20, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=1.0,
            s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=0.95,
        ),
    },

    # PAIR 3 (comprehension): Deep-dive explainer without TLDR vs with TLDR
    {
        "id": "P3_Comp_NoTop",
        "pair": "P3_CompTop",
        "scenario": "comprehension",
        "role": "对大模型机制感兴趣的跨团队工程师（想搞懂原理）",
        "tasks": [
            "长上下文“中间迷失”曲线长什么样（开头/中间/结尾准确率趋势）？",
            "造成该现象的两个底层机制是什么，工程上怎么缓解？",
        ],
        "text": """# 大模型长上下文的「中间迷失」现象拆解

## 1. 经典实验观察：U 型准确率曲线

斯坦福团队在 20 篇文档的多文档问答测试中发现，把唯一正确答案分别放在上下文的开头、中间和结尾，模型准确率呈现明显的 **U 型分布**：

| 答案所在位置 | 典型模型准确率 | 读者直觉偏差 |
|---|---:|---|
| **最开头（第 1 篇）** | ~75% | 符合预期 |
| **正中间（第 10 篇）** | ~52%（暴跌 20+ pp） | 常被误以为“能塞进窗口就一样稳” |
| **最末尾（第 20 篇）** | ~72% | 符合预期 |

## 2. 为什么会丢掉中间信息？（两大底层机制）

- **位置编码远距衰减（RoPE 衰减）**：主流模型通过旋转位置编码衡量词元距离，距离越远注意力点积越容易被压低，导致远离末尾的问题很难拉回中段信息。
- **注意力汇聚效应（Attention Sink）**：自回归模型为了保证每一层归一化概率和为 1，会把大量“无处安放”的注意力倾倒在最开头的几个词元上，无意中保护了开头信息，却挤占了中段权重。

## 3. 三种低成本工程缓解方案

- **关键信息放两头**：把系统硬约束放最开头，把当前轮次最重要的检索证据与指令放最末尾，避开中段盲区。
- **重排压缩而非硬塞**：先用 Reranker 筛掉低相关段落，把输入从 32K 压到 6K，准确率往往反升 10–15 个百分点。
- **结构化锚点分段**：为每段资料加显式编号与短标签（如 `[证据3 · 费用边界]`），减少跨段指代混淆。
""",
        "e_inputs": dict(
            lead_hit=0.15, roadmap_preview=0.20, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=1.0,
            s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=0.95,
        ),
    },
    {
        "id": "P3_Comp_Full",
        "pair": "P3_CompTop",
        "scenario": "comprehension",
        "role": "对大模型机制感兴趣的跨团队工程师（想搞懂原理）",
        "tasks": [
            "长上下文“中间迷失”曲线长什么样（开头/中间/结尾准确率趋势）？",
            "造成该现象的两个底层机制是什么，工程上怎么缓解？",
        ],
        "text": """# 大模型长上下文的「中间迷失」现象拆解

**一句话原理**：大模型读长文并不是均匀吸收，而是呈现 **“两头高、中间低”的 U 型准确率曲线**——根本原因来自**位置编码衰减**与**首词注意力汇聚**；工程上最有效的解法是“约束放开头、证据放末尾 + 检索重排控长度”。

> **阅读路线**：实验现象（第 1 节）→ 两大底层机制（第 2 节）→ 工程缓解方案（第 3 节）。

## 1. 经典实验观察：U 型准确率曲线

斯坦福团队在 20 篇文档的多文档问答测试中发现，把唯一正确答案分别放在上下文的开头、中间和结尾，模型准确率呈现明显的 **U 型分布**：

| 答案所在位置 | 典型模型准确率 | 读者直觉偏差 |
|---|---:|---|
| **最开头（第 1 篇）** | ~75% | 符合预期 |
| **正中间（第 10 篇）** | ~52%（暴跌 20+ pp） | 常被误以为“能塞进窗口就一样稳” |
| **最末尾（第 20 篇）** | ~72% | 符合预期 |

## 2. 为什么会丢掉中间信息？（两大底层机制）

- **位置编码远距衰减（RoPE 衰减）**：主流模型通过旋转位置编码衡量词元距离，距离越远注意力点积越容易被压低，导致远离末尾的问题很难拉回中段信息。
- **注意力汇聚效应（Attention Sink）**：自回归模型为了保证每一层归一化概率和为 1，会把大量“无处安放”的注意力倾倒在最开头的几个词元上，无意中保护了开头信息，却挤占了中段权重。

## 3. 三种低成本工程缓解方案

- **关键信息放两头**：把系统硬约束放最开头，把当前轮次最重要的检索证据与指令放最末尾，避开中段盲区。
- **重排压缩而非硬塞**：先用 Reranker 筛掉低相关段落，把输入从 32K 压到 6K，准确率往往反升 10–15 个百分点。
- **结构化锚点分段**：为每段资料加显式编号与短标签（如 `[证据3 · 费用边界]`），减少跨段指代混淆。
""",
        "e_inputs": dict(
            lead_hit=1.0, roadmap_preview=1.0, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=1.0,
            s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=0.95,
        ),
    },

    # PAIR 4 (decision, long doc): Layer-Cake Skimmable Skeleton vs Flat No-Skeleton Same Length
    {
        "id": "P4_Long_LayerCake",
        "pair": "P4_LongSkim",
        "scenario": "decision",
        "role": "投放策略负责人（只想快速定位「出价策略」和「归因口径」风险）",
        "tasks": [
            "冷启动出价策略中，首周应采用哪种出价目标，且何时切换？",
            "归因口径中印尼安卓端存在什么数据偏差，占比多大？",
        ],
        "text": """# Q3 东南亚游戏冷启动投放全链路复盘

**核心结论**：Q3 东南亚 12 款新品冷启动整体 D7 ROAS 为 28.4%（达标 30% 线仅 4 款）；拖后腿的主因不是素材点击率，而是**首周过早切付费出价导致起量率腰斩**，叠加**印尼安卓端 14% 的延迟回传缺口**。

> **按角色跳读**：业务负责人看 **第 1、4 节**｜投放策略直达 **第 2 节**｜归因与数据同学直达 **第 3 节**。

## 1. 创意素材表现：CTR 达标但前 3 秒完播分化

- **大盘基线**：12 款游戏平均点击率 2.18%（高于行业均值 1.75%），说明买量入口并未失效。
- **核心分化**：带实机演示的竖版素材前 3 秒留存 41%，纯剧情 CG 仅 19%，导致后端安装成本差出 38%。
- **复用结论**：创意侧只需淘汰纯 CG 开场，不必大规模重拍，下月优先把实机前 3 秒占比提到 70% 以上。

## 2. 出价策略诊断：首周切付费出价过早

| 启动策略 | 测试款数 | 7 日起量成功率 | D7 ROAS | 结论 |
|---|---:|---:|---:|---|
| **前 5 天跑安装 + 第 6 天切付费** | 5 款 | 80%（4/5） | 33.1% | 推荐默认路径 |
| **Day 1 直接跑深度付费出价** | 7 款 | 29%（2/7） | 24.6% | 冷启样本不足易死量 |

- **机制拆解**：东南亚客单价低（均值 $2.3），Day 1 直跑付费时单计划日均转化不足 8 单，模型无法稳定学习。
- **明确切换门槛**：首周前 5 天统一跑「应用安装 + 关键行为优化」，**待单计划累计付费样本满 50 单（通常在第 5–6 天）再切深度付费出价**。

## 3. 归因口径核查：印尼安卓端 14% 延迟回传偏差

- **偏差规模**：核对游戏内账单与三方归因日志发现，**印尼市场安卓端有 14.2% 的 D1 付费事件因弱网延迟超过 24 小时才回传**，未计入次日看板。
- **决策误伤**：团队在 D2 误判 3 个印尼高潜计划“零付费”并提前关停，回溯 D7 实际 ROAS 达 36%。
- **口径修正**：印尼安卓计划的关停评估窗口由 **D2 放宽至 D3 午后**，并增加游戏内实时付费兜底看板。

## 4. Q4 落地排期与验收标准

- **策略模板固化（策略团队 · 10/12 前）**：新品默认采用“前 5 天安装+行为、满 50 单切付费”，目标 7 日起量率 ≥ 75%。
- **印尼关停保护（投放运营 · 10/15 前）**：D2 禁止仅凭三方归因零付费关停印尼安卓计划，须核对内购实时表。
- **素材结构调整（创意团队 · 10/20 前）**：实机演示前 3 秒素材占比 ≥ 70%，安装成本压降 15%。
""",
        "e_inputs": dict(
            lead_hit=1.0, roadmap_preview=1.0, heading_nav=1.0,
            r_uniform=1.0, r_coherence=0.95, r_one_job=1.0,
            s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=0.95,
        ),
    },
    {
        "id": "P4_Long_Flat",
        "pair": "P4_LongSkim",
        "scenario": "decision",
        "role": "投放策略负责人（只想快速定位「出价策略」和「归因口径」风险）",
        "tasks": [
            "冷启动出价策略中，首周应采用哪种出价目标，且何时切换？",
            "归因口径中印尼安卓端存在什么数据偏差，占比多大？",
        ],
        "text": """# Q3 东南亚游戏冷启动投放全链路复盘

今年第三季度我们在东南亚市场一共推进了 12 款新品的冷启动买量测试，整体来看 D7 ROAS 为 28.4%，达到 30% 及格线的只有 4 款。很多同学第一反应是素材点击率不够高或者当地买量竞争太激烈，但如果我们把创意素材、出价策略和归因回传三个环节的数据全部拉通核对一遍，就会发现创意侧其实并没有拖后腿。这 12 款游戏的平均点击率达到了 2.18%，明显高于行业 1.75% 的常规均值，不过内部确实存在一定分化，带有实机玩法演示的竖版素材前 3 秒留存能够达到 41%，而纯剧情 CG 开场的素材只有 19%，这使得两类素材的后端安装成本差出了 38%，所以下个月创意团队不需要推倒重拍，只需要淘汰纯 CG 开场并把实机前 3 秒素材占比提升到 70% 以上，预计就能把安装成本压降 15%。

真正把冷启动起量率拖垮的是出价策略的切换节奏。在 12 款测试产品中，有 7 款在上线第一天就直接启用了深度付费出价，结果 7 日起量成功率只有 29%（仅 2 款跑出来），整体 D7 ROAS 也只有 24.6%；而另外 5 款采用了前 5 天先跑应用安装加关键行为优化、等到第 6 天再切深度付费出价的渐进策略，7 日起量成功率高达 80%（4 款成功），D7 ROAS 也做到了 33.1%。之所以差异这么悬殊，是因为东南亚市场平均付费客单价只有 2.3 美元，第一天直接跑付费出价时单个计划每天转化往往不到 8 单，模型根本无法稳定学习人群特征。因此策略团队应该在 10 月 12 日前把默认冷启模板固化为前 5 天跑安装加关键行为优化，必须等单计划累计付费样本满 50 单（通常在第 5 到第 6 天）之后再切换深度付费出价，目标是把整体 7 日起量率抬到 75% 以上。

除了出价过早之外，归因数据回传环节也藏着一个容易引发误判的隐蔽问题。在逐条核对游戏内购账单和第三方归因日志时我们发现，印尼市场安卓端有 14.2% 的首日付费事件因为弱网环境延迟超过 24 小时才回传，没有被计入次日早上的投放看板。结果投放同学在第二天看到 3 个印尼计划显示零付费就直接把它们关停了，但后来回溯这 3 个计划的 7 日实际 ROAS 其实高达 36%。针对这个问题，投放运营团队需要在 10 月 15 日前调整关停规则，将印尼安卓计划的关停评估窗口从第二天放宽到第三天午后，并且第二天禁止仅凭第三方归因显示零付费就关停计划，必须先核对游戏内购实时数据表再做决定，创意团队则按节奏在 10 月 20 日前完成实机素材结构调整。
""",
        "e_inputs": dict(
            lead_hit=0.35, roadmap_preview=0.0, heading_nav=0.10,
            r_uniform=0.40, r_coherence=0.85, r_one_job=0.60,
            s_layout=0.20, s_page=1.0,
            r_example_sub=0.95, s_purity=0.90, r_term=0.95,
        ),
    },

    # PAIR 5 (decision): Pretty Layout + Unreadable Jargon/Logic Breaks vs Ugly Text Wall + Crystal Clear Prose
    {
        "id": "P5_Pretty_Jargon",
        "pair": "P5_LayoutVsDecode",
        "scenario": "decision",
        "role": "跨团队产品经理（判断召回模型 v4.2 能否全量上线）",
        "tasks": [
            "召回模型 v4.2 上线后核心指标有什么收益，存在什么异常风险？",
            "为什么出现该异常，上线前要满足什么条件？",
        ],
        "text": """# 广告召回模型 v4.2 上线评审

**核心结论**：v4.2 在 **S2-CTR** 与 **eCPM-Lift** 上均达标，建议仅在非 **F-Pool** 流量先推 50%，同步处理 **M-Bias** 引发的 **L-Drift**。

## 1. 线上实验表现

- **S2-CTR 提升 +3.8%**：B-Tier 桶内 pCTR 偏差收窄，O-Calib 残差收敛至 0.012。
- **F-Pool 出现负向 L-Drift**：长尾队列消耗降 9.4%，但上节未提及的大盘消耗保持持平。

## 2. 异常原因与处置

- **M-Bias 耦合放大**：由于上游 U-Emb 切换了双塔归一化口径，导致冷启向量落入 T-Zone 边缘，引发 K-Gate 误拦截。
- **上线前置门禁**：将 R-Alpha 回调至 0.35 并关闭 S-Norm，待 F-Pool 的 L-Drift 回到 ±1.5% 内再全量（具体由谁做、何时验收见原实验群记录）。
""",
        "e_inputs": dict(
            lead_hit=0.50, roadmap_preview=0.60, heading_nav=0.90,
            r_uniform=0.95, r_coherence=0.40, r_one_job=0.85,
            s_layout=0.95, s_page=1.0,
            r_example_sub=0.95, s_purity=0.85, r_term=0.15,
        ),
    },
    {
        "id": "P5_Wall_ClearProse",
        "pair": "P5_LayoutVsDecode",
        "scenario": "decision",
        "role": "跨团队产品经理（判断召回模型 v4.2 能否全量上线）",
        "tasks": [
            "召回模型 v4.2 上线后核心指标有什么收益，存在什么异常风险？",
            "为什么出现该异常，上线前要满足什么条件？",
        ],
        "text": """# 广告召回模型 v4.2 上线评审

新版广告召回模型 v4.2 在小流量实验里整体收益是正向的，二阶段点击率提升了 3.8%，千次展示收入同步上涨，点击率预估误差也收窄到了 1.2%，所以核心排序能力已经达标。不过在分群核查时我们发现一个明显的局部异常：刚上架不到 7 天的新广告（冷启动广告池）消耗下降了 9.4%，只是因为老广告消耗同步补涨，大盘总消耗看起来才没有跌。之所以新广告消耗会掉，根因非常清楚：这一版模型升级时顺手把用户兴趣向量的归一化方式改了，导致缺乏历史点击数据的新广告在打分时被系统误判为低相关性，在初筛门槛这一步被提前过滤掉了。

基于上述收益和风险的因果关系，本次评审的明确建议是先只对已经度过冷启动的老广告流量放量 50%，暂时不要把新广告池切入新版模型。在全量上线之前，算法团队需要先把冷启动保护系数从默认值调回 0.35 并关闭新版特征归一化开关，然后重新跑 48 小时对照实验；只有当新广告池的消耗波动收敛回正负 1.5% 以内且大盘点击率正向收益不回吐时，才允许向全量流量推送，整体修复与复测由召回算法负责人在本周五前验收交付。
""",
        "e_inputs": dict(
            lead_hit=0.35, roadmap_preview=0.0, heading_nav=0.10,
            r_uniform=0.35, r_coherence=0.98, r_one_job=0.85,
            s_layout=0.20, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=1.0,
        ),
    },
]

# Deterministic F-pattern / Front-Loading scanner!
WEAK_HEADING_RE = re.compile(r"^(?:关于|对于|有关|浅谈|简析|探讨|一些|几点|如何看待|针对)")

def scan_fpattern(text: str):
    """Objective, deterministic F-pattern / Left-Edge Front-Loading metrics."""
    lines = text.splitlines()
    # 1. Bullet & bolded-paragraph front-loading ratio (does bold/colon anchor start within first 12 visible chars?)
    anchor_total = 0
    anchor_front = 0
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("|") or s.startswith(">"):
            continue
        is_bullet = bool(re.match(r"^(?:[-*+]|\d+\.)\s+", s))
        body = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", s)
        m_bold = re.search(r"\*\*([^*]+)\*\*", body)
        if m_bold:
            anchor_total += 1
            prefix = re.sub(r"[`*_~（）()【】\[\]\s]", "", body[:m_bold.start()])
            if len(prefix) <= 8:  # bold anchor appears right at the left edge!
                anchor_front += 1
        elif is_bullet:
            anchor_total += 1
            # No bold, check if short colon lead-in within first 12 chars
            m_col = re.search(r"[：:]", body)
            if m_col and len(body[:m_col.start()].strip()) <= 12:
                anchor_front += 1
    front_load_ratio = (anchor_front / anchor_total) if anchor_total > 0 else 0.0

    # 2. Heading front-loading & conciseness (non-H1 headings: <=18 chars and no weak prefix like "关于...")
    h_total = 0
    h_strong = 0
    for ln in lines:
        m = re.match(r"^#{2,4}\s+(.+)$", ln.strip())
        if m:
            h_total += 1
            htxt = re.sub(r"^\d+(?:\.\d+)*[.、\s]+", "", m.group(1).strip())
            if len(htxt) <= 20 and not WEAK_HEADING_RE.match(htxt):
                h_strong += 1
    heading_front_ratio = (h_strong / h_total) if h_total > 0 else 0.0

    # 3. Table left-column scannability (col 1 avg visible length <= 14 chars -> 1.0, linearly decays to 0 at 34 chars)
    col1_lens = []
    in_tbl = False
    for ln in lines:
        s = ln.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                in_tbl = True
                continue
            if in_tbl and cells:
                c0 = re.sub(r"[*`]", "", cells[0]).strip()
                if c0:
                    col1_lens.append(len(c0))
        else:
            in_tbl = False
    if col1_lens:
        avg_c1 = sum(col1_lens) / len(col1_lens)
        col1_scan = max(0.0, min(1.0, (34.0 - avg_c1) / 20.0))
    else:
        avg_c1 = 0.0
        col1_scan = None

    # Composite F-pattern left-edge score
    parts = [0.55 * front_load_ratio + 0.45 * heading_front_ratio]
    if col1_scan is not None:
        f_score = 0.45 * front_load_ratio + 0.35 * heading_front_ratio + 0.20 * col1_scan
    else:
        f_score = 0.55 * front_load_ratio + 0.45 * heading_front_ratio

    return {
        "anchor_total": anchor_total,
        "anchor_front": anchor_front,
        "front_load_ratio": round(front_load_ratio, 3),
        "h_total": h_total,
        "heading_front_ratio": round(heading_front_ratio, 3),
        "col1_avg_chars": round(avg_c1, 1),
        "col1_scan": round(col1_scan, 3) if col1_scan is not None else None,
        "f_left_edge_score": round(f_score, 3),
    }

# Shuffle deterministically for blind pack
rng = random.Random(20261215)
order = list(range(len(DOCS)))
rng.shuffle(order)

manifest = []
pack_lines = [
    "# 匿名文档真实阅读体验盲测包（共 10 篇：Doc_01 至 Doc_10）",
    "",
    "说明：以下 10 篇为独立匿名文档，每篇附有「你的模拟读者角色」和「2 个真实工作限时寻路问题」。请逐篇按真实工作场景下的阅读体验完成任务并独立打分。",
    "",
]

print(f"{'Code':6s} | {'ID':20s} | {'r_wall':6s} | {'rho_b':5s} | {'s_anc':5s} | {'f_left':6s} | {'front':5s} | {'h_fr':4s} | {'c1':4s}")
for idx, orig_i in enumerate(order, 1):
    d = DOCS[orig_i]
    code = f"Doc_{idx:02d}"
    sc = metrics.markdown_scannability(d["text"], CFG)
    fp = scan_fpattern(d["text"])
    (EXP_DIR / "docs" / f"{code}.md").write_text(d["text"], encoding="utf-8")
    rec = {
        "code": code,
        "id": d["id"],
        "pair": d["pair"],
        "scenario": d["scenario"],
        "role": d["role"],
        "tasks": d["tasks"],
        "e_inputs": d["e_inputs"],
        "scan": {
            "total_chars": sc["total_chars"],
            "r_wall": sc["r_wall"],
            "rho_bold": sc["rho_bold"],
            "s_anchor": sc["s_anchor"],
        },
        "fpattern": fp,
    }
    manifest.append(rec)
    print(f"{code:6s} | {d['id']:20s} | {sc['r_wall']:6.3f} | {sc['rho_bold']:5.3f} | {sc['s_anchor']:5.2f} | {fp['f_left_edge_score']:6.3f} | {fp['front_load_ratio']:5.2f} | {fp['heading_front_ratio']:4.2f} | {fp['col1_avg_chars']:4.1f}")

    pack_lines.extend([
        "---",
        "",
        f"## {code}",
        f"- **模拟读者角色**：{d['role']}",
        f"- **限时寻路任务 1**：{d['tasks'][0]}",
        f"- **限时寻路任务 2**：{d['tasks'][1]}",
        "",
        "### 文档正文",
        "",
        d["text"].strip(),
        "",
    ])

(EXP_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
(EXP_DIR / "blind_reading_pack.md").write_text("\n".join(pack_lines), encoding="utf-8")
print(f"\nSaved {len(manifest)} anonymized docs to {EXP_DIR / 'blind_reading_pack.md'}")
PY