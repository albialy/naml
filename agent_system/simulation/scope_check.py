"""A conservative, independent check for parallel stations with one outage group."""
import re
import unicodedata
from fractions import Fraction

TRANSLATE = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٪أإآ","0123456789.%ااا")
OUTAGE = re.compile(r"تعطل|عطل|تتوقف|توقف[توا]?|متوقف|outage|downtime|breakdown",re.I)
STATION = r"(?:محطات|محطة|محطه)"
NUMBER = r"([0-9]{1,9}(?:\.[0-9]{1,6})?)"
MIN = r"\s*(?:دقيقة|دقائق)"
MESSAGE = "تعذّر تأكيد نطاق العطل. حدّد إجمالي المحطات والدقائق الفعلية وزمن الوحدة وعدد المحطات المتأثرة ومدة عطل كل منها. أو استخدم حاسبة المحطات المتوازية."


class ScopeError(ValueError):
    pass


class ResultMismatch(ScopeError):
    """Only a well-defined, independently checked numerical mismatch is repairable."""


def normalize(text):
    return re.sub("[ً-ٟـ]", "", unicodedata.normalize("NFKC", text).translate(TRANSLATE))


def verify(sources, inputs, result, unit):
    text = "\n".join(map(normalize,sources))
    if not OUTAGE.search(re.sub(r"(?:دون|بلا|بدون) (?:توقف|عطل|اعطال|تعطل)", "", text)):
        return {"state":"arithmetic_only"}
    if not re.search(STATION,text) or re.search(r"استراحة|ساع|هدر|%|اضاف|ورديات|بالتناوب|بالتتابع|بينهما|بينها|مجتمعة|مدة اجمالية|بالتوالي",text):
        raise ScopeError(MESSAGE)

    def only(patterns):
        nums = {Fraction(n) for p in patterns for n in re.findall(p,text)}
        if len(nums)!=1:
            raise ScopeError(MESSAGE)
        return nums.pop()

    total=only([r"(?:تعمل|عدد المحطات|اجمالي المحطات|لدينا|يوجد|يضم المصنع)\s*[:=]?\s*"+NUMBER+r"(?:\s*"+STATION+r"|(?=\s*[.،\n]|$))",
                NUMBER+r"\s*"+STATION+r"\s*(?:تعمل )?بالتوازي"])
    net=only([r"(?:مدة العمل|وقت العمل|العمل الفعلي|الوردية|الوردية مدتها|وردية مدتها|مدة الوردية|دقائق العمل)(?: الفعلي)?\s*[:=]?\s*"+NUMBER+MIN])
    cycle=only([r"(?:تحتاج العبوة|لكل عبوة|زمن العبوة|زمن التعبئة|زمن الوحدة|لكل وحدة)[^0-9.\n]{0,45}"+NUMBER+MIN,
                NUMBER+MIN+r"\s*لكل (?:عبوة|وحدة)"])
    affected=only([r"(?:تتعطل|تعطل|تتوقف|توقف|توقفت|تعطلت)\s*"+NUMBER+r"\s*(?:من )?(?:ال)?"+STATION,
                   NUMBER+r"\s*"+STATION+r"\s*(?:فقط )?(?:تتعطل|تتوقف|متوقفة|متعطلة)"])
    down=only([r"(?:لمدة|مدة العطل|زمن التعطل|مدة التوقف)\s*[:=]?\s*"+NUMBER+MIN])
    if (total.denominator!=1 or affected.denominator!=1 or not 0<affected<=total
            or not 0<down<=net or cycle<=0 or unit not in ({"عبوة":1},{"وحدة":1})):
        raise ScopeError(MESSAGE)
    # Check both the source data and the plan. Do not silently ignore a second constraint.
    required={total,net,cycle,affected,down}
    if required!={Fraction(normalize(row[1])) for row in inputs} or required!={Fraction(n) for n in re.findall(NUMBER,text)}:
        raise ScopeError(MESSAGE)
    regular=net//cycle
    loss=regular-(net-down)//cycle
    expected=total*regular-affected*loss
    if expected!=result:
        raise ResultMismatch("لم تطابق نتيجة البرنامج حساب المحطات السليمة والمتعطلة. أُوقفت النتيجة. راجع نطاق العطل وزمن الوحدة.")
    return {"state":"scope_checked","stations":int(total),"affected":int(affected),
            "net":str(net),"down":str(down),"cycle":str(cycle)}


def production_slots(sources):
    """Recognize only a complete single-group production question and station excerpt.
    Return current values by role. Unknown text/extra constraints require a new plan.
    """
    if len(sources) != 2:
        return None
    q, excerpt = [re.sub(r"\s+", " ", normalize(t)).strip() for t in sources]
    station = re.fullmatch(
        r"تعمل (\d+) محط(?:ة|ات) بالتوازي[.،] في المحطة الواحدة تحتاج العبوة الى (\d+(?:\.\d+)?) (?:دقائق|دقيقة)\.?",
        excerpt)
    if not station:
        return None
    net = (r"(?:خلال |في )?(?:مدة العمل|وقت العمل|مدة الوردية|(?:ال)?وردية مدتها|العمل الفعلي)"
           r" (\d+) دقيقة(?: عمل فعلية| فعلية)?")
    outage = (r"(?:تعطلت|توقفت|تتوقف|تتعطل) (\d+) (?:من المحطات|محطة|محطات)"
              r"(?: فقط)? لمدة (\d+) دقيقة (?:لكل منهما|لكل منها|لكل محطة)")
    sep = r"[.،,] (?:و)?"
    tail = (r"(?:" + sep + r"(?:استمرت باقي المحطات في العمل دون توقف|تعمل بقية المحطات طوال مدة العمل))?"
            r"[.،,] (?:كم عبوة انتجت جميع المحطات خلال الوردية|ما اجمالي انتاج المحطات من العبوات"
            r"|كم عبوة انتجت المحطات|ما اجمالي عدد العبوات المنتجة|ما اجمالي الانتاج بالعبوات)[؟?]?")
    forward = re.fullmatch(net + sep + outage + tail, q)
    if forward:
        minutes, affected, down = forward.groups()
    else:
        reverse = re.fullmatch(outage + sep + net + tail, q)
        if not reverse:
            return None
        affected, down, minutes = reverse.groups()
    return minutes, down, affected, *station.groups()
