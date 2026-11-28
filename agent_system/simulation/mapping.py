"""Map visible spreadsheet/PDF columns to the quantities an experiment actually uses."""
import math
import re
import unicodedata

from .documents import col_name
from .models import Evidence, QueueStudy, Roster, Cohort
from .schema import ProcessSpec


def norm(value):
    text = unicodedata.normalize("NFKC", str(value)).lower().translate(str.maketrans("أإآىة٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "ااايه01234567890123456789."))
    return re.sub(r"[\W_]+", " ", re.sub(r"[\u064b-\u065fـ]", "", text)).strip()


ALIASES = {
    "parameter": ["المؤشر", "الإعداد", "المتغير", "parameter", "setting"],
    "value": ["القيمة", "value"],
    "stage": ["المرحلة", "اسم المرحلة", "stage", "station"],
    "service": ["زمن الخدمة", "زمن الخدمة بالدقائق", "مدة الخدمة", "service minutes", "service", "service time"],
    "capacity": ["عدد الموارد", "عدد الموارد المتوازية", "السعة", "الموارد", "capacity", "servers"],
    "arrival": ["دقيقة الوصول", "وقت الوصول", "وصول", "arrival", "arrival time", "arrival minutes"],
    "period": ["الفترة", "اسم الوردية", "الوردية", "shift", "period"],
    "start": ["من دقيقة", "بداية الفترة", "بداية", "البداية", "start", "start minute"],
    "end": ["إلى دقيقة", "نهاية الفترة", "نهاية", "النهاية", "end", "end minute"],
    "required": ["التغطية المطلوبة", "العدد المطلوب", "المطلوب", "required", "demand"],
    "person": ["الموظف", "رمز الموظف", "اسم الموظف", "employee", "staff", "worker"],
    "cost": ["تكلفة الوردية", "التكلفة لكل وردية", "cost", "cost per shift"],
    "max_shifts": ["أقصى ورديات", "الحد الأقصى للورديات", "max shifts", "max_shifts"],
    "available": ["الورديات المتاحة", "متاح في", "available", "availability"],
    "state": ["الحالة", "state"],
    "initial": ["العدد الأولي", "عدد البداية", "initial", "initial count"],
    "from_state": ["من حالة", "الحالة الأصلية", "from state"],
    "to_state": ["إلى حالة", "الحالة التالية", "to state"],
    "probability": ["احتمال الانتقال", "احتمال", "probability"],
}
LOOKUP = {norm(alias): key for key, values in ALIASES.items() for alias in [key, *values]}
PARAMETERS = {
    "horizon": ["مدة التجربة", "مدة التجربة بالدقائق", "horizon minutes", "horizon"],
    "interval": ["وصول وحدة كل", "الفاصل بين الوصول", "فاصل الوصول", "arrival interval", "arrival interval minutes"],
    "limit": ["أقصى عدد للوحدات", "حد الوحدات", "max entities", "limit"],
    "currency": ["العملة", "currency"],
    "steps": ["عدد الفترات", "عدد الخطوات", "steps"],
    "unit": ["وحدة الزمن", "unit"],
}
PARAM_LOOKUP = {norm(s): k for k, variants in PARAMETERS.items() for s in variants}
MANDATORY = {"process": [("stage", "service", "capacity")], "queue": [("arrival", "service"), ("period", "start", "end", "capacity")],
             "schedule": [("period", "start", "end", "required"), ("person", "cost", "max_shifts", "available")],
             "cohort": [("state", "initial"), ("from_state", "to_state", "probability")]}


def guess(sheet):
    best = {"header": 0, "columns": {}}
    for row in sheet["rows"][:12]:
        cols = {}
        ambiguous = set()
        for i, cell in enumerate(row["cells"]):
            key = LOOKUP.get(norm(cell))
            if not key and not sheet["excel"] and re.search(r"[ء-ي]", cell):
                key = LOOKUP.get(norm(cell[::-1]))
            if key in cols:
                ambiguous.add(key)
            elif key:
                cols[key] = i
        for key in ambiguous:
            cols.pop(key, None)
        if len(cols) > len(best["columns"]):
            best = {"header": row["number"], "columns": cols}
    return best


def candidates(doc, maps):
    shapes = [set(m["columns"]) for m in maps.values()]
    return [kind for kind, groups in MANDATORY.items() if all(any(set(g) <= shape for shape in shapes) for g in groups)]


def number(value, *, clock=False):
    raw = str(value).strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789."))
    if clock and re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", raw):
        h, m, *sec = map(int, raw.split(":"))
        if h < 24 and m < 60 and (not sec or sec[0] < 60):
            return h * 60 + m + (sec[0] if sec else 0) / 60
    try:
        n = float(raw)
    except ValueError:
        raise ValueError("قيمة عددية أو وحدة غير مفهومة") from None
    if not math.isfinite(n):
        raise ValueError("قيمة عددية غير صالحة")
    return n


def get_rows(doc, maps, fields, *, optional=False):
    found = []
    for i, s in enumerate(doc["sheets"]):
        mapping = maps[str(i)]
        cols = mapping["columns"]
        if not set(fields) <= set(cols):
            continue
        for row in s["rows"]:
            if row["number"] <= mapping["header"]:
                continue
            values, locations = {}, {}
            for k in fields:
                ix = cols[k]
                cell = row["cells"][ix] if ix < len(row["cells"]) else ""
                values[k] = cell
                locations[k] = (f'{s["origin"]}!{col_name(ix)}{row["number"]}' if s["excel"]
                                else f'{s["origin"]} · صف {row["number"]} عمود {ix + 1}')
            if any(values.values()):
                found.append((values, locations))
    if not found and not optional:
        raise ValueError("اربط أعمدة " + "، ".join(ALIASES[k][0] for k in fields) + " من معاينة الملف.")
    return found


def build_file(kind, doc, maps):
    groups = MANDATORY[kind]
    evidence = []
    # One entry per mapped source column, with exact first/last cells. Row order is preserved in the snapshot.
    def read(fields, *, optional=False):
        rows = get_rows(doc, maps, fields, optional=optional)
        for k in fields:
            by_origin = {}
            for vals, locs in rows:
                loc = locs[k]
                origin = loc.rsplit("!", 1)[0] if "!" in loc else loc.rsplit(" · صف ", 1)[0]
                by_origin.setdefault(origin, []).append((loc, vals[k]))
            for subset in by_origin.values():
                first, last = subset[0], subset[-1]
                loc = first[0] if len(subset) == 1 else first[0] + " … " + last[0]
                evidence.append(Evidence(field=ALIASES[k][0], source=doc["name"], location=loc,
                                         value=f"{len(subset)} صف · أول قيمة: {first[1][:220]}").model_dump())
        return rows

    params = {}
    for row, refs in get_rows(doc, maps, ("parameter", "value"), optional=True):
        key = PARAM_LOOKUP.get(norm(row["parameter"]))
        if key:
            if key in params:
                raise ValueError("تكرر الإعداد " + row["parameter"] + ". اختر ورقة واحدة أو صحح القيم.")
            params[key] = (row["value"], refs["value"])

    def setting(key, default=None, numeric=True):
        label = PARAMETERS[key][0]
        if key not in params:
            if default is None:
                raise ValueError("أضف " + label + " في جدول الإعدادات (المتغير، القيمة)، ثم ارفع الملف.")
            evidence.append(Evidence(field=label, source="افتراض قابل للتعديل", value=str(default)).model_dump())
            return default
        value, loc = params[key]
        evidence.append(Evidence(field=label, source=doc["name"], location=loc, value=value[:300]).model_dump())
        try:
            return number(value) if numeric else value
        except ValueError as e:
            raise ValueError(f"{loc} · {label}: {e}") from None

    def numeric(row, refs, k, clock=False):
        try:
            text = row[k].strip()
            if k == "probability" and text.endswith(("%", "٪")):
                return number(text[:-1]) / 100
            return number(text, clock=clock)
        except ValueError as e:
            raise ValueError(refs[k] + " · " + ALIASES[k][0] + ": " + str(e)) from None

    common = {"name": doc["name"].rsplit(".", 1)[0][:80], "data_source": doc["name"],
              "assumptions": "مدخلات مستخرجة من الملف. راجع الوحدات وقواعد التجربة قبل التشغيل."}
    if kind == "process":
        stages = [{"id": f"stage{i}", "name": r["stage"], "minutes": numeric(r, ref, "service"),
                   "capacity": numeric(r, ref, "capacity")} for i, (r, ref) in enumerate(read(groups[0]), 1)]
        spec = {**common, "stages": stages, "horizon_minutes": setting("horizon"),
                "arrival_interval_minutes": setting("interval"), "max_entities": setting("limit", 200)}
    elif kind == "cohort":
        state_rows = read(groups[0])
        names = [r["state"] for r, _ in state_rows]
        if not 2 <= len(names) <= 16 or len(set(names)) != len(names):
            raise ValueError("حدد بين حالتين و١٦ حالة بأسماء مميزة قبل ربط الانتقالات.")
        matrix = [[0.0] * len(names) for _ in names]
        seen = set()
        for r, ref in read(groups[1]):
            pair = (r["from_state"], r["to_state"])
            if pair in seen or any(s not in names for s in pair):
                raise ValueError("راجع أسماء الحالات والانتقالات المكررة عند " + ref["from_state"])
            seen.add(pair)
            matrix[names.index(pair[0])][names.index(pair[1])] = numeric(r, ref, "probability")
        spec = {**common, "kind": kind, "states": names, "initial": [numeric(r, f, "initial") for r, f in state_rows],
                "transitions": matrix, "steps": setting("steps"), "unit": setting("unit", numeric=False)}
    else:
        capacity_key = "capacity" if kind == "queue" else "required"
        shifts = read(("period", "start", "end", capacity_key))
        records = read(groups[0]) if kind == "queue" else []
        times = [(r[k], f[k]) for r, f in shifts for k in ("start", "end")]
        times.extend((r["arrival"], f["arrival"]) for r, f in records)
        clocks = [":" in text for text, _ in times]
        if any(clocks) and not all(clocks):
            raise ValueError("استخدم توقيت الساعة لجميع أوقات الوصول وبدايات الفترات ونهاياتها، أو استخدم دقائق من نفس نقطة البداية.")
        origin = min(numeric(r, f, "start", True) for r, f in shifts) if all(clocks) else 0
        if all(clocks):
            common["clock_origin"] = origin
            first, refs = min(shifts, key=lambda item: numeric(*item, "start", True))
            label = "الدقيقة صفر عند " + first["start"]
            common["assumptions"] += " " + label + "."
            evidence.append(Evidence(field="بداية الزمن", source=doc["name"], location=refs["start"], value=label).model_dump())
        periods = [{"name": r["period"], "start": numeric(r, f, "start", True) - origin,
                    "end": numeric(r, f, "end", True) - origin, capacity_key: numeric(r, f, capacity_key)} for r, f in shifts]
        periods.sort(key=lambda p: p["start"])
        if kind == "queue":
            visits = [{"arrival": numeric(r, f, "arrival", True) - origin, "service": numeric(r, f, "service")}
                      for r, f in records]
            spec = {**common, "kind": kind, "visits": visits, "periods": periods}
        else:
            staff = [{"name": r["person"], "cost": numeric(r, f, "cost"), "max_shifts": numeric(r, f, "max_shifts"),
                     "available": [n.strip() for n in re.split(r"[,،;؛|]", r["available"]) if n.strip()]}
                    for r, f in read(groups[1])]
            spec = {**common, "kind": kind, "staff": staff, "shifts": periods, "currency": setting("currency", "وحدة نقدية", False)}
    if len(evidence) > 75:
        raise ValueError("اربط جداول أقل حتى يمكن توثيق كل مصدر في هذه النسخة.")
    models = {"process": ProcessSpec, "queue": QueueStudy, "schedule": Roster, "cohort": Cohort}
    return models[kind].model_validate(spec).model_dump(), evidence
