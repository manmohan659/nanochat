"""The diagnosis worker scores each checkpoint once, keeps going after a failure and never deletes r7 files."""
import json
import os
import sys
import time
import types

from scripts import diagnose_job


def test_score_runs_in_order_skips_done_and_survives_a_failure(tmp_path, monkeypatch):
    hub = types.ModuleType("huggingface_hub")
    downloads = tmp_path / "hf"
    downloads.mkdir()

    def fake_download(repo, name, revision, token=None):
        path = downloads / name.replace("/", "_")
        path.write_text("x")
        return str(path)

    hub.hf_hub_download = fake_download
    scored = []

    def fake_run(source, tag, step, out, count=400):
        scored.append(tag)
        if tag == "d24-sft-r5":
            raise RuntimeError("bad checkpoint")
        return {"tasks": {}}

    mc = types.ModuleType("scripts.diagnose_mc")
    mc.run = fake_run
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setitem(sys.modules, "scripts.diagnose_mc", mc)
    monkeypatch.setenv("NANOCHAT_BASE_DIR", str(tmp_path / "base"))
    results = tmp_path / "results"
    results.mkdir()
    (results / "r6.json").write_text("{}")  # already scored on an earlier run
    r7 = tmp_path / "r7" / diagnose_job.R7_RUN / "checkpoints"
    r7.mkdir(parents=True)
    for name in ("model_000147.pt", "meta_000147.json"):
        (r7 / name).write_text("r7")

    done = diagnose_job.score(time.time() + 3600, 400, [], results, tmp_path / "r7")

    assert done["r6"] == "already scored"
    assert done["r5"].startswith("failed")
    assert done["march-chat"] == done["base"] == done["r7"] == "scored"
    assert scored[0] == "d24" and "d24-sft-r6" not in scored
    assert (r7 / "model_000147.pt").exists()  # the read-only r7 files are never removed
    assert json.loads((results / "status.json").read_text())["checkpoints"] == done


def test_score_stops_starting_checkpoints_near_the_deadline(tmp_path, monkeypatch):
    hub = types.ModuleType("huggingface_hub")
    hub.hf_hub_download = lambda repo, name, revision, token=None: str(tmp_path / "tok")
    (tmp_path / "tok").write_text("x")
    mc = types.ModuleType("scripts.diagnose_mc")
    mc.run = lambda *a, **k: {"tasks": {}}
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setitem(sys.modules, "scripts.diagnose_mc", mc)
    monkeypatch.setenv("NANOCHAT_BASE_DIR", str(tmp_path / "base"))
    (tmp_path / "results").mkdir()
    done = diagnose_job.score(time.time() + 60, 400, ["r6"], tmp_path / "results", tmp_path / "r7")
    assert done == {"r6": "skipped: not enough time left"}


def test_cleanup_never_touches_mounted_volumes(tmp_path):
    from pathlib import Path
    from scripts.diagnose_job import is_protected
    mount = tmp_path / "mnt"
    (tmp_path / "real-volume").mkdir()
    mount.symlink_to(tmp_path / "real-volume")  # like Modal resolving /r7 elsewhere
    assert is_protected(Path(os.path.realpath(mount / "model.pt")), str(mount))
    assert is_protected(Path("/__modal/volumes/vo-123/r7/model_000147.pt"), "/r7")
    assert not is_protected(tmp_path / "hf-cache" / "model.pt", str(mount))
