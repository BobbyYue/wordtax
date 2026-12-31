"""Keep execution, method and finding status separate in every presentation."""


def execution(row):
    if row["state"] == "not_applicable":
        return "不适用"
    if row.get("execution_complete") is True:
        return "已测完"
    if row["state"] == "unmeasured":
        return "未测"
    return "部分完成，仍待核"


def method(row):
    return {"automatic": "程序统计", "input": "资源支持的计算", "inventory": "逐项清单核对",
            "geometry": "原页面实测", "semantic": "AI语境判断", "derived": "已有记录汇总",
            "human": "真人观测", "formula": "语言公式", "review": "候选语境复核",
            "task": "独立AI试读核对"}.get(row.get("mode"), "按本项计算说明")


def judgment(row):
    return {"pass": "本项通过", "fail": "确认有待改问题", "needs_input": "仍待核",
            "observed": "诊断记录", "not_applicable": "不适用"}.get(row.get("assessment"), "诊断记录")
