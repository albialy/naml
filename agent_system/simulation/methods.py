"""Calculations for measured arrivals, costed staff assignments and closed cohorts."""
from collections import deque
from decimal import Decimal
from heapq import heappop, heappush

from .models import Cohort, QueueStudy, Roster


def metric(key, label, value, unit=""):
    return {"key": key, "label": label, "value": value, "unit": unit}


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": rows}


def report(kind, metrics, tables, limitations):
    return {"kind": kind, "engine_version": kind + "/1", "metrics": metrics, "tables": tables,
            "limitations": limitations}


def queue_report(spec: QueueStudy, check):
    # Completions at a boundary release capacity in the new period. Jobs in service
    # finish even if the next shift has fewer staff. No event at the horizon counts.
    visits = sorted(spec.visits, key=lambda v: v.arrival)
    waiting, departures = deque(), []
    index = completed = started = 0
    total_wait = 0.0
    rows = []
    for p in spec.periods:
        at = p.start
        arrivals = starts = finishes = 0
        wait = 0.0
        while at < p.end:
            check()
            while departures and departures[0] <= at:
                heappop(departures)
                finishes += 1
            while index < len(visits) and visits[index].arrival <= at:
                waiting.append(visits[index])
                index += 1
                arrivals += 1
            while waiting and len(departures) < p.capacity:
                v = waiting.popleft()
                wait += at - v.arrival
                heappush(departures, at + v.service)
                starts += 1
            at = min(departures[0] if departures else p.end,
                     visits[index].arrival if index < len(visits) else p.end, p.end)
        completed += finishes
        started += starts
        total_wait += wait
        rows.append([p.name, p.capacity, arrivals, finishes, wait / starts if starts else None, len(waiting)])
    return report("queue", [metric("completed", "الزيارات المكتملة", completed, "زيارة"),
                            metric("remaining", "العمل المتبقي", index - completed, "زيارة"),
                            metric("wait", "متوسط انتظار من بدأت خدمتهم", total_wait / started if started else None, "دقيقة")],
                  [table("الانتظار حسب الفترة", ["الفترة", "الموارد", "الوافدون", "المكتمل", "متوسط الانتظار (دقيقة)", "الطابور عند النهاية"], rows)],
                  ["الأسبق وصولًا يبدأ أولًا. يستمر من بدأت خدمته عند تغير الوردية.",
                   "الأزمنة بالدقائق من بداية اليوم أو الفترة. الأحداث عند آخر حد زمني مستبعدة."])


def schedule_report(spec: Roster, check):
    import networkx as nx

    # With zero demand or no availability the terminals still exist. Employee and
    # shift nodes use indices so that user-supplied labels can never collide.
    graph = nx.DiGraph()
    src, dst = "source", "sink"
    graph.add_nodes_from([src, dst])
    positions = {s.name: ("shift", j) for j, s in enumerate(spec.shifts)}
    for shift in spec.shifts:
        graph.add_edge(positions[shift.name], dst, capacity=shift.required, weight=0)
    for i, person in enumerate(spec.staff):
        node = ("person", i)
        graph.add_edge(src, node, capacity=person.max_shifts, weight=0)
        cents = int(Decimal(str(person.cost)) * 100)
        for name in person.available:
            graph.add_edge(node, positions[name], capacity=1, weight=cents)
    check()
    flow = nx.max_flow_min_cost(graph, src, dst)
    check()
    rows, coverage = [], []
    needed = sum(s.required for s in spec.shifts)
    matched = 0
    for s in spec.shifts:
        names = [p.name for i, p in enumerate(spec.staff) if flow[("person", i)].get(positions[s.name], 0)]
        assigned = len(names)
        coverage.append({"name": s.name, "start": s.start, "end": s.end, "capacity": assigned})
        rows.append([s.name, s.required, assigned, s.required - assigned, "، ".join(names) or "—"])
        matched += assigned
    result = report("schedule", [metric("cost", "تكلفة التوزيع", nx.cost_of_flow(graph, flow) / 100, spec.currency),
                                 metric("covered", "تكليفات مغطاة", matched, "تكليف"),
                                 metric("shortfall", "عجز التغطية", needed - matched, "تكليف")],
                    [table("جدول الورديات", ["الوردية", "المطلوب", "المتاح الموزع", "العجز", "المكلفون"], rows)],
                    ["يعظّم التغطية أولًا، ثم يقلل التكلفة بين الحلول ذات التغطية نفسها.",
                     "التكلفة للوردية الكاملة. يُراعى توافر كل موظف وحدّ وردياته، وقد تتساوى عدة توزيعات في التكلفة."])
    result["coverage"] = coverage
    return result


def cohort_report(spec: Cohort, check):
    counts = list(spec.initial)
    rows = [[0, *counts]]
    for step in range(1, spec.steps + 1):
        check()
        counts = [sum(c * spec.transitions[i][j] for i, c in enumerate(counts)) for j in range(len(counts))]
        rows.append([step, *counts])
    return report("cohort", [metric("final:" + s, s + " عند النهاية", v, "عنصر") for s, v in zip(spec.states, counts)],
                  [table("توزيع المجموعة عبر الزمن", ["الزمن (" + spec.unit + ")", *spec.states], rows)],
                  ["النتائج أعداد متوقعة وقد تكون كسرية. حجم المجموعة ثابت واحتمالات كل خطوة ثابتة عبر الزمن.",
                   "تمثل التجربة مجموعة ضمن فرضياتها. التنبؤ بحالة شخص يتطلب تحققًا مستقلًا."])


METHODS = {"queue": (QueueStudy, queue_report), "schedule": (Roster, schedule_report), "cohort": (Cohort, cohort_report)}
