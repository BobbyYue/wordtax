# 英文时间关系检查

依据：Purdue时态指南，出处与核对范围见来源目录的`purdue-verb-tense`。以下是接入现有指标的项目操作方法。

1. 结合前后文确定主要叙述时间，登记事件和状态；缺日期不等于缺时间关系。英文检查落到`events`清单和`tense`标注，不凭动词形式命中直接判错。
2. 比较同段事件是否处在同一时间范围，以及已完成、持续、计划等状态是否衔接。有明确时间变化的保留；没有解释的变化，指出具体动词、上下文冲突和读者误解。
3. 用现有`language_basis`保存判断理由与原文跨度；逐项覆盖适用事件。引语、倒叙、历史现在时及文学讨论按各自语境处理，不把全文改成一种时态。中文仍按既有时间、体貌和状态方法检查。
4. 事件发生与否由`event_facts`另查来源，不能用语言通顺证明。发现问题沿用现有finding和错误位置，不新增指标、加分或审稿轮次。

以下为本项目虚构例子，不是原指南例句：
- 应检查：`Yesterday, the service failed and returns an empty result.` 同一历史事件中，`returns`若没有现在状态的语境，应改为`returned`。
- 应保留：`We released the update yesterday; it now supports offline use.` 前句是过去发布，后句是当前能力。
- 分开处理：`We shipped the patch yesterday.` 时间表达可以一致，但发布事实仍须有对应证据。
