"""Civil date at submission time. Device supplies a time zone, never today's date."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

WEEK = "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split()
GREG = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
HIJRI = "محرم|صفر|ربيع الأول|ربيع الآخر|جمادى الأولى|جمادى الآخرة|رجب|شعبان|رمضان|شوال|ذو القعدة|ذو الحجة".split("|")
# ICU islamic-umalqura month lengths from 1440 AH. Each bit adds a day to 29.
START = date.fromisoformat("2018-09-11")
MONTHS = [698,1461,1450,3413,2714,2350,622,1373,2778,1748,1701,2855,2637,1197,1389,2906,1876,3913,3730,3366,2646,854,1717,2986,2962,2853,1675,2715,1370,2778,1460,3497,2898,2714,1334,630,1397,2802,1748,1705,1365,685,1213,2490,1396,2921,2898,2709,1325,2653,1242,2777,1714,3733,3626,3222,2350,2733,1386,3429,3402]


def umm_al_qura(day):
    left = (day - START).days
    if left < 0:
        return None
    for year, mask in enumerate(MONTHS, 1440):
        for month in range(12):
            length = 29 + ((mask >> month) & 1)
            if left < length:
                return f"{left+1} {HIJRI[month]} {year} هـ"
            left -= length
    return None


def local_time(memory):
    stamp = datetime.fromisoformat(memory.created_at)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    zone = memory.execution.get("timezone")
    if zone and re.fullmatch(r"[A-Za-z0-9_+/-]{1,80}", zone):
        try:
            return stamp.astimezone(ZoneInfo(zone)), zone
        except (ZoneInfoNotFoundError, ValueError):
            pass
    minutes = memory.execution.get("offset")
    if type(minutes) is int and -720 <= minutes <= 840:
        tz = timezone(timedelta(minutes=minutes))
        return stamp.astimezone(tz), str(tz)
    return stamp.astimezone(timezone.utc), "UTC"


def date_text(memory):
    now, zone = local_time(memory)
    day = now.date()
    hijri = umm_al_qura(day)
    lunar = f"{hijri} وفق تقويم أم القرى" if hijri else "التاريخ الهجري خارج نطاق التقويم المتاح"
    return f"اليوم {WEEK[day.weekday()]}، {day.day} {GREG[day.month-1]} {day.year} م، {lunar}.\n\nالتوقيت المستخدم · {zone}"


def direct_calendar(task, memory):
    if len(task) > 140:
        return None
    text = re.sub(r"[ً-ٟـ]", "", task.strip().lower()).translate(str.maketrans("أإآى","اااي"))
    text = " ".join(re.sub(r"[؟?!،,.؛]", " ", text).split())
    # Match standalone questions only, never a date embedded in another task.
    allowed = set(("كم كام ما هو انهاردة النهاردة انهارده النهارده اليوم تاريخ التاريخ بتاريخ ايه اي احنا في عندنا "
                   "ماهو هجري هجرى هجريا بالهجري الهجري ميلادي ميلاديا بالميلادي الميلادي "
                   "وهجري وميلادي والهجري والميلادي وبالهجري وبالميلادي و يوافق حسب تقويم ام القري "
                   "لو سمحت قولي قل لي ممكن الان دلوقتي محلي بتوقيتي المحلي يوم الان بالتقويم بالتاريخ بالميلادي بالهجرى الهجريه بالهجريه هجريه والميلادي ميلاديه").split())
    words = set(text.split())
    date_intent = words & {"تاريخ","التاريخ","بتاريخ","هجري","الهجري","بالهجري","هجريا","ميلادي","الميلادي","بالميلادي","ميلاديا"}
    if words <= allowed and date_intent and (words & {"اليوم","النهارده","انهارده","انهاردة","النهاردة","الان","دلوقتي"} or text in {"كم التاريخ","ما التاريخ","ما هو التاريخ","التاريخ الهجري","التاريخ الميلادي","كم التاريخ الهجري","ما التاريخ الهجري","ما هو التاريخ الهجري"}):
        return date_text(memory)
    if text in {"الساعة كام","كم الساعة","كم الساعه","الساعة كام دلوقتي","كم الساعة الان","الوقت الان"}:
        now, zone = local_time(memory)
        return f"الساعة {now:%H:%M} بتوقيت {zone}."
    return None
