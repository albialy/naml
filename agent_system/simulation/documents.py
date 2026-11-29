"""Bounded extraction of spreadsheet values and PDF tables with original locations."""
import datetime
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile

MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 600
MAX_COLUMNS = 24
MAX_CHARS = 100000
MAX_PAGES = 12
slots = threading.BoundedSemaphore(1)


def col_name(index):
    from openpyxl.utils import get_column_letter
    return get_column_letter(index + 1)


def text_value(value):
    if value is None:
        return ""
    if isinstance(value, (datetime.time, datetime.datetime, datetime.date)):
        return value.isoformat()
    return str(value).strip()


def grid(name, origin, rows, *, excel=False, scanned=False, text=""):
    if any(len(values) > MAX_COLUMNS for _, values in rows):
        raise ValueError("تجاوز الجدول ٢٤ عمودًا. ارفع الأعمدة اللازمة للتجربة.")
    if len(rows) > MAX_ROWS or any(len(cell) > 1200 for _, values in rows for cell in values):
        raise ValueError("الجدول أكبر من مساحة المراجعة. ارفع الجزء الخاص بهذه التجربة.")
    return {"name": name, "origin": origin, "excel": excel, "scanned": scanned,
            "rows": [{"number": n, "cells": values} for n, values in rows], "text": text}


def spreadsheet(data):
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.infolist()
        if (len(info) > 400 or sum(z.file_size for z in info) > 18 * 1024 * 1024 or
                any(z.flag_bits & 1 or z.filename.lower().endswith("vbaproject.bin") for z in info)):
            raise ValueError("اختر مصنفًا أصغر بصيغة xlsx يحتوي على القيم فقط.")
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    sheets, warnings = [], []
    try:
        visible = [ws for ws in wb.worksheets if ws.sheet_state == "visible"]
        if len(visible) > 12:
            raise ValueError("الحد الأقصى ١٢ ورقة ظاهرة في الملف.")
        for ws in visible:
            ws.reset_dimensions()
            rows = []
            for n, row in enumerate(ws.iter_rows(), 1):
                if n > MAX_ROWS + 100 or len(row) > MAX_COLUMNS:
                    raise ValueError("الورقة كبيرة. انسخ نطاق البيانات اللازم إلى ملف أصغر.")
                values = [(text_value(c.value) if c.data_type not in ("f", "e") else "[قيمة تحتاج مراجعة]") for c in row]
                if any(c.data_type in ("f", "e") for c in row):
                    msg = f"{ws.title} · الصف {n} يحتوي صيغة أو خطأ. صدّر القيمة المحسوبة لاعتمادها."
                    if len(warnings) < 12:
                        warnings.append(msg)
                while values and not values[-1]:
                    values.pop()
                if values:
                    rows.append((n, values))
            if rows:
                sheets.append(grid(ws.title, ws.title, rows, excel=True))
    finally:
        wb.close()
    return sheets, warnings


def scan_page(document, index):
    if not shutil.which("tesseract"):
        raise ValueError("تعذرت القراءة الضوئية هنا. ارفع نسخة نصية أو ملف Excel.")
    page = document[index]
    try:
        width, height = page.get_size()
        if min(width, height) <= 0 or not math.isfinite(width * height):
            raise ValueError("تعذر تحديد أبعاد الصفحة")
        scale = min(2.5, 2200 / max(width, height), math.sqrt(3000000 / (width * height)))
        bitmap = page.render(scale=scale)
        try:
            buffer = io.BytesIO()
            bitmap.to_pil().save(buffer, format="PNG")
        finally:
            bitmap.close()
    finally:
        page.close()
    out = subprocess.run(["tesseract", "stdin", "stdout", "-l", "ara+eng", "--psm", "6"],
                         input=buffer.getvalue(), capture_output=True, timeout=12, check=True)
    return out.stdout.decode("utf-8", "replace").strip()


def pdf_document(data):
    import pdfplumber
    import pypdfium2 as pdfium
    sheets, warnings = [], []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ValueError("ارفع حتى ١٢ صفحة تتعلق بالسؤال.")
        rendered = None
        try:
            for i, page in enumerate(pdf.pages, 1):
                name = f"صفحة {i}"
                text = (page.extract_text() or "").strip()
                scanned = len(text) < 6 and bool(page.images)
                if scanned:
                    if rendered is None:
                        rendered = pdfium.PdfDocument(data)
                    text = scan_page(rendered, i - 1)
                    warnings.append(f"{name} قُرئت ضوئيًا؛ راجع الأرقام مقابل الأصل.")
                if len(text) > 14000:
                    raise ValueError("يوجد نص كثيف جدًا في الصفحة؛ اختر المقطع المطلوب.")
                tables = [] if scanned else page.extract_tables()
                if tables:
                    for j, matrix in enumerate(tables, 1):
                        title = f"{name} · جدول {j}"
                        rows = [(n, [text_value(v) for v in row]) for n, row in enumerate(matrix, 1)]
                        sheets.append(grid(title, title, rows, text=text if j == 1 else ""))
                elif text:
                    # Exported delimited tables remain mappable even without drawn cell borders.
                    rows = [(n, [s.strip() for s in re.split(r"\s*\|\s*|\t|\s{3,}", line)])
                            for n, line in enumerate(text.splitlines(), 1) if line.strip()]
                    sheets.append(grid(name, name, rows, scanned=scanned, text=text))
                else:
                    warnings.append(f"{name} لا تحتوي نصًا مقروءًا.")
        finally:
            if rendered is not None:
                rendered.close()
    return sheets, warnings


def parse(data, extension):
    if extension == "xlsx" and data.startswith(b"PK"):
        sheets, warnings = spreadsheet(data)
    elif extension == "pdf" and data.lstrip().startswith(b"%PDF-"):
        sheets, warnings = pdf_document(data)
    else:
        raise ValueError("المحتوى لا يطابق صيغة xlsx أو PDF.")
    if not sheets:
        raise ValueError("لم نجد نصًا أو خلايا قابلة للاستخدام.")
    if len(sheets) > 36 or sum(len(s["text"]) + sum(sum(map(len, row["cells"])) for row in s["rows"]) for s in sheets) > MAX_CHARS:
        raise ValueError("حجم النص المستخرج كبير. ارفع الصفحات أو الأعمدة المرتبطة بسؤالك.")
    return {"sheets": sheets, "warnings": warnings}


def extract(data, extension):
    if not slots.acquire(blocking=False):
        raise ValueError("جارٍ قراءة ملف آخر. أعد المحاولة بعد قليل.")
    try:
        env = {k: os.environ[k] for k in ("PATH", "LANG", "PYTHONPATH", "TESSDATA_PREFIX", "LD_LIBRARY_PATH") if k in os.environ}
        proc = subprocess.run([sys.executable, "-m", __name__, extension], input=data, capture_output=True,
                              timeout=48, env={**env, "OMP_THREAD_LIMIT": "1", "OMP_NUM_THREADS": "1",
                                               "OPENBLAS_NUM_THREADS": "1"})
        if proc.returncode:
            raise ValueError("تعذرت قراءة الملف ضمن الموارد المتاحة. ارفع نطاقًا أصغر.")
        payload = json.loads(proc.stdout)
        if "error" in payload:
            raise ValueError(payload["error"])
        return payload
    except subprocess.TimeoutExpired:
        raise ValueError("استغرقت قراءة الملف وقتًا طويلًا. ارفع صفحاته ذات الصلة فقط.") from None
    finally:
        slots.release()


if __name__ == "__main__":
    try:
        if sys.platform == "linux":
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (400 * 1024 ** 2,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, (42, 44))
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("تجاوز الملف الحجم المسموح")
        out = parse(raw, sys.argv[1])
    except ValueError as exc:
        # Only our Arabic, user-facing errors should leave the parser.
        msg = str(exc)
        out = {"error": msg if re.match(r"^[\u0600-\u06ff]", msg) else "الملف غير قابل للقراءة. راجع الصيغة أو الحماية."}
    except Exception:
        out = {"error": "تعذرت قراءة الملف. جرّب نسخة غير محمية أو حوّل الجداول إلى Excel."}
    print(json.dumps(out, ensure_ascii=False))
