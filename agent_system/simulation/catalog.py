"""One capability catalog for planning, preflight and execution. No dynamic imports from input."""
from dataclasses import dataclass
from typing import Callable
from .methods import METHODS
from .schema import ProcessSpec, Design, Experiment


@dataclass(frozen=True)
class Capability:
    label: str
    model: type
    metrics: tuple[str, ...]
    calculate: Callable | None = None
    max_repetitions: int = 1


CATALOG = {
    "process": Capability("مراحل متتابعة", ProcessSpec,
                          ("arrived", "completed", "work_in_progress", "throughput_per_hour", "mean_flow_minutes", "trials_with_completions"),
                          max_repetitions=20),
    "queue": Capability("انتظار حسب الفترات", METHODS["queue"][0],
                        ("completed", "remaining", "wait"), METHODS["queue"][1]),
    "schedule": Capability("توزيع الورديات", METHODS["schedule"][0],
                           ("covered", "shortfall", "cost"), METHODS["schedule"][1]),
    "cohort": Capability("تغير مجموعة عبر الزمن", METHODS["cohort"][0],
                         (), METHODS["cohort"][1]),
    "design": Capability("خطة دراسة", Design, (), max_repetitions=0),
}


def describe(spec: Experiment):
    """Normalize a validated study without assuming that its data are calibrated."""
    kind = getattr(spec, "kind", "process")
    cap = CATALOG[kind]
    if not isinstance(spec, cap.model):
        raise ValueError("نوع الدراسة غير متوافق")
    metrics = list(cap.metrics)
    if kind == "process":
        entities = [spec.entity_label]
        resources = [s.name for s in spec.stages]
        clock = (spec.unit, spec.horizon_minutes)
    elif kind == "queue":
        entities, resources = ["زيارة"], [p.name for p in spec.periods]
        clock = ("minute", spec.periods[-1].end)
    elif kind == "schedule":
        entities, resources = ["تكليف"], [s.name for s in spec.shifts]
        clock = ("minute", spec.shifts[-1].end)
    elif kind == "cohort":
        entities, resources = spec.states, []
        metrics = ["final:" + state for state in spec.states]
        clock = (spec.unit, spec.steps)
    else:
        entities, resources, clock = [], [], (None, None)
    return dict(version=1, name=spec.name, kind=kind, method=cap.label,
                objective=getattr(spec, "objective", None), entities=entities,
                resources=resources, time_unit=clock[0], horizon=clock[1],
                metrics=metrics, assumptions=spec.assumptions, source=spec.data_source,
                executable=cap.max_repetitions > 0, max_repetitions=cap.max_repetitions,
                validation=getattr(spec, "validation", None),
                requirements=getattr(spec, "requirements", None),
                measure=getattr(spec, "measure", None))
