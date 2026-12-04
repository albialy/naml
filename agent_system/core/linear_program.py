"""Bounded evaluator for a single numerical Python modelling call; no general Python execution."""
import ast
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from fractions import Fraction

PROMPT = """Formulate the user's continuous linear optimization problem from the supplied data and conversation.
For follow-ups retain all earlier coefficients, constraints and units except requested changes.
Return one Python expression with these four named arguments:
solve_lp(sense="max", variables=[("variable name", 0, None)], objective=[1],
         constraints=[("constraint name and unit", [1], "<=", 5)])
Use one coefficient per variable, in the declared order, including zeros. sense is max or min.
Each variable row gives name, lower and upper bounds (None means no bound).
Constraints allow <=, >= and ==. Coefficients are numbers or exact ratios such as "1/6000".
Write short names in the user's language. Include the unit in each constraint name where useful.
Bounds apply to the time horizon of the question. Never guess missing inputs, drop constraints
or relax a required integer/nonlinear condition. If the request cannot be represented or needs
data, respond with QUESTION: and a concise clarification in the user's language.
Return no computed answer, imports, markdown, comments or extra code."""

FIELDS = {"sense", "variables", "objective", "constraints"}


def number(value):
    if isinstance(value, str) and re.fullmatch(r"-?\d{1,15}/[1-9]\d{0,14}", value):
        value = float(Fraction(value))
    if type(value) not in (float, int) or not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError("invalid coefficient")
    return value


def label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w\u064b-\u065f ()%./³²$€-]{1,80}", value) or not value.strip():
        raise ValueError("invalid label")
    return value.strip()


def rows(data, width, maximum):
    if not isinstance(data, (list, tuple)) or len(data) > maximum:
        raise ValueError("invalid rows")
    if any(not isinstance(row, (tuple, list)) or len(row) != width for row in data):
        raise ValueError("invalid row")
    if len({label(row[0]) for row in data}) != len(data):
        raise ValueError("duplicate label")
    return data


def vector(data, size):
    if not isinstance(data, (tuple, list)) or len(data) != size:
        raise ValueError("coefficient count")
    return [number(v) for v in data]


def model_from_code(code):
    if len(code) > 24000:
        raise ValueError("model too large")
    fenced = re.fullmatch(r"`{3}(?:python)?\s*\n(.*?)\n`{3}", code.strip(), re.S | re.I)
    expr = ast.parse((fenced.group(1) if fenced else code).strip(), mode="eval").body
    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name) or expr.func.id != "solve_lp" or expr.args:
        raise ValueError("unsupported expression")
    if len(expr.keywords) != 4 or {k.arg for k in expr.keywords} != FIELDS:
        raise ValueError("unexpected arguments")
    data = {k.arg: ast.literal_eval(k.value) for k in expr.keywords}
    return validate(**data)


def validate(*, sense, variables, objective, constraints):
    if sense not in ("max", "min") or not variables:
        raise ValueError("invalid objective")
    vs = [(label(k), None if lo is None else number(lo), None if hi is None else number(hi))
          for k, lo, hi in rows(variables, 3, 80)]
    if any(lo is not None and hi is not None and lo > hi for _, lo, hi in vs):
        raise ValueError("inconsistent bounds")
    cs = []
    for name, coeffs, op, rhs in rows(constraints, 4, 160):
        if op not in ("<=", ">=", "=="):
            raise ValueError("invalid relation")
        cs.append((label(name), vector(coeffs, len(vs)), op, number(rhs)))
    return dict(sense=sense, variables=vs, objective=vector(objective, len(vs)), constraints=cs)


def solve_lp(*, sense, variables, objective, constraints):
    from scipy.optimize import linprog
    m = validate(sense=sense, variables=variables, objective=objective, constraints=constraints)
    c = m["objective"]
    ub, rhs, eq, eq_rhs = [], [], [], []
    for _, coeffs, op, limit in m["constraints"]:
        if op == "==":
            eq.append(coeffs)
            eq_rhs.append(limit)
        else:
            sign = -1 if op == ">=" else 1
            ub.append([sign * v for v in coeffs])
            rhs.append(sign * limit)
    result = linprog([-v for v in c] if sense == "max" else c, A_ub=ub or None, b_ub=rhs or None,
                     A_eq=eq or None, b_eq=eq_rhs or None, bounds=[v[1:] for v in m["variables"]],
                     method="highs", options={"time_limit": 4.0})
    status = {0: "optimal", 1: "limit", 2: "infeasible", 3: "unbounded"}.get(result.status, "error")
    if status != "optimal":
        return {"status": status}
    x = result.x.tolist()
    def dot(v):
        return math.fsum(a * b for a, b in zip(v, x))
    def allows(a, b):
        return a <= b or math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-7)
    score = dot(c)
    checks = [dot(row[1]) for row in m["constraints"]]
    valid = all(math.isfinite(v) for v in [*x, score, *checks])
    for val, (_, lo, hi) in zip(x, m["variables"]):
        valid &= (lo is None or allows(lo, val)) and (hi is None or allows(val, hi))
    for lhs, (_, _, op, limit) in zip(checks, m["constraints"]):
        valid &= (op == ">=" or allows(lhs, limit)) and (op == "<=" or allows(limit, lhs))
    if not valid or not math.isclose(score, (-1 if sense == "max" else 1) * result.fun, rel_tol=1e-9, abs_tol=1e-7):
        return {"status": "verification_failed"}
    return {"status": status, "objective": score, "values": x, "lhs": checks}


def execute(code, timeout):
    return execute_model(model_from_code(code), timeout)


def execute_model(m, timeout):
    if timeout <= 0:
        return m, {"status": "limit"}
    try:
        child = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve())],
                               input=json.dumps(m), capture_output=True, text=True,
                               timeout=min(timeout, 15), check=True,
                               env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
                                    "PATH": os.defpath})
        result = json.loads(child.stdout)
    except subprocess.TimeoutExpired:
        result = {"status": "limit"}
    except (OSError, subprocess.CalledProcessError, ValueError):
        result = {"status": "error"}
    return m, result


def report(model, result):
    status = result["status"]
    if status == "optimal":
        fmt = lambda v: format(v, ",.12g")
        lines = ["**حل أمثل للنموذج الخطي المستمر**", "", f"قيمة الهدف: **{fmt(result['objective'])}**", ""]
        for row, val in zip(model["variables"], result["values"]):
            lines.append(f"- {row[0]} = {fmt(val)}")
        lines += ["", "أُعيد حساب الهدف وفُحصت حدود المتغيرات والقيود من قيم الحل."]
        for (name, _, op, rhs), val in zip(model["constraints"], result["lhs"]):
            lines.append(f"- {name}: `{fmt(val)} {op} {fmt(rhs)}`")
    else:
        lines = [{"infeasible": "أثبت المحلّل تعذّر تحقيق جميع القيود معًا.",
                  "unbounded": "الهدف غير محدود ضمن القيود المكتوبة.",
                  "limit": "انتهت مهلة الحل قبل اعتماد نتيجة.",
                  "verification_failed": "تعذّر التحقق العددي من الحل.",
                  "error": "تعذّر تشغيل المحلّل أو الحصول على حل موثوق."}[status]]
        if status == "infeasible":
            for name, coeffs, op, limit in model["constraints"]:
                selected = [var[1 if a > 0 else 2] for a, var in zip(coeffs, model["variables"]) if a]
                if op in ("<=", "==") and None not in selected:
                    minimum = math.fsum(a*b for a,b in zip((a for a in coeffs if a), selected))
                    if minimum > limit + 1e-7:
                        lines.append(f"قيد {name}: أصغر قيمة تسمح بها حدود المتغيرات {minimum:.9g} والمسموح {limit:.9g}.")
    args = ",\n".join(f"    {key}={value!r}" for key, value in model.items())
    lines += ["", "نموذج التشغيل في نمل", "", "```python", "from agent_system.core.linear_program import solve_lp",
              "print(solve_lp(\n" + args + "\n))", "```"]
    return "\n".join(lines)


if __name__ == "__main__":
    print(json.dumps(solve_lp(**json.load(sys.stdin)), allow_nan=False))
