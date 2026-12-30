import json

from scripts.progress_page import build, find_runs, page_data


def baseline(tag, passed, total=200, sha="same", finished="2027-01-01", temperature=0.8):
    return {"checkpoint": {"tag": tag}, "finished_at": finished, "settings": {"temperature": temperature}, "mode": "chat", "seed": 1,
            "benchmarks": {"GSM8K": {"items_sha256": sha}},
            "results": {"classifier_on": {"GSM8K": {"score": {"passed": passed, "total": total} if passed is not None else None}}}}


def gsm8k(tmp_path, *files):
    for i, f in enumerate(files):
        (tmp_path / "deep").mkdir(exist_ok=True)
        (tmp_path / "deep" / f"{i}.json").write_text(json.dumps(f))
    data = page_data(find_runs(str(tmp_path)))
    return data["tests"][0], data


def test_no_results_means_no_scores(tmp_path):
    (tmp_path / "junk.json").write_text("{broken")
    row, data = gsm8k(tmp_path)
    assert row["r6"] is row["r7"] is row["next"] is None
    assert "No results yet." in data["rounds"][-1]["change"]


def test_scores_are_copied_and_newest_wins(tmp_path):
    row, data = gsm8k(tmp_path, baseline("d24-sft-r6", 50), baseline("d24-sft-r7", 80, finished="2027-01-03"),
                      baseline("d24-sft-r7", 60, finished="2027-01-02"))
    assert (row["r6"], row["r7"], row["next"]) == (25.0, 40.0, None)
    assert row["r6_range"] == "20 to 31"
    assert data["left_out"] == []


def test_unusable_runs_are_left_out_with_a_reason(tmp_path):
    row, data = gsm8k(tmp_path, baseline("d24-sft-r6", 50), baseline("d24-sft-r7", 90, sha="other"), baseline("d24-sft-next", 4, total=5))
    assert row["r7"] is None and row["next"] is None
    notes = " ".join(n["note"] for n in data["left_out"])
    assert "different questions or settings" in notes and "short trial" in notes


def test_a_trial_never_sets_the_comparison(tmp_path):
    row, _ = gsm8k(tmp_path, baseline("d24-sft-r6", 50), baseline("d24-sft-r6", 1, total=5, sha="trial", finished="2027-02-01"))
    assert row["r6"] == 25.0


def test_unfinished_run_has_no_score(tmp_path):
    row, data = gsm8k(tmp_path, baseline("d24-sft-r6", None))
    assert row["r6"] is None and "did not finish" in data["left_out"][0]["note"]


def test_comparison_from_a_training_run(tmp_path):
    pairs = {"GSM8K": {"r6": 0.065, "r7": 0.2}, "agent_joint": {"r6": 4, "r7": 41}, "probes": {"r6": 5, "r7": 6}, "external_33": None}
    row, data = gsm8k(tmp_path, {"step": 100, "pairs": pairs, "decision": "pending"})
    checks = {r["check"]: r for r in data["checks"]}
    assert (checks["School maths (GSM8K)"]["r6"], checks["School maths (GSM8K)"]["r7"]) == (6.5, 20.0)
    assert (checks["Tasks that need several tools"]["r7"], checks["Tasks that need several tools"]["next"]) == (41.0, None)
    assert checks["Tasks that need several tools"]["r6"] is None, "round 6 can't use tools in that job, so 4 is not a score"
    assert len(checks) == 3 and row["r6"] is None, "these are marked differently, so they stay out of the standard tests"
    assert data["verdict"] == [{"round": "Round 7", "better": 1, "worse": 0, "close": 0, "compared": 1, "march": "", "decision": ""}]
    assert "tables above" in data["rounds"][-2]["change"] and "No results yet" in data["rounds"][-1]["change"]


def test_gate_file_of_the_next_round(tmp_path):
    detail = {"MMLU": {"questions": 400, "new": 150, "old": 109}, "ARC": {"questions": 800, "new": 300, "old": 190}, "GSM8K": None,
              "agent": {"value": 50, "at_least": 48}, "probes": {"value": None, "at_least": 8}, "extra_probes": {"passed": 2, "total": 3}}
    _, data = gsm8k(tmp_path, {"decision": "failed", "checks": {}, "detail": detail})
    checks = {r["check"]: r for r in data["checks"]}
    assert checks["General knowledge (MMLU)"]["next"] == 37.5 and checks["Tasks that need several tools"]["next"] == 50.0
    assert len(checks) == 4, "a check without a score is not shown"
    v = data["verdict"][0]
    assert (v["round"], v["better"], v["compared"]) == ("The round from March", 2, 2) and v["decision"].startswith("It failed")
    assert "clearly better on 0 and clearly worse on 1 of 2" in v["march"]
    assert data["skill"][-1]["step"] == "Round from March" and data["skill"][-1]["science_text"] is None


def test_the_next_round_joins_the_knowledge_test(tmp_path):
    tasks = {t: {"chat": {"passed": 200, "total": 400}, "cloze": {"passed": 240, "total": 400}} for t in ("ARC-Easy", "ARC-Challenge", "MMLU")}
    gate = {"decision": "passed", "detail": {"ARC": {"questions": 800, "new": 400, "old": 190}}}
    _, data = gsm8k(tmp_path, gate, {"tag": "d24-sft-next", "tasks": tasks})
    assert data["skill"][-1]["science_chat"] == 50.0 and data["skill"][-1]["science_text"] == 60.0
    assert [r["check"] for r in data["checks"]] == ["General knowledge (MMLU)", "Science, easy and hard (ARC)"], "nothing is counted twice"


def test_a_note_in_the_gate_file_is_shown_and_round_6_keeps_its_fullest_run(tmp_path):
    gate = {"decision": "failed", "note": "This was a short run.", "detail": {"GSM8K": {"questions": 140, "new": 4, "old": 3}}}
    _, data = gsm8k(tmp_path, {"decision": "pending", "pairs": {"GSM8K": {"r6": 0.0275, "r7": 0.0325}}}, gate)
    assert data["checks"][0]["r6"] == 2.8 and data["checks"][0]["next"] == 2.9
    assert data["verdict"][0]["decision"].endswith("This was a short run.")


def test_a_gain_the_training_job_proved_counts_as_clear(tmp_path):
    gate = {"decision": "failed", "checks": {"MMLU": True, "agent": False}, "detail": {"MMLU": {"questions": 400, "new": 138, "old": 109}}}
    _, data = gsm8k(tmp_path, gate)
    assert data["verdict"][0]["better"] == 1 and data["verdict"][0]["decision"].startswith("It failed 1 of the 2 checks")


def test_rescored_file_wins_and_old_rules_are_named(tmp_path):
    new = {**baseline("d24-sft-r6", 60), "rescore": {"rescored_at": "2027-01-05", "not_rescored": ["GSM8K"]}}
    row, data = gsm8k(tmp_path, new, baseline("d24-sft-r6", 50))
    assert row["r6"] == 30.0 and "older rules" in data["left_out"][0]["note"]


def test_a_worse_round_is_called_worse(tmp_path):
    _, data = gsm8k(tmp_path, baseline("d24-sft-r6", 80), baseline("d24-sft-r7", 20))
    assert data["verdict"][0]["worse"] == 1 and data["verdict"][0]["better"] == 0


def test_page_is_one_safe_file(tmp_path):
    _, data = gsm8k(tmp_path)
    data["live"][0]["why"] = "</script>"
    page = build(data)
    assert "asset:" not in page and page.count("</script>") == 2
