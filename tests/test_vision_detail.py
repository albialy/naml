"""Offline checks for letter color questions with real image bytes."""
import base64
import unittest
from io import BytesIO
from unittest.mock import Mock

from PIL import Image

from agent_system.core.visual_detail import prepare_detail, read_boxes


class VisualDetailTests(unittest.TestCase):
    def setUp(self):
        im = Image.new("RGB", (200, 100), "red")
        im.paste("blue", (100, 0, 200, 100))
        buf = BytesIO()
        im.save(buf, "PNG")
        url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        self.parts = [{"type": "text", "text": "question"}, {"type": "image_url", "image_url": {"url": url}}]
        self.runtime = Mock(remaining_calls=2)
        self.runtime.call.return_value = "[[650,200,900,800]]"

    def test_uses_blue_pixels_from_the_right_hand_box(self):
        parts, hint = prepare_detail("ما لون الحرف الثالث؟", self.parts, self.runtime, None)
        self.assertEqual(parts[:2], self.parts)
        self.assertEqual(self.runtime.call.call_args.args[1], "vision_locate")
        self.assertTrue(hint)
        raw = base64.b64decode(parts[2]["image_url"]["url"].split(",")[1])
        with Image.open(BytesIO(raw)) as crop:
            r, g, b = crop.getpixel((crop.width // 2, crop.height // 2))
        self.assertTrue(b > 220 and r < 30 and g < 30)

    def test_skips_multiple_images_unrelated_questions_and_one_call_budgets(self):
        for question, parts, budget in [
            ("What color is the letter?", [*self.parts, self.parts[1]], 2),
            ("كم كوبًا على الرف؟", self.parts, 2),
            ("ما ألوان الكلمات؟", self.parts, 1),
        ]:
            self.runtime.remaining_calls = budget
            actual, _ = prepare_detail(question, parts, self.runtime, None)
            self.assertEqual(actual, parts)
        self.runtime.call.assert_not_called()

    def test_invalid_locations_keep_original_image(self):
        for reply in ("not JSON", "[[true,0,1,1]]", "[[90,0,20,999]]", "[[0,0,1001,10]]"):
            self.runtime.call.return_value = reply
            parts, _ = prepare_detail("What color is the letter?", self.parts, self.runtime, None)
            self.assertEqual(parts, self.parts)
        self.assertEqual(read_boxes('[[1,2,3,4],[1,2,3,4]]'), [[1,2,3,4]])
