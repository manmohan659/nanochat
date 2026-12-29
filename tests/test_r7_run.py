import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from scripts.r7_checkpoint import latest, parts, publish, write_json
from scripts.r7_run import benchmark_sample, check_sample, claim_attempt, comparison, execute, pipeline, LENGTHS


def snapshot(path, step, finished=False):
    path.mkdir(exist_ok=True)
    model, optim, meta = [path / name for name in parts(step)]
    model.write_bytes(b"model")
    optim.write_bytes(b"opt")
    write_json(meta, {"step": step, "finished": finished, "tool_markers": "special",
                      "validation": {"0": 1, str(step): 0.7}})
    publish(path, step)


def test_damaged_and_unpublished(tmp_path):
    for step in [25, 50]:
        snapshot(tmp_path, step)
    (tmp_path / parts(50)[1]).write_bytes(b"bad")
    (tmp_path / parts(75)[0]).write_bytes(b"partial")
    assert latest(tmp_path)["step"] == 25
    (tmp_path / parts(25)[0]).unlink()
    with pytest.raises(RuntimeError):
        latest(tmp_path)


def test_overlapping_attempts_blocked_across_revisions():
    class Claims(dict):
        def put(self, key, value, *, skip_if_exists):
            assert skip_if_exists
            if key in self:
                return False
            self[key] = value
            return True

    claims = Claims()
    deadline = claim_attempt(claims, "abc", 1, 599)
    with pytest.raises(SystemExit, match="Already submitted"):
        claim_attempt(claims, "abc", 1, 600)
    with pytest.raises(SystemExit, match="reserved"):
        claim_attempt(claims, "other", 1, 600)
    with pytest.raises(SystemExit, match="Previous attempt"):
        claim_attempt(claims, "abc", 2, deadline + 599)
    assert claim_attempt(claims, "abc", 2, deadline + 601) > deadline


def test_budget_terminates_child(tmp_path):
    with pytest.raises(TimeoutError):
        execute([sys.executable, "-c", "import time; time.sleep(60)"], os.environ,
                tmp_path / "log", time.time()+0.2, lambda: None)


def test_recovery_and_comparison(tmp_path, monkeypatch):
    base, root = tmp_path / "base", tmp_path / "run"
    calls = []
    def fake(cmd, env, log, deadline, pulse):
        stage = log.stem
        calls.append(stage)
        if stage == "data":
            (base / "r7").mkdir(exist_ok=True)
            for name in ("r7_joint_train", "r7_joint_val", "agent_eval"):
                (base / "r7" / (name+".jsonl")).write_text("fixture")
            return
        if stage == "train":
            snapshot(root / "checkpoints", 25, True)
            return
        version, task = stage.split("-", 1)
        if stage == "r7-agent" and calls.count(stage) == 1:
            raise RuntimeError("interrupted")
        if task == "recall":
            values = {"results": [{"length": n, "total": 10, "correct": 5 if version=="r6" else 9} for n in LENGTHS]}
        elif task in ("probes", "agent"):
            values = {"passed": 10, "total": 10 if task == "probes" else 100}
        else:
            values = {task: 0.5, "samples": {task: benchmark_sample(list(range(400)))}}
        write_json(Path(env["R7_METRICS"]), values)
    monkeypatch.setattr("scripts.r7_run.execute", fake)
    def run():
        return pipeline(root, base, lambda: None, "abc", time.time()+500, 1)
    with pytest.raises(RuntimeError):
        run()
    assert json.loads((root / "status.json").read_text())["state"] == "failed"
    report = run()
    assert calls.count("train") == calls.count("r6-agent") == 1
    assert report["decision"] == "pending" and report["checks"]["external_33"] is None
    assert report["pairs"]["recall_8000"]["delta"] == 4
    # A preemption can land between persisting the final score and writing the report.
    (root / "comparison.json").unlink()
    run()
    assert json.loads((root / "comparison.json").read_text()) == report
    assert calls.count("r7-GSM8K") == 1
    assert report["samples"]["GSM8K"]["count"] == 400
    assert comparison(latest(root / "checkpoints"), {"r6/MMLU": 0.7, "r7/MMLU": 0.6})["decision"] == "failed"


def test_refuses_mismatched_benchmark_samples():
    samples = {}
    check_sample(samples, "ARC-Easy", benchmark_sample(list(range(400))))
    with pytest.raises(ValueError, match="Different evaluation samples"):
        check_sample(samples, "ARC-Easy", benchmark_sample(list(reversed(range(400)))))
    with pytest.raises(ValueError, match="400"):
        check_sample(samples, "MMLU", benchmark_sample([1]))


def test_pruning_keeps_last_valid_generation(tmp_path, monkeypatch):
    base, root = tmp_path / "base", tmp_path / "run"
    ckpt = root / "checkpoints"
    root.mkdir()
    for step in (25, 50, 75):
        snapshot(ckpt, step)
        if step > 25:
            (ckpt / parts(step)[0]).unlink()
    (ckpt / "ready_bad.json").write_text("{")

    def fake(cmd, env, log, deadline, pulse):
        pulse()
        if log.stem == "data":
            (base / "r7").mkdir()
            for name in ("r7_joint_train", "r7_joint_val", "agent_eval"):
                (base / "r7" / (name+".jsonl")).write_text("fixture")
            return
        assert "--resume-step=25" in env["EXTRA"]
        snapshot(ckpt, 50)
        pulse()
        assert (ckpt / parts(25)[0]).exists()
        snapshot(ckpt, 75)
        pulse()
        assert not (ckpt / parts(25)[0]).exists()
        assert (ckpt / parts(50)[0]).exists()
        raise RuntimeError("test stop")
    monkeypatch.setattr("scripts.r7_run.execute", fake)
    with pytest.raises(RuntimeError, match="test stop"):
        pipeline(root, base, lambda: None, "abc", time.time()+500, 1)


@pytest.mark.slow
def test_real_cpu_resume(tmp_path):
    import torch
    from nanochat.gpt import GPT, GPTConfig
    from nanochat.tokenizer import RustBPETokenizer
    from nanochat.checkpoint_manager import save_checkpoint

    tok = RustBPETokenizer.train_from_iterator(iter(["a small example of training 0123456789"] * 60), 280)
    tokenizer = tmp_path / "tokenizer"
    tokenizer.mkdir()
    tok.save(str(tokenizer))
    torch.save(torch.ones(tok.get_vocab_size(), dtype=torch.int32), tokenizer / "token_bytes.pt")
    config = GPTConfig(sequence_len=64, n_layer=2, n_head=2, n_kv_head=2, n_embd=32, vocab_size=tok.get_vocab_size())
    model = GPT(config)
    model.init_weights()
    save_checkpoint(tmp_path / "base_checkpoints/init", 1, model.state_dict(), None, {"model_config": asdict(config)})
    data = tmp_path / "data.jsonl"
    data.write_text("".join(json.dumps([{"role":"user","content":str(i)}, {"role":"assistant","content":"example"}])+"\n" for i in range(60)))
    cmd = [sys.executable, "-m", "scripts.chat_sft", "--model-tag=init", "--model-step=1", "--output-tag=tiny",
           "--load-optimizer=0", "--save-every=2", "--eval-every=2", "--eval-tokens=64", "--chatcore-every=-1",
           "--max-seq-len=64", "--total-batch-size=128", "--device-batch-size=1", "--device-type=cpu",
           "--smoltalk-rows=0", "--identity-epochs=0", "--spelling-epochs=0", "--mmlu-epochs=0", "--gsm8k-epochs=0",
           "--builtin-val=0", "--tool-markers=special", f"--extra-train-jsonl={data}", f"--extra-val-jsonl={data}"]
    env = dict(os.environ, NANOCHAT_BASE_DIR=str(tmp_path), TORCH_COMPILE_DISABLE="1", OMP_NUM_THREADS="1")
    subprocess.run(cmd, check=True, env=env)
    root = tmp_path / "chatsft_checkpoints/tiny"
    final = latest(root)
    assert final["finished"] and final["step"] > 2
    weights = root / parts(final["step"])[0]
    expected = torch.load(weights)
    weights.unlink()
    subprocess.run(cmd + ["--resume-step=2"], check=True, env=env)
    assert latest(root)["validation"] == final["validation"]
    for key, tensor in torch.load(weights).items():
        assert torch.equal(tensor, expected[key])


def test_generative_progress_resumes_at_last_recorded_item(tmp_path):
    from types import SimpleNamespace
    from scripts.chat_eval import run_generative_eval

    class Task:
        def __len__(self):
            return 13

        def __getitem__(self, index):
            return index

        def evaluate(self, conversation, completion):
            return conversation % 2 == 0

    progress = tmp_path / "progress.json"
    rows = list(range(13))
    sample = benchmark_sample(rows)
    write_json(progress, {"passed": 5, "total": 10, "sample": sample})
    seen = []

    def generate(tokens, **kwargs):
        seen.append(tokens[0])
        return [tokens + [1]], []

    model = SimpleNamespace(get_device=lambda: "cpu")
    engine = SimpleNamespace(generate_batch=generate)
    tokenizer = SimpleNamespace(render_for_completion=lambda x: [x], decode=lambda x: "ok")
    args = Task(), tokenizer, model, engine, 1, 10, 0, 50
    result = run_generative_eval(*args, progress=(progress, sample))
    assert result == 7 / 13 and seen == [10, 11, 12]
    assert json.loads(progress.read_text())["total"] == 13
    with pytest.raises(ValueError, match="changed evaluation questions"):
        run_generative_eval(*args, progress=(progress, benchmark_sample(rows[::-1])))
