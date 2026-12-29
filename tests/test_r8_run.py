import json
import time

import pytest

from scripts import r8_run
from scripts.r7_checkpoint import digest, latest, parts, publish, write_json
from scripts.r7_run import LENGTHS, REVISION, TASKS, benchmark_sample


def snapshot(path, step, finished):
    path.mkdir(parents=True, exist_ok=True)
    model, optim, meta = [path / name for name in parts(step)]
    model.write_bytes(b"model")
    optim.write_bytes(b"opt")
    write_json(meta, {"step": step, "finished": finished, "tool_markers": "special", "validation": {"0": 1, str(step): 0.7}})
    publish(path, step)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A finished r7 run, and a stand-in for the shell scripts that can be told to break."""
    base, root, r7 = tmp_path / "base", tmp_path / "r8run", tmp_path / "r7run"
    snapshot(r7 / "checkpoints", 100, True)
    source = tmp_path / "source"
    source.write_text("fixture")
    write_json(r7 / "inputs.json", {"revision": "r7sha", "hf": REVISION, **{n: digest(source) for n in r8_run.INPUTS}})
    sample = benchmark_sample(list(range(400)))
    write_json(r7 / "scores.json", {"results": {"r7/MMLU": 0.4}, "samples": {t: sample for t in TASKS}})
    state = {"calls": [], "break": set(), "commits": [], "content": "fixture", "sample": sample}

    def fake(cmd, env, log, deadline, pulse):
        stage = log.stem
        state["calls"].append((stage, env["EXTRA"]))
        if stage == "data_r7":
            (base / "r7").mkdir(parents=True, exist_ok=True)
            for name in r8_run.INPUTS:
                (base / "r7" / f"{name}.jsonl").write_text(state["content"])
        if stage == "train":
            for step, done in ((25, False), (50, False), (75, False), (90, True)):
                snapshot(base / "chatsft_checkpoints/d24-sft-r8", step, done)
                pulse()
                if step == 50 and "train" in state["break"]:
                    raise RuntimeError("crash")
        if stage == "eval":
            work = base / "r8"
            for tag in ("r8", "r7", "r6"):
                write_json(work / f"intent_d24-sft-{tag}.json", [{"mode": m, "intent": True, "valid": True, "correct": m == "normal"} for m in ("normal", "thinking")])
            if "eval" in state["break"]:
                raise RuntimeError("one check failed")
            write_json(work / "probes_d24-sft-r8.json", {"passed": 9, "total": 10})
            write_json(work / "agent_d24-sft-r8.json", {"passed": 50, "total": 100})
            write_json(work / "recall_d24-sft-r8.json", {"results": [{"length": n, "correct": 7, "total": 10} for n in LENGTHS]})
            for task in TASKS:
                write_json(work / f"{task}_d24-sft-r8.json", {task: 0.5, "samples": {task: state["sample"]}})

    monkeypatch.setattr(r8_run, "execute", fake)

    def commit():
        path = root / "status.json"
        state["commits"].append(json.loads(path.read_text()) if path.exists() else {})

    state["run"] = lambda: r8_run.pipeline(root, base, r7, commit, "r8sha", time.time() + 500)
    state["root"], state["r7"] = root, r7
    return state


def test_model_is_saved_before_scoring_and_scores_are_complete(world):
    before = {p: p.read_bytes() for p in world["r7"].rglob("*") if p.is_file()}
    report = world["run"]()
    assert report["missing"] == [] and report["notes"] == []
    assert report["r8"]["MMLU"] == 0.5 and report["r6_r7"] == {"r7/MMLU": 0.4}
    assert report["intent"]["r7"]["thinking"] == {"intent": 1, "valid": 1, "correct": 0, "total": 1}
    first_eval = next(c for c in world["commits"] if c.get("stage") == "eval")
    assert first_eval["trained"]["step"] == 90  # committed together with the finished checkpoint
    assert before == {p: p.read_bytes() for p in world["r7"].rglob("*") if p.is_file()}  # r7 untouched
    kept = sorted(p.name for p in (world["root"] / "checkpoints").glob("model_*"))
    assert kept == [parts(75)[0], parts(90)[0]]


def test_crash_in_training_resumes(world):
    world["break"] = {"train"}
    with pytest.raises(RuntimeError, match="crash"):
        world["run"]()
    assert json.loads((world["root"] / "status.json").read_text())["state"] == "failed"
    world["break"] = set()
    world["run"]()
    assert "--resume-step=50" in world["calls"][-2][1]


def test_failed_scoring_keeps_the_model_and_is_retried(world):
    world["break"] = {"eval"}
    with pytest.raises(RuntimeError):
        world["run"]()
    status = json.loads((world["root"] / "status.json").read_text())
    report = json.loads((world["root"] / "comparison.json").read_text())
    assert status["trained"]["step"] == 90 and latest(world["root"] / "checkpoints")["finished"]
    assert "r8" in report["intent"] and "GSM8K" in report["missing"] and "GSM8K" not in report["r8"]
    world["break"] = set()
    assert world["run"]()["missing"] == []
    assert [stage for stage, _ in world["calls"]].count("train") == 1


def test_refuses_other_data_or_an_unfinished_r7(world):
    world["content"] = "changed"
    with pytest.raises(ValueError, match="differs"):
        world["run"]()
    assert "train" not in [stage for stage, _ in world["calls"]]
    snapshot(world["r7"] / "checkpoints", 125, False)
    with pytest.raises(RuntimeError, match="no finished"):
        world["run"]()


def test_other_questions_are_flagged(world):
    world["sample"] = benchmark_sample([1])
    assert len(world["run"]()["notes"]) == len(TASKS)
