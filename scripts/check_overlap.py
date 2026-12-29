"""
Check whether benchmark test questions appear in the training data.

Method: lowercase everything, keep only letters and digits, and look for runs of
13 words from each test question in the training text (the window size used in the
GPT-3 paper). A question counts as overlapping when at least half of its windows
are found. Questions of 8 to 12 words must match in full. Shorter ones are too
generic to judge and are counted as "too_short_to_check".

  python -m scripts.check_overlap --out overlap.json \
      --jsonl 'sft_data/*.jsonl' --parquet 'base_data/*.parquet'

The public SFT sources used by scripts/chat_sft.py are always checked. Whatever is
not passed in is listed under "not_checked" in the report.
"""
import argparse
import glob
import json
import multiprocessing
import os
import re

from scripts.serving_baseline import DATASETS, PROBE_FILES, load_all_items

WINDOW, MIN_WORDS, HEAD, THRESHOLD = 13, 8, 4, 0.5
PUBLIC_SOURCES = [  # training splits loaded by scripts/chat_sft.py
    ("cais/mmlu", "auxiliary_train", "train"),
    ("openai/gsm8k", "main", "train"),
    ("HuggingFaceTB/smol-smoltalk", None, "train"),
]
WORD_RE = re.compile(r"[a-z0-9]+")


def words(text):
    return WORD_RE.findall(text.lower())


def windows(text):
    """The word runs that identify a question, or [] when it is too short."""
    w = words(text)
    if len(w) < MIN_WORDS:
        return []
    n = min(WINDOW, len(w))
    return sorted({" ".join(w[i:i + n]) for i in range(len(w) - n + 1)})


class Index:
    def __init__(self, questions):
        """questions: {key: text}"""
        self.by_key = {k: windows(t) for k, t in questions.items()}
        self.targets = {g for grams in self.by_key.values() for g in grams}
        self.lengths = sorted({g.count(" ") + 1 for g in self.targets})
        self.heads = {" ".join(g.split(" ", HEAD)[:HEAD]) for g in self.targets}

    def find(self, text):
        """All target windows present in one training document."""
        w, found = words(text), set()
        for i in range(len(w) - HEAD + 1):
            if " ".join(w[i:i + HEAD]) in self.heads:  # cheap test first
                for n in self.lengths:
                    gram = " ".join(w[i:i + n])
                    if gram in self.targets:
                        found.add(gram)
        return found

    def overlapping(self, found):
        return {k for k, grams in self.by_key.items()
                if grams and sum(g in found for g in grams) >= THRESHOLD * len(grams)}


def all_text(value):
    """Every string inside a nested row, in order, so any chat or Q&A layout works."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return ""
    return "\n".join(filter(None, map(all_text, value)))


def read_source(source):
    kind, ref = source
    if kind == "hub":
        from datasets import load_dataset
        path, config, split = ref
        for row in load_dataset(path, config, split=split):
            yield all_text(row)
    elif kind == "jsonl":
        with open(ref, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield all_text(json.loads(line))
    else:
        import pyarrow.parquet as pq
        for batch in pq.ParquetFile(ref).iter_batches(columns=["text"]):
            yield from batch.column(0).to_pylist()


_index = None

def _init(index):
    global _index
    _index = index


def _scan(source):
    found, docs = set(), 0
    for text in read_source(source):
        found |= _index.find(text)
        docs += 1
    kind, ref = source
    return ":".join(filter(None, ref)) if kind == "hub" else os.path.basename(ref), kind, docs, found


def check(items_by_bench, sources, workers=None):
    """items_by_bench: {bench: [item]}. Returns the report without the not_checked list."""
    index = Index({(b, it["id"]): it["question"] for b, items in items_by_bench.items() for it in items})
    everything, scanned = set(), []
    with multiprocessing.Pool(min(workers or os.cpu_count(), len(sources)), _init, (index,)) as pool:
        for name, kind, docs, found in pool.imap_unordered(_scan, sources):
            hits = index.overlapping(found)
            counts = {b: sum(k[0] == b for k in hits) for b in items_by_bench}
            scanned.append({"source": name, "kind": kind, "documents": docs, "overlapping_questions": counts})
            print(f"{name}: {docs:,} documents, overlapping questions {counts}", flush=True)
            everything |= found
    hits = index.overlapping(everything)
    return {
        "method": {"window_words": WINDOW, "min_words": MIN_WORDS, "threshold": THRESHOLD},
        "sources": sorted(scanned, key=lambda s: s["source"]),
        "benchmarks": {b: {
            "questions": len({it["id"] for it in items}),
            "too_short_to_check": sum(not index.by_key[k] for k in index.by_key if k[0] == b),
            "overlapping": sum(k[0] == b for k in hits),
            "overlapping_ids": sorted(k[1] for k in hits if k[0] == b),
        } for b, items in items_by_bench.items()},
    }


def run(out, jsonl=(), parquet=(), workers=None):
    sources = ([("hub", ref) for ref in PUBLIC_SOURCES] + [("jsonl", p) for p in jsonl] + [("parquet", p) for p in parquet])
    items = {bench: load_all_items(bench)[0] for bench in [*DATASETS, *PROBE_FILES]}
    report = check(items, sources, workers)
    report["not_checked"] = ([] if jsonl else ["the custom SFT JSONL files"]) + ([] if parquet else ["the pretraining shards"])
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    for bench, r in report["benchmarks"].items():
        print(f"{bench:14s} {r['overlapping']}/{r['questions']} overlap, {r['too_short_to_check']} too short to check")
    for missing in report["not_checked"]:
        print(f"NOT CHECKED: {missing}")
    return report


def expand(patterns):
    files = []
    for pattern in patterns:
        matches = sorted(glob.glob(os.path.expanduser(pattern), recursive=True))
        if not matches:
            raise SystemExit(f"no files match {pattern}")
        files += matches
    return files


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--jsonl", nargs="*", default=[], help="SFT conversation files (globs allowed)")
    p.add_argument("--parquet", nargs="*", default=[], help="pretraining shards with a text column (globs allowed)")
    p.add_argument("--workers", type=int, default=None)
    a = p.parse_args()
    run(a.out, expand(a.jsonl), expand(a.parquet), a.workers)
