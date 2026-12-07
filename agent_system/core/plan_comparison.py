"""Revalue two fixed allocations on the same objective and feasible region."""
import ast
import math
import re
from fractions import Fraction

from agent_system.core.linear_program import model_from_code, number, validate


RATE_PROMPT = """
For a follow-up changing just one objective coefficient of the saved plan, return
change_rate(variable="exact saved variable name", rate=3), using the requested numeric rate.
The runtime retains all constraints, solves again, compares the two fixed plans at the
new rate and calculates their break-even rate. To ask when the optimal allocation changes
without supplying a new coefficient, emit change_rate(variable="exact saved variable name")
and omit rate. If the variable is ambiguous, ask which one. The numeric example is only syntax.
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
    keys = {kw.arg for kw in expr.keywords}
    if expr.args or len(keys) != len(expr.keywords) or keys not in ({"variable"}, {"variable", "rate"}):
        raise ValueError("expected variable and optional rate")
    args = {kw.arg: ast.literal_eval(kw.value) for kw in expr.keywords}
    if "rate" not in args:
        names = [row[0] for row in plan["model"]["variables"]]
        args["rate"] = plan["model"]["objective"][names.index(args["variable"])]
    return rate_model(plan, **args), args["variable"]


def resource_region(model):
    """Extract one shared constraint and intersect all single-variable limits."""
    shared = None
    bounds = [[None if v is None else Fraction(str(v)) for v in row[1:]]
              for row in model["variables"]]
    for _, coefficients, relation, rhs in model["constraints"]:
        active = [i for i, coefficient in enumerate(coefficients) if coefficient != 0]
        if len(active) == 1:
            i = active[0]
            coefficient = Fraction(str(coefficients[i]))
            limit = Fraction(str(rhs)) / coefficient
            if coefficient < 0:
                relation = {"<=": ">=", ">=": "<=", "==": "=="}[relation]
            lo, hi = bounds[i]
            if relation in (">=", "=="):
                bounds[i][0] = limit if lo is None else max(lo, limit)
            if relation in ("<=", "=="):
                bounds[i][1] = limit if hi is None else min(hi, limit)
        elif len(active) == 2 and shared is None:
            shared = (coefficients, relation, rhs)
        else:
            return None
    if shared is None or any(lo is not None and hi is not None and lo > hi for lo, hi in bounds):
        return None
    return shared, bounds


def allocation_threshold(model, variable):
    """Two activities sharing one resource. Exchange equal resource amounts at the margin."""
    variables = model["variables"]
    names = [row[0] for row in variables]
    if (model["sense"] != "max" or len(names) != 2 or variable not in names):
        return None
    region = resource_region(model)
    if region is None:
        return None
    (weights, relation, capacity), bounds = region
    i = names.index(variable)
    j = 1 - i
    other_rate = model["objective"][j]
    if (relation not in ("<=", "==") or min(weights) <= 0 or other_rate <= 0
            or model["objective"][i] < 0 or any(lo is None or lo < 0 for lo, _ in bounds)):
        return None

    # Work in resource units. At any positive rate an optimum uses the
    # maximum feasible total. At zero at least one such optimum still exists.
    w = [Fraction(str(value)) for value in weights]
    budget = Fraction(str(capacity))
    lower = [lo * a for (lo, _), a in zip(bounds, w)]
    upper = [budget if hi is None else hi * a for (_, hi), a in zip(bounds, w)]
    total = min(budget, sum(upper))
    if sum(lower) > total or (relation == "==" and total != budget):
        return None
    least = max(lower[i], total - upper[j])
    most = min(upper[i], total - lower[j])
    if least >= most:
        return None  # No exchange is possible on the efficient edge.

    other = Fraction(str(other_rate))
    threshold = other * w[i] / w[j]

    def endpoint(resource):
        values = [0.0, 0.0]
        values[i] = float(resource / w[i])
        values[j] = float((total - resource) / w[j])
        return dict(values=values, slope=values[i], intercept=float(other * (total-resource) / w[j]))

    try:
        result = dict(rate=float(threshold), below=endpoint(least), above=endpoint(most), names=names)
    except OverflowError:
        return None
    return result


def threshold_report(variable, decision):
    fmt = lambda value: format(value, ",.10g")
    def allocation(side):
        return "، ".join(f"{name} = {fmt(v)}" for name, v in zip(decision["names"], decision[side]["values"]))
    tie_value = decision["below"]["slope"] * decision["rate"] + decision["below"]["intercept"]
    return [
        f"**عتبة تغيّر التوزيع الأمثل** عند معدل {variable} = {fmt(decision['rate'])}.",
        f"- تحت العتبة (للمعدلات غير السالبة): {allocation('below')}.",
        f"- فوق العتبة: {allocation('above')}.",
        f"- عند العتبة يعطي التوزيعان وأي مزيج بينهما نفس القيمة المثلى ({fmt(tie_value)}).",
    ]


def compare(previous, model, values, variable=None):
    old = validate(**previous["model"])
    current = validate(**model)
    names = [row[0] for row in current["variables"]]
    if old["sense"] != current["sense"] or names != [row[0] for row in old["variables"]]:
        return None
    if old["variables"] != current["variables"] or old["constraints"] != current["constraints"]:
        region = resource_region(current) if len(names) == 2 else None
        if region is None or region != resource_region(old):
            return None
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
                decision=allocation_threshold(current, variable),
                crossing=crossing, identical=slope_difference == 0 and offset == 0)


def comparison_report(data):
    fmt = lambda value: format(value, ",.10g")
    previous = fmt(data["baseline"]["score"])
    current = fmt(data["alternative"]["score"])
    lines = ["**مقارنة الخطتين بالمعدل الجديد**", f"- الخطة السابقة: {previous}",
             f"- الخطة الجديدة: {current}", f"- الفرق (الجديدة ناقص السابقة): {fmt(data['difference'])}"]
    if data["crossing"] is not None:
        lines.append(f"- تتساوى الخطتان عند معدل {data['variable']} = {fmt(data['crossing'])} مع ثبات بقية المعاملات.")
    elif data["baseline"]["values"] == data["alternative"]["values"]:
        lines.append("- الفرق صفر لأن التوزيع السابق يظل أمثل عند المعدل الحالي.")
    elif data["identical"]:
        lines.append("- تتساوى هاتان الخطتان عند كل قيمة للمعدل.")
    else:
        lines.append("- لا توجد نقطة تعادل بين هاتين الخطتين عند تغيير هذا المعدل وحده.")
    if data.get("decision"):
        lines.extend(["", *threshold_report(data["variable"], data["decision"])])
    else:
        lines.append("لم يُحسب نطاق تغيّر التوزيع الأمثل لهذا النموذج.")
    return "\n".join(lines)
