"""Exercise the HTTP route with simulated provider replies. No credentials or network."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock, ANY
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from agent_system.api.routes import context_routes as api

QUESTION = "مدة العمل 435 دقيقة. تتوقف 2 محطة فقط لمدة 120 دقيقة لكل محطة. ما إجمالي إنتاج المحطات من العبوات؟"
TEXT = "تعمل 15 محطة بالتوازي. في المحطة الواحدة تحتاج العبوة إلى 3 دقائق."
INPUTS = [[0,"435","دقيقة"],[0,"120","دقيقة"],[1,"3","دقيقة/عبوة"],[1,"15",""],[0,"2",""]]
STEPS = [["sub",1,2],["div",6,3],["mul",7,5],["div",1,3],["sub",4,5],["mul",9,10],["add",8,11]]
GOOD = json.dumps(dict(inputs=INPUTS, steps=STEPS))
BAD = json.dumps(dict(inputs=INPUTS[:-1], steps=[["sub",1,2],["div",5,3],["mul",6,4]]))


class StrictTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(api.router)
        app.dependency_overrides[api.scope] = lambda: ("tester", None)
        app.dependency_overrides[api.get_current_user] = lambda: SimpleNamespace(id="tester")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        db = Mock()
        db.get_document.return_value = {}
        self.provider = Mock()
        self.provider.last_result = {"status_code":200}
        self.make = Mock(return_value=self.provider)
        self.spend = Mock()
        self.log = Mock()
        self.enterContext(patch.multiple(api, connector=self.make, spend=self.spend,
                          get_database=lambda:db, options=lambda uid:["small"], record=Mock()))
        self.enterContext(patch.object(api.verification, "record", self.log))

    def ask(self, *replies, **changes):
        self.provider.complete.side_effect = replies
        body = dict(arithmetic=True, confirmed=True, question=QUESTION, excerpts=[TEXT], services=["Groq"])
        return self.client.post("/context/ask", json={**body, **changes})

    def test_original(self):
        data = self.ask(GOOD).json()
        self.assertEqual(data["calculation"][-1]["value"],"2095")
        self.assertEqual(data["verification"]["state"], "scope_checked")
        self.assertEqual(data["verification"]["affected"],2)

    def test_wrong_scope(self):
        r = self.ask(BAD, repair=True)
        self.assertEqual(r.status_code,422)
        self.assertNotIn("1575",r.text)
        self.make.assert_called_once()

    def test_no_consent(self):
        self.assertEqual(self.ask(GOOD,confirmed=False,repair=True).status_code,403)
        self.make.assert_not_called()

    def test_no_implicit_retry(self):
        self.assertEqual(self.ask("secret-response").status_code,502)
        self.make.assert_called_once()
        self.log.assert_called_once_with("tester","strict","json_error", shape=None, execution=ANY)

    def test_empty_plan_repair(self):
        r = self.ask("{}", GOOD, repair=True)
        self.assertEqual(r.json()["attempts"], 2)
        self.assertEqual(r.json()["verification"]["state"], "scope_checked")
        self.assertEqual(r.json()["calculation"][-1]["value"], "2095")
        self.assertEqual(self.spend.call_count, 2)
        args = self.provider.complete.call_args.args
        self.assertEqual(json.loads(args[1])["number_index"], {"0":["435","2","120"],"1":["15","3"]})
        self.assertNotIn("2095", args[0] + args[1])
        self.assertEqual([c.args[2] for c in self.log.call_args_list], ["no_plan", "scope_checked"])

    def test_empty_plan_opt_out(self):
        self.assertEqual(self.ask("{}", GOOD).status_code, 502)
        self.make.assert_called_once()

    def test_empty_twice(self):
        r = self.ask("{}", "{}", GOOD, repair=True)
        self.assertIn("بعد محاولة التصحيح", r.json()["detail"])
        self.assertEqual(self.make.call_count, 2)
        self.assertNotIn("calculation", r.json())

    def test_missing_on_retry(self):
        r = self.ask("{}", '{"reason":"missing"}', repair=True, question="كم الإنتاج؟")
        self.assertEqual(r.status_code, 422)
        self.assertIn("معطيات", r.json()["detail"])
        self.assertNotIn("calculation", r.json())

    def test_untrusted_reason(self):
        r = self.ask("{}", '{"reason":"secret-response"}', repair=True)
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("secret-response", r.text)

    def test_bad_plan_after_retry(self):
        r = self.ask("{}", BAD, repair=True)
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("calculation", r.json())
        self.log.assert_called_with("tester","strict","scope_blocked", shape=None, execution=ANY)

    @staticmethod
    def with_units(down="دقيقة", cycle="دقيقة/عبوة"):
        plan = json.loads(GOOD)
        plan["inputs"][1][2] = down
        plan["inputs"][2][2] = cycle
        return json.dumps(plan)

    def test_rate_spellings(self):
        for cycle in ("دقيقة / عبوة", "دقائق لكل عبوة", "دقيقة لكل عبوة", "دقائق/عبوات"):
            with self.subTest(cycle=cycle):
                r = self.ask(self.with_units("دقائق", cycle), repair=True)
                self.assertEqual(r.json()["attempts"], 1)
                self.assertEqual(r.json()["calculation"][-1]["value"], "2095")
                self.assertEqual(r.json()["verification"]["state"], "scope_checked")

    def test_mixed_scale(self):
        r = self.ask(self.with_units("ساعة"))
        self.assertEqual(r.status_code, 502)
        self.assertIn("خطوة الطرح رقم 1", r.json()["detail"])
        self.assertIn("ساعة", r.json()["detail"])
        self.assertIn("دقيقة", r.json()["detail"])
        self.make.assert_called_once()

    def test_unit_repair_info(self):
        r = self.ask(self.with_units("ساعة"), GOOD, repair=True)
        self.assertEqual(r.json()["attempts"], 2)
        self.assertIn("Step 1 (sub)", self.provider.complete.call_args.args[0])
        self.assertEqual(r.json()["verification"]["state"], "scope_checked")

    def test_malformed_rate(self):
        r = self.ask(self.with_units(cycle="دقيقة//عبوة"))
        self.assertEqual(r.status_code, 502)
        self.assertIn("المدخل رقم 3", r.json()["detail"])

    def test_unit_retry_limit(self):
        bad = self.with_units("ساعة")
        r = self.ask(bad, bad, GOOD, repair=True)
        self.assertIn("بعد محاولة التصحيح", r.json()["detail"])
        self.assertNotIn("calculation", r.json())
        self.assertEqual(self.make.call_count, 2)

    def test_reversed_rate(self):
        r = self.ask(self.with_units(cycle="عبوة/دقيقة"))
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("calculation", r.json())

    def test_untrusted_units(self):
        r = self.ask(self.with_units("private"), self.with_units("private"), repair=True)
        self.assertNotIn("private", r.text)
        self.assertNotIn("private", str(self.provider.complete.call_args))

    def test_repair(self):
        r = self.ask("secret-response",GOOD,repair=True)
        self.assertEqual(r.json()["attempts"],2)
        self.assertEqual(r.json()["calculation"][-1]["value"],"2095")
        self.assertEqual(self.spend.call_count,2)
        self.assertEqual(self.make.call_args_list[0],self.make.call_args_list[1])
        self.assertNotIn("secret-response",str(self.provider.complete.call_args))
        self.assertNotIn(QUESTION,str(self.log.call_args_list))

    def test_bounded(self):
        r = self.ask("broken","broken",GOOD,repair=True)
        self.assertEqual(r.status_code,502)
        self.assertEqual(self.make.call_count,2)
        self.assertNotIn("broken",r.text)

    def test_quota(self):
        self.spend.side_effect = [None,HTTPException(429,"quota")]
        self.assertEqual(self.ask("broken",GOOD,repair=True).status_code,429)
        self.make.assert_called_once()

    def test_provider(self):
        self.provider.last_result={"status_code":429}
        self.assertEqual(self.ask(GOOD,repair=True).status_code,502)
        self.log.assert_called_once_with("tester","strict","provider_limit", shape=None, execution=ANY)
        self.make.assert_called_once()

    def test_truncated(self):
        self.provider.last_result={"status_code":200,"finish_reason":"length"}
        self.assertEqual(self.ask(GOOD).status_code,502)
        self.log.assert_called_once_with("tester","strict","reply_cut", shape=None, execution=ANY)

    def test_other_domain(self):
        raw=json.dumps(dict(inputs=[[1,"12","كتاب"],[0,"8","كتاب"]],steps=[["add",1,2]]))
        r=self.ask(raw,question="أضف 8 كتب",excerpts=["المتاح 12 كتابا"])
        self.assertEqual(r.json()["calculation"][-1]["value"],"20")
        self.assertEqual(r.json()["verification"]["state"],"arithmetic_only")

    def test_diagnostics(self):
        for raw,code in [("{}", "no_plan"),('{"answer":2095}',"schema_error"),
                         (GOOD.replace('"435"','"434"'),"source_error"),
                         (GOOD.replace('"sub"','"eval"'),"step_error"),
                         (json.dumps(dict(inputs=INPUTS,steps=[["add",1,4]])),"unit_error"),
                         (json.dumps(dict(inputs=INPUTS,steps=[["sub",1,2]])),"unused_steps")]:
            with self.subTest(code=code):
                self.assertEqual(self.ask(raw).status_code,502)
                self.log.assert_called_with("tester","strict",code, shape=None, execution=ANY)

if __name__=="__main__":
    unittest.main()
