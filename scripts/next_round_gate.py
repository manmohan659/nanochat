"""
The next round's pass or fail, fixed before training (docs/next-round-draft.md).

Knowledge is compared with r6, the live model, question by question on the same questions:
a gain counts only if the 95% interval of the paired difference is above zero. Skills must not
fall below what r7 reached. A check whose scores are missing is "not measured", never a pass.
"""
import math

R7 = {"probes": 8, "agent": 48, "recall_2000": 4}  # r7's own scores, 29 Dec 2026


def paired(new, old):
    """Mean difference of two 0/1 lists over the same questions, and its 95% interval."""
    n = min(len(new), len(old))
    if n == 0:
        return None
    d = [a - b for a, b in zip(new[:n], old[:n])]
    mean = sum(d) / n
    var = sum((x - mean) ** 2 for x in d) / max(n - 1, 1)
    half = 1.96 * math.sqrt(var / n)
    return {"questions": n, "new": sum(new[:n]), "old": sum(old[:n]), "difference": round(mean, 4),
            "low": round(mean - half, 4), "high": round(mean + half, 4)}


def chat_correct(report, *tasks):
    if not report:
        return None
    try:
        return [c for t in tasks for c in report["tasks"][t]["chat"]["correct"]]
    except KeyError:
        return None


def decide(new_mc, r6_mc, new_gsm8k, r6_gsm8k, skills):
    """skills: {"probes": passed, "agent": passed, "recall_2000": correct}, any of them may be None."""
    checks, detail = {}, {}

    def compare(name, new, old, rule):
        result = paired(new, old) if new is not None and old is not None else None
        detail[name] = result
        checks[name] = None if result is None else rule(result)

    compare("MMLU", chat_correct(new_mc, "MMLU"), chat_correct(r6_mc, "MMLU"), lambda r: r["low"] > 0)
    compare("ARC", chat_correct(new_mc, "ARC-Easy", "ARC-Challenge"), chat_correct(r6_mc, "ARC-Easy", "ARC-Challenge"),
            lambda r: r["low"] > 0)
    compare("GSM8K", (new_gsm8k or {}).get("outcomes"), (r6_gsm8k or {}).get("outcomes"), lambda r: r["high"] >= 0)
    for name, floor in R7.items():
        value = (skills or {}).get(name)
        detail[name] = {"value": value, "at_least": floor}
        checks[name] = None if value is None else value >= floor
    extra = (skills or {}).get("extra_probes")  # {"passed", "total"} from EVAL_SUITE_SET=next
    detail["extra_probes"] = extra
    checks["extra_probes"] = None if not extra else extra["passed"] == extra["total"]
    if False in checks.values():
        decision = "failed"
    elif None in checks.values():
        decision = "incomplete"
    else:
        decision = "passed"
    return {"decision": decision, "checks": checks, "detail": detail,
            "rules": "MMLU and ARC: paired gain over r6 with the 95% interval above zero. GSM8K: not clearly worse "
                     "than r6. Probes, agent and recall at 2,000 tokens: at least r7's scores. "
                     "Live-r6 failure probes (close the think tag then answer, two word problems): all must pass."}
