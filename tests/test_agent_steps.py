"""Tests for the multi-step tool data (gen_agent_steps) and its scoring (eval_agent)."""

import pytest

from nanochat.tools import CalculatorTool
from nanochat.tokenizer import RustBPETokenizer
from scripts import eval_agent, gen_agent_steps as gen, mix_r7_data as mix
from scripts.gen_joint_think_tool import HELD_OUT, normalize_question


@pytest.fixture(scope="module")
def tasks():
    seen = set()
    return gen.build(20, 45, seen, held_out=True), gen.build(400, 43, seen)


def test_rows_fit_the_mixer_and_only_the_models_words_are_learned(tasks):
    tok = RustBPETokenizer.train_from_iterator(iter(["one two three 123 <think> </think> { } : , "] * 50), 300)
    for i, task in enumerate(tasks[1]):
        row = mix.normalize_row(task.row(think=i % 3 != 0))
        assert len(task.tools) in (2, 3)
        if i < 200:
            ids, mask = tok.render_conversation({"messages": row})
            learned = tok.decode([t for t, m in zip(ids, mask) if m])
            assert learned.count("<|python_start|>") == len(task.tools)
            assert "<|output_start|>" not in learned and '"results"' not in learned


def test_values_come_from_the_calculator_and_each_step_uses_the_last_one(tasks):
    for task in tasks[1]:
        parts = task.parts
        for i, part in enumerate(parts):
            if part["type"] == "tool_call" and part["tool_name"] == "calculator":
                assert CalculatorTool().run(part["arguments"]).output == parts[i + 1]["output"]


def test_eval_questions_places_and_wordings_are_not_in_training(tasks):
    held, train = tasks
    questions = [normalize_question(t.question) for t in held + train]
    assert len(questions) == len(set(questions)) and not HELD_OUT & set(questions)
    trained = " ".join(t.question for t in train)
    assert not any(name in trained for name in gen.EVAL_COMPANIES)
    assert not any(f" {name} " in trained for name in gen.EVAL_CITIES)


class Replay:
    """An engine that carries out a task's own steps against the simulated tools."""

    def __init__(self, task, tools, answer=None):
        self.task, self.tools, self.answer = task, tools, answer

    def generate_batch(self, prompt, **kwargs):
        text = "<think>plan</think>"
        for part in self.task.parts:
            if part["type"] == "tool_call":
                call = mix.serialize_tool_call(part["tool_name"], part["arguments"])
                result = self.tools.execute(part["tool_name"], part["arguments"])
                assert result.output == next(p for p in self.task.parts[self.task.parts.index(part):] if p["type"] == "tool_result")["output"]
                text += f"<|python_start|>{call}<|python_end|><|output_start|>{result.to_payload()}<|output_end|>"
        return [list(prompt) + [text + (self.answer or self.task.parts[-1]["text"])]], None


class Joined:
    render_for_completion = staticmethod(lambda conversation: ["prompt"])
    decode = staticmethod("".join)


def replay(task, answer=None):
    return eval_agent.evaluate([task.eval_item()], Joined, lambda tools: Replay(task, tools, answer), show=0)[0]


def test_the_reference_steps_score_full_marks_in_the_simulated_world(tasks):
    for task in tasks[0]:
        assert replay(task) == {"kind": task.kind, "answer": True, "tools": True, "several steps": True, "finished": True}


def test_wrong_answers_score_zero(tasks):
    for task in tasks[0]:
        assert not replay(task, "It is about 123456789.")["answer"]
        if task.order:
            first, second = task.order
            swapped = task.parts[-1]["text"].replace(first, "@").replace(second, first).replace("@", second)
            assert not replay(task, swapped)["answer"]
