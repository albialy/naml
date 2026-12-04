"""Revalue two fixed allocations on the same objective and feasible region."""
import ast
import math
import re

from agent_system.core.linear_program import model_from_code, number, validate


RATE_PROMPT = """
For a follow-up changing just one objective coefficient of the saved plan, return
change_rate(variable="exact saved variable name", rate=3), using the requested numeric rate.
The runtime retains all constraints, solves again, compares the two fixed plans at the
new rate and calculates their break-even rate. The numeric example is only syntax.
For a new problem or changes to constraints, return the full solve_lp expression.
"""


def saved_plan(session):
    execution = session.get("execution", {})
    if session.get("status") != "complete" or execution.get("solver", {}).get("status") != "optimal":
        return None
    if execution.get("lp_plan"):
        return execution["lp_plan"]
    # Pre-update completed solver reports contain the printed model and its actual
    # allocation. Retain that allocation, including the solver's choice among ties.
    report = session.get("final_synthesis", "")
    marker = "\nprint(solve_lp("
    if marker not in report or not report.endswith("))\n```"):
        return None
    try:
        model = model_from_code("solve_lp(" + report.rsplit(marker, 1)[1][:-5])
        values = []
        for name, _, _ in model["variables"]:
            line = re.search(r"^- " + re.escape(name) + r" = ([0-9eE.,+\-]+)$", report, re.M)
            if line is None:
                return None
            value = float(line[1].replace(",", ""))
            if not math.isfinite(value):
                return None
            values.append(value)
        return {"model": model, "values": values}
    except (ValueError, SyntaxError, TypeError):
        return None


def rate_model(plan, variable, rate):
    model = validate(**plan["model"])
    names = [row[0] for row in model["variables"]]
    if variable not in names:
        raise ValueError("unknown variable")
    model["objective"][names.index(variable)] = number(rate)
    return model


def parse_rate_change(code, plan):
    if len(code) > 24000:
        raise ValueError("rate change too large")
    expr = ast.parse(code.strip(), mode="eval").body
    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name) or expr.func.id != "change_rate":
        raise ValueError("expected change_rate")
    if expr.args or len(expr.keywords) != 2 or {kw.arg for kw in expr.keywords} != {"variable", "rate"}:
        raise ValueError("expected variable and rate")
    args = {kw.arg: ast.literal_eval(kw.value) for kw in expr.keywords}
    return rate_model(plan, **args), args["variable"]


def compare(previous, model, values, variable=None):
    old = validate(**previous["model"])
    current = validate(**model)
    if any(old[key] != current[key] for key in ("variables", "sense", "constraints")):
        return None
    names = [row[0] for row in current["variables"]]
    changes = [n for n, a, b in zip(names, old["objective"], current["objective"]) if a != b]
    if variable is None and len(changes) == 1:
        variable = changes[0]
    if variable not in names or any(n != variable for n in changes):
        return None
    index = names.index(variable)
    rate = current["objective"][index]
    lines = []
    for allocation in (previous["values"], values):
        slope = allocation[index]
        intercept = math.fsum(c * x for i, (c, x) in enumerate(zip(current["objective"], allocation)) if i != index)
        lines.append(dict(slope=slope, intercept=intercept, score=intercept + slope * rate, values=allocation))
    baseline, alternative = lines
    difference = alternative["score"] - baseline["score"]
    slope_difference = alternative["slope"] - baseline["slope"]
    offset = baseline["intercept"] - alternative["intercept"]
    crossing = offset / slope_difference if slope_difference != 0 else None
    return dict(variable=variable, rate=rate, original_rate=old["objective"][index],
                baseline=baseline, alternative=alternative, difference=difference,
                crossing=crossing, identical=slope_difference == 0 and offset == 0)


def comparison_report(data):
    fmt = lambda value: format(value, ",.10g")
    previous = fmt(data["baseline"]["score"])
    current = fmt(data["alternative"]["score"])
    lines = ["**مقارنة الخطتين بالمعدل الجديد**", f"- الخطة السابقة: {previous}",
             f"- الخطة الجديدة: {current}", f"- الفرق (الجديدة ناقص السابقة): {fmt(data['difference'])}"]
    if data["crossing"] is not None:
        lines.append(f"- تتساوى الخطتان عند معدل {data['variable']} = {fmt(data['crossing'])} مع ثبات بقية المعاملات.")
    elif data["identical"]:
        lines.append("- تتساوى هاتان الخطتان عند كل قيمة للمعدل.")
    else:
        lines.append("- لا توجد نقطة تعادل بين هاتين الخطتين عند تغيير هذا المعدل وحده.")
    return "\n".join(lines)
