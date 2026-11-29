import copy
import io
import itertools

import pytest
from fastapi import HTTPException
from openpyxl import Workbook
from pydantic import ValidationError

from agent_system.api.routes import simulation_intake as intake
from agent_system.simulation import documents, mapping, planner, service
from agent_system.simulation.engine import run_experiment
from agent_system.simulation.models import Cohort, Evidence, QueueStudy, example
from agent_system.simulation.schema import RunRequest, SaveScenario, template
from agent_system.simulation.worker import run_one


def metrics(spec):
    return {m["key"]: m["value"] for m in run_experiment(spec, 1)["metrics"]}


def file_doc(extension, binary):
    return {**documents.extract(binary, extension), "name": "visits." + extension}


def xlsx(tables):
    book = Workbook()
    for i, (title, rows) in enumerate(tables):
        sheet = book.create_sheet(title) if i else book.active
        sheet.title = title
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def pdf_tables(tables):
    # Small text-only PDF fixture. The application itself only needs a PDF reader.
    objects = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    page_ids = []
    for _, rows in tables:
        instructions = ["BT /F1 13 Tf 24 700 Td 22 TL"]
        for row in rows:
            instructions.append("(" + " | ".join(map(str, row)) + ") Tj T*")
        body = ("\n".join(instructions) + "\nET").encode("ascii")
        page = len(objects) + 1
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >> /Contents {page+1} 0 R >>".encode(),
                    f"<< /Length {len(body)} >>\nstream\n".encode() + body + b"\nendstream"]
        page_ids.append(f"{page} 0 R")
    objects[:2] = [b"<< /Type /Catalog /Pages 2 0 R >>",
                   f"<< /Type /Pages /Kids [{' '.join(page_ids)}] /Count {len(page_ids)} >>".encode()]
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(raw)
    raw.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        raw.extend(f"{offset:010d} 00000 n \n".encode())
    raw.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(raw)


def test_production_from_chat_and_followup_reproduces_historical_result(database):
    words = "خط إنتاج لمدة ٤٨٠ دقيقة، تصل وحدة كل ٥ دقائق، التشكيل ٦ دقائق بمورد واحد، الفحص ٣ دقائق بمورد واحد، التعبئة ٤ دقائق بمورد واحد"
    draft = planner.draft(planner.DraftRequest(question=words), "alice")
    spec = draft["spec"]
    assert len(draft["evidence"]) == 6
    summary = run_experiment(spec, 1)["summary"]
    assert [summary[k]["mean"] for k in ("completed", "work_in_progress", "mean_flow_minutes")] == [78, 18, 51.5]
    revised = planner.draft(planner.DraftRequest(current=spec, evidence=draft["evidence"], question="غير عدد موارد التشكيل إلى ٢"), "alice")
    assert spec["stages"][0]["capacity"] == 1 and revised["spec"]["stages"][0]["capacity"] == 2


def test_identical_observed_data_in_pdf_and_workbook():
    tables = [("Visits", [["arrival", "service"], [0, 4], [2, 4]]),
              ("Hours", [["period", "start", "end", "capacity"], ["Morning", 0, 20, 1]])]
    values = []
    for ext, contents in [("pdf", pdf_tables(tables)), ("xlsx", xlsx(tables))]:
        doc = file_doc(ext, contents)
        mapped = planner.draft(planner.DraftRequest(method="queue"), "alice", doc)
        values.append(metrics(mapped["spec"]))
        expected = "صفحة 1" if ext == "pdf" else "Visits!A2"
        assert any(expected in evidence["location"] for evidence in mapped["evidence"])
    assert values[0] == values[1] == {"completed": 2, "remaining": 0, "wait": 1.0}


def test_mappings_validate_ambiguous_headers_and_formula_locations():
    doc = file_doc("xlsx", xlsx([("Visits", [["x", "y"], [0, 4], [2, "=1+3"]]),
                                 ("Hours", [["period", "start", "end", "capacity"], ["Morning", 0, 20, 1]])]))
    assert doc["warnings"]
    body = planner.DraftRequest(method="queue", mappings={"0": {"header": 1, "columns": {"arrival": 0, "service": 1}}})
    answer = planner.draft(body, "alice", doc)
    assert answer["spec"] is None and "Visits!B3" in answer["message"]
    assert "service" not in mapping.guess({"excel": True, "rows": [{"number": 1, "cells": ["service", "service"]}]})["columns"]


def test_upload_draft_save_and_worker_across_methods(client, headers, monkeypatch):
    monkeypatch.setenv("NAML_SIMULATION_ENABLED", "true")
    service.pulse()
    url = "/api/simulation/"
    file = client.get(url + "examples/workbook", headers=headers)
    upload = client.post(url + "imports", params={"filename": "center.xlsx"}, content=file.content, headers=headers)
    assert upload.status_code == 200, upload.text
    ref = upload.json()
    assert set(ref["choices"]) == {"queue", "schedule"}
    attached = Evidence(field="تعريف", source="مرجع مختار", location="النص", value="دقيقة", url="https://example.org/method")
    for kind, question, expected in [("queue", "فين بيطول الانتظار؟", [14, 10, 21]), ("schedule", "وزع الموظفين بأقل تكلفة", [225, 3, 0])]:
        req = {"question": question, "import_id": ref["id"], "evidence": [attached.model_dump()]}
        drafted = client.post(url + "draft", json=req, headers=headers).json()
        assert drafted["spec"]["kind"] == kind
        assert attached.model_dump() in drafted["evidence"]
        saved = client.post(url + "scenarios", headers=headers, json={k: drafted[k] for k in ("spec", "evidence")}).json()
        run = client.post(url + "runs", headers=headers, json={"scenario_id": saved["id"], "reviewed": True, "request_key": "sample-run-" + kind, "repetitions": 1}).json()
        assert run["status"] == "queued" and service.claim() is None and run_one()
        detail = client.get(url + "runs/" + run["id"], headers=headers).json()
        assert [m["value"] for m in detail["result"]["metrics"]] == expected
        assert detail["evidence"] == saved["evidence"] and "engine_version" not in detail["result"]
    with pytest.raises(HTTPException) as forbidden:
        intake.cached("unrelated user", None, ref["id"])
    assert forbidden.value.status_code == 404
    assert client.post(url+"imports", params={"filename":"old.xls"}, content=b"none", headers=headers).status_code == 415
    assert client.post(url+"imports", params={"filename":"bad.pdf"}, content=b"invalid", headers=headers).status_code == 422


def test_additional_constraints_do_not_silently_run_baseline(database, monkeypatch):
    doc = file_doc("xlsx", intake.workbook(None).body)
    asked = []
    def clarify(_, payload):
        asked.append(payload["question"])
        return {"spec": None, "message": "ما الحد الأقصى للميزانية؟", "design": {"measure": "التغطية ضمن الميزانية"}}
    monkeypatch.setattr(planner, "model_answer", clarify)
    q = "وزع الموظفين بأقل تكلفة بشرط ميزانية محددة"
    response = planner.draft(planner.DraftRequest(question=q), "alice", doc)
    assert asked == [q] and response["spec"]["kind"] == "design"
    assert response["spec"]["measure"] == "التغطية ضمن الميزانية"


def test_unknown_method_can_save_design_and_cannot_enqueue(database, monkeypatch):
    monkeypatch.setattr(planner, "model_answer", lambda *args: None)
    q = "كيف يتغير تفاعل المارة مع بعضهم في الساحة؟"
    d = planner.draft(planner.DraftRequest(question=q), "alice")
    assert d["spec"]["objective"] == q and d["spec"]["validation"]
    saved = service.save_scenario("alice", SaveScenario(spec=d["spec"]))
    with pytest.raises(HTTPException) as error:
        service.enqueue("alice", RunRequest(scenario_id=saved["id"], reviewed=True, request_key="design-check"))
    assert error.value.status_code == 422 and service.list_runs("alice") == []


def test_calculated_changes_require_matching_proof(database, monkeypatch):
    old = template()
    modified = copy.deepcopy(old)
    modified["stages"][0]["minutes"] = 11
    answer = {"spec": modified, "message": "راجع التعديل", "proof": {}}
    monkeypatch.setattr(planner, "model_answer", lambda *args: answer)
    req = planner.DraftRequest(current=old, question="مدة التشكيل ١١ دقيقة")
    assert planner.draft(req, "alice")["spec"] is None
    answer["proof"] = {"stages.0.minutes": {"ref": "Q", "quote": "١٢ دقيقة"}}
    assert planner.draft(req, "alice")["spec"] is None
    answer["proof"]["stages.0.minutes"]["quote"] = "١١ دقيقة"
    assert planner.draft(req, "alice")["spec"] == modified


def test_queue_boundaries_nonpreemption_and_composite_coverage():
    queue, schedule = example("queue"), example("schedule")
    after = {**queue, "periods": run_experiment(schedule, 1)["coverage"]}
    assert metrics(after)["wait"] < metrics(queue)["wait"]
    assert metrics(after)["completed"] > metrics(queue)["completed"]
    unusual = {**queue, "visits": [{"arrival":0,"service":5},{"arrival":2,"service":1}],
               "periods": [{"name":"A","start":0,"end":2,"capacity":1},
                           {"name":"B","start":2,"end":6,"capacity":0},
                           {"name":"C","start":6,"end":7,"capacity":1}]}
    assert metrics(unusual) == {"completed":1,"remaining":1,"wait":2}
    with pytest.raises(ValidationError):
        QueueStudy.model_validate({**unusual,"visits":[{"arrival":7,"service":1}]})


def test_schedule_matches_exhaustive_assignment_with_shortfall_and_decimal_cost():
    spec = example("schedule")
    spec["staff"][0].update(cost=2.51, max_shifts=1)
    spec["staff"][1].update(cost=1.10, available=["الصباح"], max_shifts=1)
    shifts = [s["name"] for s in spec["shifts"]]
    feasible = []
    for choices in itertools.product(*[[None, *p["available"]] for p in spec["staff"]]):
        if all(choices.count(s) <= v["required"] for s, v in zip(shifts,spec["shifts"])):
            feasible.append((-sum(s is not None for s in choices), sum(round(p["cost"]*100) for p,s in zip(spec["staff"],choices) if s)))
    covered, cents = min(feasible)
    assert metrics(spec) == {"covered":-covered, "cost":cents/100,"shortfall":1}
    spec["staff"][0]["available"] = spec["staff"][1]["available"] = []
    assert metrics(spec) == {"covered":0,"cost":0,"shortfall":3}


def test_closed_cohort_conservation_and_probability_validation():
    spec = example("cohort")
    rows = run_experiment(spec,1)["tables"][0]["rows"]
    assert rows[1] == [1,90,10] and rows[2] == pytest.approx([2,83,17])
    assert all(sum(row[1:]) == pytest.approx(100) for row in rows)
    spec["transitions"][0][1] = 0.4
    with pytest.raises(ValidationError):
        Cohort.model_validate(spec)


def test_public_sources_use_selected_query_and_page_text(client, headers, monkeypatch):
    seen = []
    class Reader:
        def search(self, query, max_results):
            seen.append(query)
            return [{"url":"https://example.org/method", "title":"مرجع", "snippet":"تعريف الزمن"}]
    monkeypatch.setattr(intake,"get_search",lambda: Reader())
    monkeypatch.setattr(intake.browser_client,"capture",lambda **kw: {"url":kw["url"],"title":"قياس","text":"زمن الرصد بالدقائق"})
    route = "/api/simulation/sources/"
    assert client.post(route+"search",headers=headers,json={"query":"تعريف زمن الخدمة"}).json()[0]["title"] == "مرجع"
    assert seen == ["تعريف زمن الخدمة"]
    assert client.post(route+"read",headers=headers,json={"url":"https://example.org/method"}).json()["text"] == "زمن الرصد بالدقائق"

def test_clock_time_files_require_a_single_time_basis():
    tables = [("Visits", [["arrival", "service"], ["08:00", 4], ["08:02", 4]]),
              ("Hours", [["period", "start", "end", "capacity"], ["AM", "08:00", "08:20", 1]])]
    request = planner.DraftRequest(method="queue")
    result = planner.draft(request, "alice", file_doc("xlsx", xlsx(tables)))
    assert metrics(result["spec"])["wait"] == 1
    assert any(e["location"] == "Hours!B2" and "08:00" in e["value"] for e in result["evidence"])
    tables[0][1][-1][0] = 2
    unclear = planner.draft(request, "alice", file_doc("xlsx", xlsx(tables)))
    assert unclear["spec"] is None and "نقطة البداية" in unclear["message"]

def test_cohort_accepts_explicit_percentages_and_retains_their_source():
    tables = [("States", [["state", "initial"], ["Active", 100], ["Paused", 0]]),
              ("Changes", [["from state", "to state", "probability"], ["Active", "Active", "90%"],
                           ["Active", "Paused", "١٠٪"], ["Paused", "Paused", "100%"]]),
              ("Params", [["parameter", "value"], ["steps", 1], ["unit", "month"]])]
    d = planner.draft(planner.DraftRequest(method="cohort"), "alice", file_doc("xlsx", xlsx(tables)))
    assert run_experiment(d["spec"], 1)["tables"][0]["rows"][1] == [1, 90, 10]
    assert any("Changes!C2" in e["location"] for e in d["evidence"])
