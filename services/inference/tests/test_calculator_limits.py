from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
COPIES = ["services/inference/src/engine/tools.py", "modal/_tools.py", "nanochat/tools.py"]


@pytest.fixture(params=COPIES)
def tools(request):
    """The calculator exists in three places, and all of them need the same limits."""
    name = request.param.replace("/", "_").removesuffix(".py")
    spec = importlib.util.spec_from_file_location(name, ROOT / request.param)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[name]


def calculate(tools, payload):
    invocation = tools.parse_tool_call_payload(payload)
    result = tools.ToolRegistry([tools.CalculatorTool()]).execute(invocation.tool_name, invocation.arguments)
    json.loads(result.to_payload())
    return result


@pytest.mark.parametrize("expression", ["2**5000", "(-8)**0.5", "round(5, -400)", "*".join(["9**300"] * 30), "[" * 3000, "1" * 5000])
def test_out_of_range_input_returns_an_error(tools, expression):
    assert not calculate(tools, expression).success


@pytest.mark.parametrize("expression,value", [
    ("2**10", 1024), ("2**-1", 0.5), ("1.05**2", 1.1025), ("round(3.14159, 2)", 3.14), ("round(2.6)", 3), ("round(1234, -2)", 1200), ("percent(250, 18)", 45),
])
def test_ordinary_input_still_works(tools, expression, value):
    assert calculate(tools, expression).output["value"] == pytest.approx(value)
