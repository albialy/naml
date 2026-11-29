"""Typed, data-only experiments. Dates in operational studies are minutes on one timeline."""
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(min_length=1, max_length=100)]
Minute = Annotated[float, Field(ge=0, le=100000)]
PositiveMinute = Annotated[float, Field(gt=0, le=100000)]
Probability = Annotated[float, Field(ge=0, le=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Study(Strict):
    schema_version: Literal[2] = 2
    name: Name
    assumptions: str = Field(min_length=1, max_length=4000)
    data_source: str = Field(min_length=1, max_length=2000)


class Design(Study):
    """A saved question with a validation plan, before an executable method is available."""
    kind: Literal["design"]
    objective: str = Field(min_length=1, max_length=2000)
    measure: str = Field(default="", max_length=1200)
    requirements: str = Field(default="", max_length=2000)
    validation: str = Field(default="", max_length=1500)
    search_terms: str = Field(default="", max_length=240)


class Period(Strict):
    name: Name
    start: Minute
    end: PositiveMinute

    @model_validator(mode="after")
    def ends_after_start(self):
        if self.end <= self.start:
            raise ValueError("يجب أن تنتهي الفترة بعد بدايتها")
        return self


class Capacity(Period):
    capacity: int = Field(ge=0, le=100)


class Shift(Period):
    required: int = Field(ge=0, le=100)


def validate_periods(periods, contiguous=False):
    if len({p.name for p in periods}) != len(periods):
        raise ValueError("استخدم أسماء مختلفة للفترات")
    end = 0
    for p in periods:
        if p.start < end or (contiguous and p.start != end):
            raise ValueError("رتب الفترات زمنيًا. تغطية المحاكاة تبدأ من صفر وتتصل دون تداخل أو فجوات")
        end = p.end


class Visit(Strict):
    arrival: Minute
    service: PositiveMinute


class QueueStudy(Study):
    clock_origin: Minute | None = None
    kind: Literal["queue"]
    periods: list[Capacity] = Field(min_length=1, max_length=48)
    visits: list[Visit] = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def timeline(self):
        validate_periods(self.periods, contiguous=True)
        if any(v.arrival >= self.periods[-1].end for v in self.visits):
            raise ValueError("يجب أن يقع كل وصول قبل نهاية مدة التجربة")
        return self


class Staff(Strict):
    name: Name
    cost: float = Field(ge=0, le=1000000)
    max_shifts: int = Field(ge=0, le=48)
    available: list[Name] = Field(max_length=48)

    @model_validator(mode="after")
    def check_cost(self):
        amount = Decimal(str(self.cost)) * 100
        if amount != amount.to_integral_value():
            raise ValueError("أدخل تكلفة الوردية بدقة منزلتين عشريتين على الأكثر")
        return self


class Roster(Study):
    clock_origin: Minute | None = None
    kind: Literal["schedule"]
    currency: str = Field(min_length=1, max_length=24)
    shifts: list[Shift] = Field(min_length=1, max_length=48)
    staff: list[Staff] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def matching(self):
        validate_periods(self.shifts)
        known = {s.name for s in self.shifts}
        if len({s.name for s in self.staff}) != len(self.staff):
            raise ValueError("يجب تمييز كل موظف باسم أو رمز مختلف")
        for s in self.staff:
            if not set(s.available) <= known or len(s.available) != len(set(s.available)):
                raise ValueError("راجع أسماء الورديات المتاحة لكل موظف")
        return self


class Cohort(Study):
    kind: Literal["cohort"]
    unit: str = Field(min_length=1, max_length=32)
    steps: int = Field(ge=1, le=240)
    states: list[Name] = Field(min_length=2, max_length=16)
    initial: list[Annotated[float, Field(ge=0, le=100000000)]] = Field(min_length=2, max_length=16)
    transitions: list[Annotated[list[Probability], Field(min_length=2, max_length=16)]] = Field(min_length=2, max_length=16)

    @model_validator(mode="after")
    def closed_population(self):
        n = len(self.states)
        if len(set(self.states)) != n or len(self.initial) != n or len(self.transitions) != n or not sum(self.initial):
            raise ValueError("طابق عدد الحالات والأعداد الأولية وصفوف مصفوفة الانتقال، وأدخل مجموعة غير فارغة")
        for row in self.transitions:
            if len(row) != n or abs(sum(row) - 1) > 1e-8:
                raise ValueError("مجموع احتمالات الانتقال من كل حالة يجب أن يساوي واحدًا")
        return self


class Evidence(Strict):
    field: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=300)
    location: str = Field(default="", max_length=250)
    value: str = Field(default="", max_length=360)
    url: str = Field(default="", max_length=1200, pattern=r"^(https?://[^\s]+)?$")


def example(kind):
    common = {"schema_version": 2, "assumptions": "مثال افتراضي قابل للتعديل قبل التشغيل.",
              "data_source": "أرقام توضيحية"}
    periods = [{"name": "الصباح", "start": 0, "end": 60}, {"name": "الظهر", "start": 60, "end": 120}]
    if kind == "queue":
        return QueueStudy(**common, kind=kind, name="انتظار مركز الخدمة",
                          periods=[dict(p, capacity=1) for p in periods],
                          visits=[{"arrival": t, "service": 8} for t in range(0, 120, 5)]).model_dump()
    if kind == "schedule":
        return Roster(**common, kind=kind, name="توزيع ورديات المركز", currency="ر.س",
                      shifts=[dict(p, required=i + 1) for i, p in enumerate(periods)],
                      staff=[{"name": "أ", "cost": 80, "max_shifts": 2, "available": ["الصباح", "الظهر"]},
                             {"name": "ب", "cost": 65, "max_shifts": 1, "available": ["الظهر"]}]).model_dump()
    if kind == "cohort":
        return Cohort(**common, kind=kind, name="تغيّر حالة اشتراكات", unit="شهر", steps=6,
                      states=["نشط", "متوقف"], initial=[100, 0], transitions=[[0.9, 0.1], [0.2, 0.8]]).model_dump()
    raise ValueError("نوع التجربة غير مدعوم")
