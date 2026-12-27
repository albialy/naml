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
    if not re.search(STATION,text) or re.search(r"استراحة|ساع|هدر|%|اضاف|ورديات|بالتتابع|بالتوالي",text):
        raise ScopeError(MESSAGE)

    def only(patterns):
        nums = {Fraction(n) for p in patterns for n in re.findall(p,text)}
        if len(nums)!=1:
            raise ScopeError(MESSAGE)
        return nums.pop()

    total=only([r"(?:تعمل|عدد المحطات|اجمالي المحطات|لدينا|يوجد|يضم المصنع)\s*[:=]?\s*"+NUMBER+r"(?:\s*"+STATION+r"|(?=\s*[.،\n]|$))",
                NUMBER+r"\s*"+STATION+r"\s*(?:تعمل )?بالتوازي"])
    net=only([r"(?:مدة العمل|وقت العمل|العمل الفعلي|الوردية|دقائق العمل)(?: الفعلي)?\s*[:=]?\s*"+NUMBER+MIN])
    cycle=only([r"(?:تحتاج العبوة|لكل عبوة|زمن العبوة|زمن التعبئة|زمن الوحدة|لكل وحدة)[^0-9.\n]{0,45}"+NUMBER+MIN,
                NUMBER+MIN+r"\s*لكل (?:عبوة|وحدة)"])
    affected=only([r"(?:تتعطل|تعطل|تتوقف|توقف|توقفت|تعطلت)\s*"+NUMBER+r"\s*"+STATION,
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
