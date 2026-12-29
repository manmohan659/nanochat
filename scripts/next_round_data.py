"""
Build the next round's SFT data (docs/next-round-draft.md) on CPU, with no API keys.

Our rows (r7's generators and files, plus r8's answer formats) are repeated at most twice, and
broad public rows are put back: SmolTalk chat, MMLU auxiliary_train with the correct letter spread
evenly over A to D, and GSM8K train with real calculator calls. Only training splits are used.

Before anything is written, every training row is checked against the FULL test splits of MMLU,
ARC-Easy, ARC-Challenge and GSM8K with scripts/check_overlap.py's method (13-word runs, half of a
question's runs present). A row that contains a test question is removed, and the counts go to
the report, so a higher score cannot come from seeing the test.

  python -m scripts.next_round_data --work /tmp/next --seq-len 4096
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import multiprocessing
import os
import random
import subprocess
import sys

from nanochat.tools import serialize_tool_call
from scripts.check_overlap import Index, all_text
from scripts.gen_joint_think_tool import write_jsonl

HF_REPO = "ManmohanSharma/nanochat-d24"
HF_REVISION = "33279b77a6b3582ef206287d1e91101118d66b58"
HF_FILES = ["datasets/distilled/reasoning_v2.jsonl", "datasets/distilled/persona.jsonl", "datasets/tool_use/sft_train.jsonl",
            "datasets/desserts/sft_train.jsonl", "datasets/generated/creator_convs.jsonl",
            "datasets/generated/r6_train.jsonl", "datasets/generated/r6_val.jsonl"]
# Our rows, by how many times each is repeated. r7 used joint 6, agent 4, long 2, creator 20, persona 3.
OURS = {"joint_train": 2, "agent_train": 2, "long_train": 1, "formats_train": 1,
        "distilled/reasoning_v2": 2, "tool_use/sft_train": 2, "generated/creator_convs": 2,
        "distilled/persona": 1, "desserts/sft_train": 1, "generated/r6_train": 1}
TESTS = {"MMLU": ("cais/mmlu", "all", "test"), "ARC-Easy": ("allenai/ai2_arc", "ARC-Easy", "test"),
         "ARC-Challenge": ("allenai/ai2_arc", "ARC-Challenge", "test"), "GSM8K": ("openai/gsm8k", "main", "test")}
LETTERS = ("A", "B", "C", "D")


def sh(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run([sys.executable, "-m", *args], check=True)


def smoltalk_rows(count):
    """SmolTalk in chat_sft's order. A system message is joined to the first user turn, as chat-api does."""
    from datasets import load_dataset
    ds = load_dataset("HuggingFaceTB/smol-smoltalk", split="train").shuffle(seed=42)
    for i in range(min(count, len(ds))):
        messages = [dict(role=m["role"], content=m["content"]) for m in ds[i]["messages"]]
        if messages[0]["role"] == "system":
            system = messages.pop(0)["content"]
            if messages:
                messages[0]["content"] = f"{system}\n\n{messages[0]['content']}"
        if len(messages) >= 2 and all(m["role"] == ("user", "assistant")[j % 2] for j, m in enumerate(messages)):
            yield messages


def mmlu_rows(count=None, seed=0):
    """MMLU auxiliary_train with each row's choices shuffled, so every letter is right a quarter of the time."""
    from datasets import load_dataset
    from tasks.common import render_mc
    rng = random.Random(seed)
    ds = load_dataset("cais/mmlu", "auxiliary_train", split="train").shuffle(seed=42)
    for i, row in enumerate(ds):
        if count is not None and i >= count:
            break
        row = row.get("train", row)  # some revisions nest the fields under "train"
        choices = list(row["choices"])
        if len(choices) != 4:
            continue
        order = list(range(4))
        rng.shuffle(order)
        shuffled = [choices[k] for k in order]
        answer = order.index(int(row["answer"]))
        yield [{"role": "user", "content": render_mc(row["question"], LETTERS, shuffled)},
               {"role": "assistant", "content": LETTERS[answer]}]


def gsm8k_rows():
    """GSM8K train with its <<expr=result>> steps as calculator calls in r7's JSON format."""
    from tasks.gsm8k import GSM8K
    task = GSM8K(subset="main", split="train")
    for i in range(len(task)):
        messages = task[i]["messages"]
        parts = []
        for part in messages[1]["content"]:
            if part["type"] == "python":
                parts.append({"type": "python", "text": serialize_tool_call("calculator", {"expression": part["text"]})})
            else:
                parts.append(part)
        yield [messages[0], {"role": "assistant", "content": parts}]


_index = None


def _init(index):
    global _index
    _index = index


def _check(batch):
    """Indices of rows that contain a test question, and which questions."""
    hits = []
    for i, row in batch:
        found = _index.overlapping(_index.find(all_text(row)))
        if found:
            hits.append((i, sorted(found)))
    return hits


def decontaminate(rows, workers):
    from datasets import load_dataset
    questions = {}
    for bench, (path, config, split) in TESTS.items():
        for j, row in enumerate(load_dataset(path, config, split=split)):
            questions[(bench, j)] = row["question"]
    index = Index(questions)
    numbered = list(enumerate(rows))
    batches = [numbered[k:k + 2000] for k in range(0, len(numbered), 2000)]
    with multiprocessing.Pool(workers, _init, (index,)) as pool:
        hits = [h for part in pool.imap_unordered(_check, batches) for h in part]
    found = collections.Counter(bench for _, keys in hits for bench, _ in keys)
    unique = {bench: len({k for _, keys in hits for k in keys if k[0] == bench}) for bench in TESTS}
    return {i for i, _ in hits}, {"rows_removed": len(hits), "test_questions_found": unique,
                                  "matches": dict(found), "test_questions": {b: sum(k[0] == b for k in questions) for b in TESTS}}


def count_tokens(rows, seq_len):
    from nanochat.tokenizer import get_tokenizer, render_for_sft
    tokenizer = get_tokenizer()
    kept, tokens = [], 0
    for row in rows:
        rendered = render_for_sft(tokenizer, {"messages": row}, max_tokens=seq_len + 1)
        if rendered is not None:
            kept.append(row)
            tokens += len(rendered[0])
    return kept, tokens


def check_fences(messages):
    """Live r6 often drops the opening code fence. Never train on a reply whose fences do not pair up."""
    from scripts.mix_r7_data import Rejected
    for m in messages[1::2]:
        parts = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
        if "".join(p["text"] for p in parts if p["type"] == "text").count("```") % 2:
            raise Rejected("code fences do not pair up")
    return messages


def build(work, seq_len, smoltalk, gsm8k_epochs, workers, max_steps, mmlu=40000, batch_tokens=131072):
    from huggingface_hub import hf_hub_download
    os.makedirs(work, exist_ok=True)
    hf = os.path.join(work, "hf")
    for f in HF_FILES:
        hf_hub_download(HF_REPO, f, revision=HF_REVISION, local_dir=hf)
    sh("scripts.gen_joint_think_tool", "--train-out", f"{work}/joint_train.jsonl", "--val-out", f"{work}/joint_val.jsonl",
       "--long-out", f"{work}/long_train.jsonl")
    sh("scripts.gen_agent_steps", "--train-out", f"{work}/agent_train.jsonl", "--val-out", f"{work}/agent_val.jsonl",
       "--eval-out", f"{work}/agent_eval.jsonl")
    sh("scripts.gen_answer_formats", "--train-out", f"{work}/formats_train.jsonl", "--val-out", f"{work}/formats_val.jsonl")
    path = lambda name: f"{work}/{name}.jsonl" if "/" not in name else f"{hf}/datasets/{name}.jsonl"
    sh("scripts.mix_r7_data", *[a for name, w in OURS.items() for a in ("--source", f"{path(name)}:{w}")],
       *[a for v in ("joint_val", "agent_val", "formats_val") for a in ("--val-source", path(v))],
       "--val-source", f"{hf}/datasets/generated/r6_val.jsonl",
       "--train-out", f"{work}/ours_train.jsonl", "--val-out", f"{work}/next_val.jsonl")
    sources = {"ours": [json.loads(l) for l in open(f"{work}/ours_train.jsonl", encoding="utf-8") if l.strip()],
               "smoltalk": list(smoltalk_rows(smoltalk)), "mmlu_auxiliary_train": list(mmlu_rows(mmlu)),
               "gsm8k_train": list(gsm8k_rows()) * gsm8k_epochs}
    # The same checks as our rows got in mix_r7_data: a closed think block, an answer after it,
    # tool calls and results that alternate. Public rows are dropped when they fail.
    from scripts.mix_r7_data import Rejected, normalize_row
    rejected = collections.Counter()
    for name in sources:  # our rows were normalized by mix_r7_data already; the fence check is new for all
        kept = []
        for row in sources[name]:
            try:
                kept.append(check_fences(row if name == "ours" else normalize_row(row)))
            except Rejected as exc:
                rejected[f"{name}: {exc}"] += 1
        sources[name] = kept
    rows = [row for part in sources.values() for row in part]
    owner = [name for name, part in sources.items() for _ in part]
    removed, overlap = decontaminate(rows, workers)
    overlap["rows_removed_by_source"] = dict(collections.Counter(owner[i] for i in removed))
    clean = {name: [] for name in sources}
    for i, row in enumerate(rows):
        if i not in removed:
            clean[owner[i]].append(row)
    report = {"seq_len": seq_len, "hf_revision": HF_REVISION, "overlap": overlap, "rejected": dict(rejected), "sources": {}}
    train = []
    for name, part in clean.items():
        kept, tokens = count_tokens(part, seq_len)
        report["sources"][name] = {"rows": len(part), "rows_that_fit": len(kept), "tokens": tokens}
        train.extend(kept)
    report["mmlu_answer_letters"] = dict(collections.Counter(r[1]["content"] for r in clean["mmlu_auxiliary_train"]))
    total = sum(s["tokens"] for s in report["sources"].values())
    report["tokens"] = total
    report["token_share"] = {k: round(v["tokens"] / total, 3) for k, v in report["sources"].items()}
    # Packing pads rows, so an epoch takes about 10% more updates than tokens / batch
    report["updates_for_one_epoch"] = math.ceil(total * 1.1 / batch_tokens)
    report["num_iterations"] = min(max_steps, report["updates_for_one_epoch"])
    random.Random(42).shuffle(train)
    write_jsonl(f"{work}/next_train.jsonl", train)
    with open(f"{work}/data_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--work", required=True)
    p.add_argument("--seq-len", type=int, default=4096)
    p.add_argument("--smoltalk", type=int, default=80000)
    p.add_argument("--gsm8k-epochs", type=int, default=2)
    p.add_argument("--workers", type=int, default=os.cpu_count())
    p.add_argument("--mmlu", type=int, default=40000, help="MMLU auxiliary_train rows (about 100K exist)")
    p.add_argument("--max-steps", type=int, default=900)
    a = p.parse_args()
    build(a.work, a.seq_len, a.smoltalk, a.gsm8k_epochs, a.workers, a.max_steps, a.mmlu)


if __name__ == "__main__":
    main()
