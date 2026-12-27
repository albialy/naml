import json
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agent_system.api.routes import context_routes as api
from agent_system.core.local_calendar import direct_calendar, local_time
from agent_system.simulation.math_program import ProgramError, parse

TEXT = "تعمل 15 محطة بالتوازي. في المحطة الواحدة تحتاج العبوة إلى 3 دقائق."
Q = "مدة العمل 437 دقيقة. تتوقف 4 محطات فقط لمدة 100 دقيقة لكل محطة. تعمل بقية المحطات طوال مدة العمل. لا تُحتسب العبوات غير المكتملة في نهاية الوردية، ولا يمكن نقل عبوة غير مكتملة من محطة إلى أخرى. ما إجمالي عدد العبوات المكتملة التي يمكن إنتاجها؟"
ORIGINAL = "مدة العمل 435 دقيقة. تتوقف 2 محطة فقط لمدة 120 دقيقة لكل محطة. ما إجمالي إنتاج المحطات من العبوات؟"


def program(net="437", down="100", affected="4", wrong=False):
    inputs = [["time",0,net,"دقيقة"],["loss",0,down,"دقيقة"],["cycle",1,"3","دقيقة/عبوة"],
              ["count",1,"15",""],["affected",0,affected,""]]
    steps = [["net","sub","time","loss"],["partial","div","net","cycle"],
             ["whole","floor","partial"],["out","mul","whole","affected"],
             ["normal","div","time","cycle"],["capacity","floor","normal"],
             ["other","sub","count","affected"],["rest","mul","capacity","other"],["result","add","rest","out"]]
    if wrong:
        steps = [["all","mul","time","count"],["lost","mul","affected","loss"],
                 ["net","sub","all","lost"],["units","div","net","cycle"],["total","floor","units"]]
    return json.dumps(dict(inputs=inputs,steps=steps))


class Database:
    def __init__(self):
        self.data={}
    def get_document(self,key,default=None):
        return self.data.get(key,default)
    def set_document(self,key,value):
        self.data[key]=value
    def mutate_document(self,key,fn,default=None):
        self.data[key]=fn(self.data.get(key,default))
        return self.data[key]


class CoreTen(unittest.TestCase):
    def setUp(self):
        app=FastAPI()
        app.include_router(api.router)
        self.project=None
        self.user=SimpleNamespace(id="user",role=api.UserRole.SUPER_ADMIN)
        app.dependency_overrides[api.scope]=lambda:(self.user.id,self.project)
        app.dependency_overrides[api.get_current_user]=lambda:self.user
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.db=Database()
        self.spend=Mock()
        self.provider=Mock()
        self.provider.last_result={"status_code":200,"usage":{"total_tokens":45}}
        self.make=Mock(return_value=self.provider)
        self.enterContext(patch.multiple(api,get_database=lambda:self.db,connector=self.make,
                                        spend=self.spend,options=lambda uid:["small","large","ultra"]))
        self.enterContext(patch.object(api.verification,"get_database",lambda:self.db))

    def ask(self,*plans,**kw):
        self.provider.complete.side_effect=plans
        body=dict(question=Q,excerpts=[TEXT],confirmed=True,services=["Groq"],arithmetic=True)
        return self.client.post("/context/ask",json={**body,**kw})

    def test_logical_retry(self):
        data=self.ask(program(wrong=True),program(),repair=True).json()
        self.assertEqual(data["calculation"][-1]["value"],"2043")
        self.assertEqual(data["attempts"],2)
        self.assertNotIn("2043",str(self.provider.complete.call_args))
        log=self.client.get("/context/verification").json()
        self.assertEqual(log[0]["execution"]["run"],log[1]["execution"]["run"])
        self.assertEqual(log[1]["state"],"scope_blocked")
        self.assertEqual(log[0]["execution"]["tokens"],45)
        self.assertNotIn(Q,json.dumps(log,ensure_ascii=False))
        self.user.role=api.UserRole.USER
        self.assertNotIn("execution",self.client.get("/context/verification").json()[0])
        self.assertEqual(self.client.get("/context/verification?owner=other").status_code,403)

    def test_no_retry(self):
        self.assertEqual(self.ask(program(wrong=True)).status_code,422)
        self.spend.assert_called_once()

    def test_repeated_wrong(self):
        r=self.ask(program(wrong=True),program(wrong=True),program(),repair=True)
        self.assertEqual(r.status_code,422)
        self.assertNotIn("calculation",r.json())
        self.assertEqual(self.spend.call_count,2)

    def test_ambiguous(self):
        self.assertEqual(self.ask(program(),question=Q+" هدر",repair=True).status_code,422)
        self.make.assert_called_once()

    def test_original_and_reuse(self):
        first=self.ask(program("435","120","2"),question=ORIGINAL,memory=True).json()
        self.assertEqual(first["calculation"][-1]["value"],"2095")
        again=self.ask(question=ORIGINAL.replace("120","60"),memory=True).json()
        self.assertTrue(again["reused"])
        self.assertEqual(again["calculation"][-1]["value"],"2135")
        self.spend.assert_called_once()
        self.project="different"
        self.assertEqual(self.ask(program("435","120","2"),question=ORIGINAL,memory=True).json()["attempts"],1)
        self.assertEqual(self.spend.call_count,2)

    def test_no_stale_answer(self):
        # Pooling accidentally matches a divisible case, then fails on leftovers.
        self.ask(program("435","120","2",True),question=ORIGINAL,memory=True)
        result=self.ask(program("437","120","2"),question=ORIGINAL.replace("435","437"),memory=True).json()
        self.assertFalse(result.get("reused"))
        self.assertEqual(result["calculation"][-1]["value"],"2095")
        self.assertEqual(self.spend.call_count,2)

    def test_fallback(self):
        self.assertTrue(self.ask(RuntimeError(),program(),fallback=True).json()["switched"])
        self.assertEqual([c.args[0] for c in self.make.call_args_list],["small","large"])

    def test_no_fallback_by_default(self):
        self.assertEqual(self.ask(RuntimeError(),program(),repair=True).status_code,502)
        self.make.assert_called_once()

    def test_benchmark(self):
        self.assertEqual(self.ask(program(),benchmark="large").json()["audit"]["route"],"large")
        self.assertEqual(self.ask(program(),benchmark="ultra").status_code,403)
        self.assertEqual(self.ask(program(),benchmark="small",memory=True).status_code,422)
        self.user.role=api.UserRole.USER
        self.assertEqual(self.ask(program(),benchmark="small").status_code,403)
        self.spend.assert_called_once()

    def test_names(self):
        for ref in ("net","future","x.y"):
            data=json.loads(program())
            data["steps"][0][2]=ref
            with self.assertRaises(ProgramError):
                parse(json.dumps(data))

    def test_variations(self):
        for net in range(430,440):
            for down in range(95,105):
                affected = 1 + (net + down) % 15
                question = Q.replace("437",str(net)).replace("100",str(down)).replace(" 4 محطات"," "+str(affected)+" محطات")
                raw = program(str(net),str(down),str(affected))
                result = api.math_program.execute(raw,question,[TEXT])
                expected = sum((net - (down if k < affected else 0)) // 3 for k in range(15))
                self.assertEqual(result["calculation"][-1]["value"],str(expected))

    def test_generic(self):
        raw=json.dumps(dict(inputs=[["items",1,"12","كتاب"],["sold",0,"5","كتاب"]],steps=[["left","sub","items","sold"]]))
        r=self.ask(raw,question="بيع 5 كتب. كم بقي؟",excerpts=["لدينا 12 كتابا"],memory=True).json()
        self.assertEqual(r["calculation"][-1]["value"],"7")
        self.assertEqual(r["verification"]["state"],"arithmetic_only")
        self.assertNotIn("memorySaved",r)


class Dates(unittest.TestCase):
    def mem(self,zone,stamp="2026-12-26T21:01:00+00:00"):
        return SimpleNamespace(created_at=stamp,execution={"timezone":zone})
    def test_local_midnight(self):
        q="تاريخ اليوم هجري"
        self.assertIn("18 رجب",direct_calendar(q,self.mem("Asia/Riyadh")))
        self.assertIn("17 رجب",direct_calendar(q,self.mem("America/New_York")))
        self.assertIn("17 رجب",direct_calendar(q,self.mem("Asia/Riyadh","2026-12-26T20:59:59+00:00")))
    def test_offset(self):
        m=self.mem("invalid")
        m.execution["offset"]=345
        self.assertIn("02:46",direct_calendar("الساعة كام",m))
        self.assertIsNone(direct_calendar("اكتب مقالا عن تاريخ اليوم",m))
    def test_summer(self):
        self.assertEqual(local_time(self.mem("America/New_York","2026-07-01T04:10:00+00:00"))[0].hour,0)
    def test_repeat(self):
        q = "تاريخ اليوم هجري"
        for zone in ("Asia/Tokyo","Europe/Berlin","Asia/Riyadh","America/New_York"):
            self.assertEqual(direct_calendar(q,self.mem(zone,"2026-12-27T06:09:00+00:00")),
                             direct_calendar(q,self.mem(zone,"2026-12-27T06:11:00+00:00")))

    def test_director(self):
        from agent_system.core.director import Director
        from agent_system.core.memory import SharedMemory
        mem=SharedMemory("تاريخ اليوم هجري")
        mem.execution["timezone"]="Asia/Riyadh"
        mem.created_at="2026-12-27T06:09:00+00:00"
        director=Director.__new__(Director)
        director.settings_override={}
        with patch.object(mem,"save_to_file"),patch.object(director,"choose_strategy") as route:
            director.run(mem.task_original,mem)
            route.assert_not_called()
            self.assertIn("18 رجب",mem.final_synthesis)
            self.assertEqual(mem.execution["model_calls"],0)
