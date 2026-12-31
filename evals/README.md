# WordTax v3.4 评价基准

从仓库根目录运行，仅依赖 Python 3.9+ 标准库。题面、评分假设和历史记录分开保留；下列命令均不调用外部大模型 API。

## 复跑程序对照、正交复现与全量回归测试

```bash
python3 -B evals/benchmark.py controls
python3 -B evals/benchmark.py historical
python3 -B appendix/K-orthogonality-syntax-decoupling-v34/verify_v34_2x2.py
python3 -B -m unittest discover -s tests -p 'test_*.py'
```

- **程序对照（`controls`）**：用 [六组受控文章对](contrast.json) 检查事实硬伤、反常识洞察、必要术语解释、不同受众适配、纪实真实性和关键前置条件。两种受众共用同一对文章，共 7 项判定；脚本调用真实 `scoring.py` 计分引擎校验胜负一致性，平分不算命中。
- **历史回放（`historical`）**：基于 [附录 C](../appendix/C-expression-weights-and-human-ranking/) 盲排投票矩阵检验正反换序一致性、跨模型一致性与人工多数票一致率，并用 [附录 F](../appendix/F-counterfactual-ablation/) 检验批量物理抽删后的题目完成率变化。
- **正交双盲复现（`verify_v34_2x2.py`）**：基于 [附录 K](../appendix/K-orthogonality-syntax-decoupling-v34/) 的 8 篇 2×2 正交封存样稿，复现呼吸分句句法卡点预扫、客观句法账本与双模型盲读总分的拟合精度。

## 组织新的独立盲评

```bash
python3 -B evals/benchmark.py export --dir /tmp/wordtax-round-01 --seed 251214
python3 -B evals/benchmark.py evaluate --dir /tmp/wordtax-round-01 --responses votes.json
```

只将导出的 `packets/` 文件交给独立盲读者；管理员单独保留 `key.json` 以锁定题组与左右展示顺序。让隔离会话或真实目标读者按阅读目的选稿并引用原句说明理由。

`votes.json` 为数组，每题一条，`sha256` 绑定题包原始字节摘要，`kind` 取 `model` 或 `human`，`winner` 取 `left`、`right` 或 `tie`：

```json
[{"id":"P01","sha256":"题包摘要","kind":"model","reviewer":"模型及版本","run":"轮次","winner":"left","reason":"原句和理由"}]
```

## 比较修改前后的读者任务完成度

```bash
python3 -B evals/benchmark.py revision --responses paired.json
```

固定同一受众、材料、问题清单、判定标准和改稿前后版本对；每版使用未见过另一版的独立读者作答。保留全部冻结题，缺测填 `unassessed` 并在 `quote` 记录缺测原因：

```json
[{"kind":"model","pair":"版本对编号","task":"题号","audience":"peer","question":"具体问题","before":{"reader":"初读编号甲","quote":"原答甲","status":"partial"},"after":{"reader":"初读编号乙","quote":"原答乙","status":"met"}}]
```

仅将 `met` 计入完成数；出现缺测时不报告提升，并单列任何从 `met` 退化为 `partial/failed` 的题号。
