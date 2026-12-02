"""Locate word-level details, then inspect enlarged crops of the original image."""
import base64
import json
import re
from io import BytesIO

from PIL import Image, ImageOps

from agent_system.core.vision import MAX_PIXELS


LOCATE = """Locate the words relevant to the current question. Return only a JSON
array of up to eight boxes in reading order. Use one box per complete word,
[left, top, right, bottom], in integer coordinates from 0 to 1000 relative to
the displayed image. Omit targets you cannot locate. Return [] when unsure.
Only locate words; the final inspection will determine their colors."""

INSPECT = """Use the original image for word order. Any second image is a strip
of enlarged crops from that original, in proposed reading order. Verify the
word and letter in each crop. Inspect the stroke rather than adjacent letters
or the surrounding glow. State uncertainty when the stroke color is unclear. """


def needs_detail(question):
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", question.casefold())
    color = re.search(r"لون|ألوان|الوان|\bcolou?rs?\b", text)
    lettering = re.search(r"حرف|حروف|كلم|خط|لافت|نيون|\b(letters?|characters?|words?|text|sign|neon)\b", text)
    return bool(color and lettering)


def read_boxes(reply):
    if not isinstance(reply, str):
        return []
    fenced = re.fullmatch(r"\s*\x60{3}(?:json)?\s*(.*?)\s*\x60{3}\s*", reply, re.S | re.I)
    try:
        boxes = json.loads(fenced.group(1) if fenced else reply)
    except (ValueError, RecursionError):
        return []
    if not isinstance(boxes, list) or len(boxes) > 8:
        return []
    valid = []
    for box in boxes:
        if not isinstance(box, list) or len(box) != 4 or any(type(n) is not int for n in box):
            continue
        left, top, right, bottom = box
        if 0 <= left < right <= 1000 and 0 <= top < bottom <= 1000 and box not in valid:
            valid.append(box)
    return valid


def crop_sheet(url, boxes):
    raw = base64.b64decode(url.split(",", 1)[1], validate=True)
    with Image.open(BytesIO(raw)) as source:
        if source.width * source.height > MAX_PIXELS:
            return None
        image = ImageOps.exif_transpose(source).convert("RGB")
    tiles = []
    width, height = image.size
    for left, top, right, bottom in boxes:
        pad_x = max(2, round(width * (right - left) / 12000))
        pad_y = max(2, round(height * (bottom - top) / 12000))
        bounds = (
            max(0, width * left // 1000 - pad_x),
            max(0, height * top // 1000 - pad_y),
            min(width, (width * right + 999) // 1000 + pad_x),
            min(height, (height * bottom + 999) // 1000 + pad_y),
        )
        tile = image.crop(bounds)
        scale = min(4, 720 / tile.width, 180 / tile.height)
        size = (max(1, round(tile.width * scale)), max(1, round(tile.height * scale)))
        tiles.append(tile.resize(size, Image.Resampling.LANCZOS))
    sheet = Image.new("RGB", (max(t.width for t in tiles), sum(t.height + 8 for t in tiles)), "#333333")
    y = 0
    for tile in tiles:
        sheet.paste(tile, (0, y))
        y += tile.height + 8
    out = BytesIO()
    sheet.save(out, format="JPEG", quality=92, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def prepare_detail(question, parts, runtime, connector):
    if len(parts) != 2 or not needs_detail(question):
        return parts, ""
    if runtime.remaining_calls < 2:
        return parts, INSPECT
    reply = runtime.call(connector, "vision_locate", LOCATE, parts, 0, 768, allow_fallback=False)
    boxes = read_boxes(reply)
    if boxes:
        detail = crop_sheet(parts[1]["image_url"]["url"], boxes)
        if detail:
            return [*parts, {"type": "image_url", "image_url": {"url": detail}}], INSPECT
    return parts, INSPECT
