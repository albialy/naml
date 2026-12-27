import unittest
import test_core10 as base
from agent_system.simulation import experience, scope_check, math_program

Q = "خلال وردية مدتها 435 دقيقة عمل فعلية، تعطلت 2 من المحطات لمدة 60 دقيقة لكل منهما، واستمرت باقي المحطات في العمل دون توقف. كم عبوة أنتجت جميع المحطات خلال الوردية؟"


class ProductionMemory(unittest.TestCase):
    setUp = base.CoreTen.setUp
    ask = base.CoreTen.ask

    def seed(self):
        self.assertTrue(self.ask(base.program("435","120","2"), question=base.ORIGINAL, memory=True).json()["memorySaved"])

    def test_original_rephrased(self):
        self.seed()
        result = self.ask(question=Q, memory=True).json()
        self.assertTrue(result["reused"])
        self.assertEqual(result["calculation"][-1]["value"], "2135")
        self.assertEqual(result["attempts"], 0)
        self.spend.assert_called_once()
        self.provider.complete.assert_called_once()

    def test_without_memory(self):
        result = self.ask(base.program("435","60","2"), question=Q).json()
        self.assertEqual(result["verification"]["state"], "scope_checked")
        self.assertEqual(result["calculation"][-1]["value"], "2135")

    def test_reordered(self):
        self.seed()
        question = "توقفت ٤ محطات لمدة ١٠٠ دقيقة لكل محطة، ومدة الوردية ٤٣٧ دقيقة. ما إجمالي عدد العبوات المنتجة؟"
        result = self.ask(question=question, memory=True).json()
        self.assertTrue(result["reused"])
        self.assertEqual(result["calculation"][-1]["value"], str(11*145 + 4*112))

    def test_unknown_constraints(self):
        self.seed()
        self.assertIsNotNone(experience.replay(self.db,base.api.key(("user",None),"templates-v1"),[Q,base.TEXT]))
        for other in (Q+" مع هدر 7%", Q.replace("أنتجت","خسرت"), Q.replace("لكل منهما","بينهما"),
                      Q.replace("435","50"), Q.replace("2 من","20 من")):
            self.assertIsNone(experience.replay(self.db,base.api.key(("user",None),"templates-v1"),[other,base.TEXT]))
        with self.assertRaises(scope_check.ScopeError):
            math_program.execute(base.program("435","60","2"),Q.replace("لكل منهما","بينهما"),[base.TEXT])

    def test_project_isolation(self):
        self.seed()
        self.project="other"
        self.assertEqual(self.ask(base.program("435","60","2"),question=Q,memory=True).json()["attempts"],1)

    def test_saved_trace_order(self):
        import json
        plan = json.dumps(dict(inputs=[[0,"435","دقيقة"],[0,"120","دقيقة"],[0,"2",""],[1,"15",""],[1,"3","دقيقة/عبوة"]],
            steps=[["sub",4,3],["sub",1,2],["div",1,5],["floor",8],["mul",9,6],["div",7,5],["floor",11],["mul",12,3],["add",10,13]]))
        self.ask(plan,question=base.ORIGINAL,memory=True)
        for down in (60,90,101,120,435):
            result=self.ask(question=Q.replace("60",str(down)),memory=True).json()
            self.assertTrue(result["reused"])
            self.assertEqual(result["calculation"][-1]["value"],str(13*145+2*((435-down)//3)))
        self.provider.complete.assert_called_once()
