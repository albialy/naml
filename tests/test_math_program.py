import json

import pytest

from agent_system.simulation.math_program import execute


def run(steps,inputs=None,question="هدف ٢٢٠٠، مدة ٤٣٥ دقيقة، هدر ٧٪"):
    inputs=inputs or [[0,"2200","عبوة"],[0,"435","دقيقة"]]
    return execute(json.dumps(dict(inputs=inputs,steps=steps)),question,["زمن العبوة 3 دقائق"])["calculation"]


def test_rate_and_rounding():
    r=run([["div",1,2],["keep",3],["mul",4,5]],
          [[0,"435","دقيقة"],[1,"3","دقيقة/عبوة"],[0,"7",""]])
    assert r[-1]["unit"]=="عبوة"
    assert r[-1]["value"]=="134.85"
    assert run([["div",1,2],["ceil",3]])[-1]["value"]=="6"


@pytest.mark.parametrize("steps",[
    [["add",1,2]], [["div",1,9]], [["div",1,0]], [["div",True,2]],
    [["eval",1,2]], [["div",1,1]], [["div",1,2],["floor",1]], []
])
def test_bad_program(steps):
    with pytest.raises(ValueError):
        run(steps)


def test_input_integrity():
    for n in ("22","9","2.0","-3","2+2"):
        with pytest.raises(ValueError):
            run([["floor",1]],[[0,n,""]])
    with pytest.raises(ValueError):
        run([["floor",1]],[[0,"7",""]])
    with pytest.raises(ValueError):
        run([["div",1,2]],[[0,"1",""],[0,"0",""]],"1 0")
    with pytest.raises(ValueError):
        execute('{"answer":42}',"",[])
    with pytest.raises(ValueError):
        run([["mul",i,i] for i in range(1,20)],[[0,"2200",""]])
    assert run([["add",1,2]],[[0,"0.1",""],[0,"0.2",""]],"0.1 0.2")[-1]["value"]=="0.3"
