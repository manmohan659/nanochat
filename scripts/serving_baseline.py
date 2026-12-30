"""
Baseline benchmark of the chat model through the production serving code.

Every prompt goes through `Inference.generate` in modal/serve.py: the same model
port, sampling loop, tool injection and stop rules that users get. Nothing is
re-implemented here. A small stand-in for the `modal` package lets the class run
in-process, so this works inside a Modal container or on any GPU box.

Each prompt runs in two arms:
  classifier_on   production behaviour, modal/_query_classifier.py may force a tool call
  classifier_off  the classifier never fires, so any tool call is the model's own
If the classifier did not fire on a prompt, both arms are the same computation
(same prompt, same seed), so the result is copied and marked "reused".

Run r6 on Modal:       modal run modal/baseline.py
Run on your own GPU:   see evals/serving_baseline/README.md
"""
import argparse
import ast
import asyncio
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
import time
import types
from decimal import Decimal, InvalidOperation

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVING_DIR = os.path.join(REPO, "modal")
if SERVING_DIR not in sys.path:
    sys.path.insert(0, SERVING_DIR)  # serve.py and its helpers import each other by bare name
PROBES_DIR = os.path.join(REPO, "evals", "serving_baseline")
PROBE_FILES = {"ToolProbes": "tool_probes_v1.jsonl", "ChatProbes": "chat_probes_v1.jsonl"}
ARMS = ("classifier_on", "classifier_off")
SCHEMA_VERSION = 2  # 2: fixed code fences, leaked tool JSON, choice parsing and no-tool probes

# Number of items per benchmark. Items are picked by hash (see pick_items), so the
# same size always gives the same questions, and a bigger size is a superset.
DEFAULT_SIZES = {
    "GSM8K": 200, "MMLU": 300, "ARC-Easy": 150, "ARC-Challenge": 150,
    "HumanEval": 164, "ToolProbes": 10_000, "ChatProbes": 10_000,
}

# -----------------------------------------------------------------------------
# Production code loading

class _ModalStub(types.ModuleType):
    """Just enough of `modal` to import serve.py and use Inference as a plain class."""

    def __init__(self):
        super().__init__("modal")
        self.cls_options = {}
        stub = self

        class Chain:  # Image / Volume / Secret builders: every call returns itself
            def __getattr__(self, name):
                return lambda *a, **k: self

        class App:
            def __init__(self, *a, **k): pass
            def function(self, *a, **k): return lambda f: f
            def cls(self, *a, **k):
                stub.cls_options = k
                return lambda c: c

        self.App = App
        self.Image = self.Volume = self.Secret = Chain()
        self.enter = lambda *a, **k: (lambda f: f)
        self.fastapi_endpoint = lambda *a, **k: (lambda f: f)


def load_serving_module(weights_root):
    """Import modal/serve.py with the stub in place of `modal`, then restore `modal`."""
    stub, previous = _ModalStub(), sys.modules.get("modal")
    sys.modules["modal"] = stub
    try:
        path = os.path.join(SERVING_DIR, "serve.py")
        with open(path, encoding="utf-8") as f:
            source = f.read()
        serve = types.ModuleType("samosa_serve")
        serve.__file__ = path
        sys.modules["samosa_serve"] = serve
        exec(compile(source, path, "exec"), serve.__dict__)
        serve.WEIGHTS_ROOT = weights_root
    finally:
        if previous is None:
            del sys.modules["modal"]
        else:
            sys.modules["modal"] = previous
    return serve, stub.cls_options


def production_system_prompt(mode):
    """Read the prompt chat-api puts in front of the first user message from its source."""
    path = os.path.join(REPO, "services", "chat-api", "src", "routes", "messages.py")
    name = {"default": "_SYS_DEFAULT", "think": "_SYS_THINK"}[mode]
    with open(path, encoding="utf-8") as f:
        for node in ast.parse(f.read()).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == name:
                return ast.literal_eval(node.value)
    raise RuntimeError(f"{name} not found in {path}")


class FixtureSearch:
    """Replaces live web search, which changes daily. Returns the current item's fixed hits."""

    def __init__(self, hit_class):
        self.hit_class = hit_class
        self.hits = []
        self.calls = 0

    def search(self, query, top_k):
        self.calls += 1
        return [self.hit_class(**h) for h in self.hits[:top_k]]


class ServingModel:
    """Drives one Inference instance and records what the classifier did."""

    def __init__(self, serve):
        import _tools
        self.inference = serve.Inference()
        self.inference.load_model()
        self.search = FixtureSearch(_tools.SearchHit)
        self.inference.tool_registry = _tools.build_default_tool_registry(search_backend=self.search)
        self._real_search = self.inference._needs_web_search_contextual
        self._real_calc = self.inference._needs_calculator
        self.inference._needs_web_search_contextual = self._search_gate
        self.inference._needs_calculator = self._calc_gate
        self.classifier_enabled = True
        self.forced_tool = None

    def _gate(self, tool, real, *args, **kwargs):
        if not self.classifier_enabled:
            return False, ""
        fire, text = real(*args, **kwargs)
        if fire and text:  # same condition serve.py uses before injecting
            self.forced_tool = tool
        return fire, text

    def _search_gate(self, *args, **kwargs):
        return self._gate("web_search", self._real_search, *args, **kwargs)

    def _calc_gate(self, *args, **kwargs):
        return self._gate("calculator", self._real_calc, *args, **kwargs)

    def ask(self, messages, *, classifier, seed, settings, search_hits=()):
        """messages: the chat so far, or just the text of a first user message."""
        import torch
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        self.classifier_enabled = classifier
        self.forced_tool = None
        self.search.hits, self.search.calls = list(search_hits), 0
        torch.manual_seed(seed)  # seeds CPU and all GPUs
        request = {"messages": messages, **settings}

        async def collect():
            response = await self.inference.generate(request)
            events = []
            async for raw in response.body_iterator:
                events.append(json.loads(raw.removeprefix("data: ")))
            return events

        started = time.perf_counter()
        events = asyncio.run(collect())
        seconds = time.perf_counter() - started
        if not events or events[-1].get("done") is not True:
            raise RuntimeError("serving stream ended without a done event")
        chunks = [e["token"] for e in events[:-1]]
        # serve.py sends the forced tool call, its result and a lead-in as one first event
        forced_text = chunks.pop(0) if self.forced_tool else ""
        return {
            "forced_tool": self.forced_tool,
            "forced_text": forced_text,
            "model_text": "".join(chunks),
            "finish_reason": events[-1].get("finish_reason"),  # None if serve.py does not report it
            "search_calls": self.search.calls,
            "seconds": round(seconds, 3),
        }

# -----------------------------------------------------------------------------
# Scoring. Only text the model wrote counts, never text serve.py injected for it.

TOOL_CALL_RE = re.compile(r"<\|python_start\|>(.*?)<\|python_end\|>", re.DOTALL)
TOOL_BLOCK_RE = re.compile(r"<\|python_start\|>.*?<\|python_end\|>|<\|output_start\|>.*?<\|output_end\|>", re.DOTALL)
NUMBER_RE = re.compile(r"-?\$?\d[\d,]*(?:\.\d+)?")


def final_text(text):
    """Drop tool blocks and, if a think block was closed, everything up to its end."""
    text = TOOL_BLOCK_RE.sub("", text)
    return text.rsplit("</think>", 1)[-1].strip()


LEAKED_JSON_RE = re.compile(r'\{\s*"(?:arguments|error|metadata|output|query|results|success|tool|expression|value|url|title|snippet)"\s*:')


def without_tool_json(text):
    """Remove tool JSON that the model wrote into its reply. An answer has to be in words."""
    while match := LEAKED_JSON_RE.search(text):
        try:
            end = match.start() + json.JSONDecoder().raw_decode(text[match.start():])[1]
        except json.JSONDecodeError:  # broken JSON: drop the rest of its line
            newline = text.find("\n", match.start())
            end = newline if newline >= 0 else len(text)
        text = text[:match.start()] + text[end:]
    return text


def to_number(text):
    try:
        return Decimal(text.replace(",", "").replace("$", "").rstrip("."))
    except InvalidOperation:
        return None


def score_gsm8k(item, text):
    marked = re.search(r"#### ?(-?\$?[\d,]*\.?\d+)", final_text(text))
    numbers = NUMBER_RE.findall(final_text(text))
    prediction = marked.group(1) if marked else (numbers[-1] if numbers else None)
    value = to_number(prediction) if prediction else None
    correct = value is not None and value == to_number(item["answer"])
    return {"correct": correct, "parsed": prediction, "correct_strict_marker": bool(marked and correct)}


def choice_texts(item):
    """{letter: choice text} from a render_mc prompt."""
    return {letter: m.group(1).strip().lower() for letter in item["letters"]
            if (m := re.search(rf"^- (.*)={re.escape(letter)}$", item.get("prompt", ""), re.MULTILINE))}


def score_choice(item, text):
    """Read the chosen letter. A reply that names two different letters has no readable answer."""
    text = final_text(text)
    options = "|".join(re.escape(x) for x in item["letters"])
    found = set()
    if m := re.match(rf"[\W_]*({options})(?=\s*$|\s*[).:,\n=*])", text):       # "B", "B.", "(B) ..."
        found.add(m.group(1))
    if m := re.search(rf"(?i:answer(?:\s+is)?\s*:?)[\s*(]*({options})\b", text):  # "the answer is B"
        found.add(m.group(1))
    if m := re.search(rf"(?:=|\()({options})\)?[\s.]*$", text):                  # "... =B" or "... (B)."
        found.add(m.group(1))
    if not found:                                                                # the choice written out
        plain = text.lower().strip(" .\n")
        found = {letter for letter, choice in choice_texts(item).items() if plain and plain == choice.strip(" .")}
    prediction = found.pop() if len(found) == 1 else None
    return {"correct": prediction == item["answer"], "parsed": prediction}


def run_program(program):
    """Run generated code in a fresh process without this process's memory or secrets."""
    code = ("import sys; from nanochat.execution import execute_code; "
            "sys.exit(0 if execute_code(sys.stdin.read()).success else 1)")
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": REPO}
    try:
        return subprocess.run([sys.executable, "-c", code], input=program, text=True, env=env,
                              cwd=REPO, capture_output=True, timeout=30).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def extract_code(text):
    """The first complete code block. With only one fence, the code on its filled side."""
    from tasks.humaneval import extract_program
    if re.search(r"```(?:python)?\s*\n.*?\n```", text, re.DOTALL):
        return extract_program(text)
    before, fence, after = text.partition("```")
    if not fence:
        return text.strip()
    return before.strip() if re.search(r"^\s*(?:def|return|import|from)\b", before, re.MULTILINE) else after.removeprefix("python").strip()


def humaneval_program(item, completion):
    from tasks.humaneval import extract_imports
    return "\n\n".join([extract_imports(item["prompt"]), extract_code(completion),
                        item["test"], f"check({item['entry_point']})"])


def score_humaneval(item, text):
    program = humaneval_program(item, final_text(text))
    return {"correct": run_program(program), "parsed": None}


def model_tool_calls(text):
    from _tools import parse_tool_call_payload
    return [parse_tool_call_payload(p).tool_name for p in TOOL_CALL_RE.findall(text)]


def states_answer(item, text):
    """Whether text gives a probe's answer. For numbers, the last number that is not
    copied from the question must be the answer, so "54 divided by 32, which is 1.975"
    is wrong for 1728 / 32 even though it contains 54."""
    if "answer" not in item:
        return re.search(item["answer_regex"], text, re.IGNORECASE) is not None
    given = {to_number(n) for n in NUMBER_RE.findall(item["prompt"])}
    stated = [n for n in map(to_number, NUMBER_RE.findall(text)) if n not in given]
    return bool(stated) and stated[-1] == to_number(item["answer"])


def score_tool_probe(item, reply):
    own = model_tool_calls(reply["model_text"])
    called = own + ([reply["forced_tool"]] if reply["forced_tool"] else [])
    want = item["expected_tool"]
    tool_ok = (want in called) if want else not called
    out = {"tool_ok": tool_ok, "model_called": own, "parsed": None}
    written = without_tool_json(final_text(reply["model_text"]))
    if "answer" in item or "answer_regex" in item:
        # answer_ok: the model wrote it. shown_ok: the user saw it, including the
        # search snippet serve.py pastes into the visible reply.
        shown = TOOL_BLOCK_RE.sub("", reply["forced_text"]) + written
        out["answer_ok"] = states_answer(item, written)
        out["shown_ok"] = states_answer(item, shown)
        out["correct"] = tool_ok and out["answer_ok"]
    return out


def score_chat_probe(item, text):
    return {"correct": re.search(item["answer_regex"], final_text(text)) is not None, "parsed": None}


def repeats_itself(text):
    """True when a sentence of five or more words appears twice."""
    sentences = [" ".join(s.lower().split()) for s in re.split(r"[.!?\n]+", final_text(text))]
    long = [s for s in sentences if len(s.split()) >= 5]
    return len(long) > len(set(long))


def build_messages(system_prompt, item):
    """Same layout as chat-api: the system prompt goes in front of the first user message."""
    messages = [dict(m) for m in item.get("history", [])] + [{"role": "user", "content": item["prompt"]}]
    messages[0]["content"] = system_prompt + "\n\n" + messages[0]["content"]
    return messages


def score(bench, item, reply):
    if bench == "ToolProbes":
        return score_tool_probe(item, reply)
    scorer = {"GSM8K": score_gsm8k, "HumanEval": score_humaneval, "ChatProbes": score_chat_probe}.get(bench, score_choice)
    return scorer(item, reply["model_text"])

# -----------------------------------------------------------------------------
# Benchmark items

DATASETS = {  # benchmark -> (Hugging Face dataset, config, split)
    "GSM8K": ("openai/gsm8k", "main", "test"),
    "MMLU": ("cais/mmlu", "all", "test"),
    "ARC-Easy": ("allenai/ai2_arc", "ARC-Easy", "test"),
    "ARC-Challenge": ("allenai/ai2_arc", "ARC-Challenge", "test"),
    "HumanEval": ("openai/openai_humaneval", None, "test"),
}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_item(bench, row):
    """Map a dataset row to {id, question, prompt, ...}. `question` is what the overlap check compares."""
    from tasks.common import render_mc
    if bench == "GSM8K":
        item = {"question": row["question"], "prompt": row["question"],
                "answer": row["answer"].rsplit("####", 1)[1].strip()}
    elif bench == "MMLU":
        letters = ["A", "B", "C", "D"]
        item = {"question": row["question"], "prompt": render_mc(row["question"], letters, row["choices"]),
                "letters": letters, "answer": letters[row["answer"]]}
    elif bench.startswith("ARC"):
        letters = list(row["choices"]["label"])
        item = {"question": row["question"], "prompt": render_mc(row["question"], letters, row["choices"]["text"]),
                "letters": letters, "answer": row["answerKey"]}
    elif bench == "HumanEval":
        item = {"question": row["prompt"], "prompt": row["prompt"], "test": row["test"],
                "entry_point": row["entry_point"], "solution": row["canonical_solution"]}
    item["id"] = sha(item["prompt"])[:16]
    return item


def load_all_items(bench, revision=None):
    """Return (every item in the test split, dataset revision actually used)."""
    if bench in PROBE_FILES:
        with open(os.path.join(PROBES_DIR, PROBE_FILES[bench]), encoding="utf-8") as f:
            items = [json.loads(line) for line in f if line.strip()]
        return [{**it, "question": it["prompt"]} for it in items], PROBE_FILES[bench]
    from datasets import load_dataset
    from huggingface_hub import HfApi
    path, config, split = DATASETS[bench]
    revision = HfApi().dataset_info(path, revision=revision).sha
    rows = load_dataset(path, config, split=split, revision=revision)
    return [to_item(bench, row) for row in rows], revision


def pick_items(items, size):
    """Deterministic sample that does not depend on row order or library versions."""
    unique = {it["id"]: it for it in items}
    return [unique[k] for k in sorted(unique, key=sha)][:size]

# -----------------------------------------------------------------------------
# Running and reporting

def wilson(passed, total, z=1.96):
    """95% interval for a pass rate. Covers which questions were drawn, not resampling."""
    p, z2 = passed / total, z * z
    centre = p + z2 / (2 * total)
    half = z * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    return [round((centre - half) / (1 + z2 / total), 4), round((centre + half) / (1 + z2 / total), 4)]


def rate(rows, key="correct"):
    rows = [r for r in rows if key in r["score"]]
    if not rows:
        return None
    passed = sum(bool(r["score"][key]) for r in rows)
    return {"passed": passed, "total": len(rows), "rate": round(passed / len(rows), 4), "ci95": wilson(passed, len(rows))}


def summarize(bench, items, rows, overlap_ids, serving_timeout):
    """Summary for one benchmark and arm. An unfinished benchmark gets no score."""
    done = [r for r in rows if r["bench"] == bench]
    if len(done) < len(items):
        return {"status": "incomplete", "score": None, "items_done": len(done), "items_planned": len(items)}
    timed = [r["seconds"] for r in done]
    out = {
        "status": "complete",
        "score": rate(done),
        "forced_tool_calls": {t: sum(r["forced_tool"] == t for r in done) for t in ("calculator", "web_search")},
        "model_tool_calls": sum(bool(r["model_called"]) for r in done),
        "replies_repeating_a_sentence": sum(repeats_itself(r["model_text"]) for r in done),
        "median_seconds": sorted(timed)[len(timed) // 2],
        "slower_than_serving_timeout": sum(s > serving_timeout for s in timed) if serving_timeout else None,
    }
    if bench == "GSM8K":
        out["score_strict_marker"] = rate(done, "correct_strict_marker")
    if bench not in ("ToolProbes", "ChatProbes", "HumanEval"):
        out["unparsed_replies"] = sum(r["score"]["parsed"] is None for r in done)
    if overlap_ids is not None and bench in overlap_ids:
        clean = [r for r in done if r["id"] not in overlap_ids[bench]]
        out["overlapping_items"] = len(done) - len(clean)
        out["score_without_overlap"] = rate(clean)
    if bench == "ChatProbes":
        for name in sorted({it["category"] for it in items}):
            ids = {it["id"] for it in items if it["category"] == name}
            out[name] = rate([r for r in done if r["id"] in ids])
    if bench == "ToolProbes":
        kind = {it["id"]: it["expected_tool"] or "no_tool" for it in items}
        for name in ("calculator", "web_search", "no_tool"):
            group = [r for r in done if kind[r["id"]] == name]
            out[name] = {
                "right_tool_choice": rate(group, "tool_ok"),
                "model_called_a_tool_itself": sum(bool(r["model_called"]) for r in group),
                "answer_written_by_model": rate(group, "answer_ok"),
                "answer_visible_to_user": rate(group, "shown_ok"),
            }
    return out


def git_state():
    def git(*args):
        return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True).stdout.strip()
    return {"commit": git("rev-parse", "HEAD") or None, "uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no"))}


def file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 24):
            digest.update(chunk)
    return digest.hexdigest()


def check_code_grader(items):
    """The grader must accept every reference solution, or a low HumanEval score means nothing."""
    from concurrent.futures import ThreadPoolExecutor
    programs = [humaneval_program(it, it["prompt"] + "\n" + it["solution"]) for it in items]
    with ThreadPoolExecutor(4) as pool:
        failed = [it["id"] for it, ok in zip(items, pool.map(run_program, programs)) if not ok]
    if failed:
        raise RuntimeError(f"code grader rejected {len(failed)}/{len(items)} reference solutions: {failed[:5]}")


def read_progress(path, run_key):
    """Load finished items from an earlier, interrupted run with identical settings."""
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"run_key": run_key}) + "\n")
        return []
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    if json.loads(lines[0])["run_key"] != run_key:
        raise SystemExit(f"{path} belongs to a run with other settings, code or weights. Use another --out.")
    complete = lines[1:-1]  # a killed run can leave a partial last line
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join([lines[0], *complete]) + "\n")
    return [json.loads(line) for line in complete]


def run(*, weights_root, out, sizes=None, seed=42, temperature=0.8, top_k=50, max_tokens=512, mode="default",
        max_minutes=None, overlap_path=None, git=None, on_progress=None):
    """Run the baseline and write `out` (summary) plus `out`l (one line per reply). Returns the summary."""
    import torch
    started = time.time()
    sizes = {**DEFAULT_SIZES} if sizes is None else sizes
    settings = {"temperature": temperature, "top_k": top_k, "max_tokens": max_tokens}
    git = git or git_state()
    system_prompt = production_system_prompt(mode)

    serve, cls_options = load_serving_module(weights_root)
    weights_dir = os.path.join(weights_root, serve.MODEL_TAG)
    checkpoint = {"tag": serve.MODEL_TAG, "source_repo": serve.MODEL_REPO, "source_file": serve.MODEL_PT,
                  "files_sha256": {n: file_sha(os.path.join(weights_dir, n)) for n in ("model.pt", "meta.json", "tokenizer.pkl")}}

    benches, items = {}, {}
    for bench, size in sizes.items():
        everything, revision = load_all_items(bench)
        items[bench] = pick_items(everything, size)
        benches[bench] = {"dataset": DATASETS.get(bench, ("evals/serving_baseline",))[0], "revision": revision,
                          "items": len(items[bench]), "items_available": len(everything),
                          "items_sha256": sha("".join(json.dumps(it, sort_keys=True) for it in items[bench]))}
    if "HumanEval" in items:
        check_code_grader(items["HumanEval"])

    overlap = None
    if overlap_path:
        with open(overlap_path, encoding="utf-8") as f:
            overlap = json.load(f)
    overlap_ids = {b: set(v["overlapping_ids"]) for b, v in overlap["benchmarks"].items()} if overlap else None

    config = {"checkpoint": checkpoint, "settings": settings, "seed": seed, "mode": mode,
              "system_prompt": system_prompt, "benchmarks": benches, "git": git}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    progress_path = out + "l"
    rows = read_progress(progress_path, sha(json.dumps(config, sort_keys=True)))
    finished = {(r["arm"], r["bench"], r["id"]): r for r in rows}

    model = ServingModel(serve)
    todo = [(b, it) for b in items for it in items[b]]
    stopped = False
    with open(progress_path, "a", encoding="utf-8") as log:
        for n, (bench, item) in enumerate(todo):
            for arm in ARMS:
                if (arm, bench, item["id"]) in finished:
                    continue
                if max_minutes and time.time() - started > max_minutes * 60:
                    stopped = True
                    break
                twin = finished.get(("classifier_on", bench, item["id"]))
                if arm == "classifier_off" and twin and not twin["forced_tool"]:
                    row = {**twin, "arm": arm, "reused": True}
                else:
                    item_seed = int(sha(f"{seed}:{bench}:{item['id']}")[:8], 16)  # same in both arms
                    reply = model.ask(build_messages(system_prompt, item), classifier=arm == "classifier_on",
                                      seed=item_seed, settings=settings, search_hits=item.get("search_hits", ()))
                    row = {"arm": arm, "bench": bench, "id": item["id"], "reused": False, **reply,
                           "model_called": model_tool_calls(reply["model_text"]), "score": score(bench, item, reply)}
                finished[(arm, bench, item["id"])] = row
                log.write(json.dumps(row) + "\n")
                log.flush()
            if stopped:
                break
            if n % 25 == 24 or n + 1 == len(todo):
                print(f"[{n + 1}/{len(todo)}] {bench} | {(time.time() - started) / 60:.1f} min", flush=True)
                if on_progress:
                    on_progress()

    timeout = cls_options.get("timeout")
    rows = list(finished.values())
    summary = {
        "schema_version": SCHEMA_VERSION,
        "status": "incomplete" if stopped else "complete",
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        **config,
        "overlap_check": {"sources": overlap["sources"], "not_checked": overlap["not_checked"]} if overlap else None,
        "environment": {"device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
                        "torch": torch.__version__, "python": platform.python_version()},
        "web_search": "fixed results from the probe file, never live search",
        "serving_timeout_seconds": timeout,
        "results": {arm: {b: summarize(b, items[b], [r for r in rows if r["arm"] == arm], overlap_ids, timeout)
                          for b in items} for arm in ARMS},
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")
    print_table(summary)
    return summary


def rescore(replies_path, items):
    """Score saved replies again with the current rules. items: {bench: [item]} for the
    benchmarks to redo. Returns {arm: {bench: {"before", "after", "changed_ids"}}}, and rows."""
    with open(replies_path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f][1:]
    report = {arm: {} for arm in ARMS}
    for bench, bench_items in items.items():
        by_id = {it["id"]: it for it in bench_items}
        for arm in ARMS:
            group = [r for r in rows if r["bench"] == bench and r["arm"] == arm]
            missing = [r["id"] for r in group if r["id"] not in by_id]
            if missing:
                raise RuntimeError(f"{bench}: {len(missing)} saved questions are not in the dataset")
            before = rate(group)
            old = {r["id"]: r["score"].get("correct") for r in group}
            for r in group:
                r["score"] = score(bench, by_id[r["id"]], r)
            report[arm][bench] = {"before": before, "after": rate(group),
                                  "changed_ids": sorted(r["id"] for r in group if r["score"].get("correct") != old[r["id"]])}
    return report, rows


def rescore_summary(summary_path, all_items, out_path, git=None):
    """Rescore a finished run from its saved replies with the current rules, without the model.
    all_items: {bench: every item of the test split}. A benchmark left out keeps its old score and
    is listed under rescore.not_rescored. Every rescored benchmark must pick exactly the items the
    run used (same items_sha256), or this stops."""
    with open(summary_path, encoding="utf-8") as f:
        summary = json.load(f)
    picked = {}
    for bench, info in summary["benchmarks"].items():
        if bench not in all_items:
            continue
        chosen = pick_items(all_items[bench], info["items"])
        digest = sha("".join(json.dumps(it, sort_keys=True) for it in chosen))
        if digest != info["items_sha256"]:
            raise RuntimeError(f"{bench}: these are not the items the run used")
        picked[bench] = chosen
    report, rows = rescore(summary_path + "l", picked)
    overlap_ids = None
    overlap_path = summary_path[: -len(".json")] + ".overlap.json"
    if os.path.exists(overlap_path):
        with open(overlap_path, encoding="utf-8") as f:
            overlap_ids = {b: set(v["overlapping_ids"]) for b, v in json.load(f)["benchmarks"].items()}
    timeout = summary.get("serving_timeout_seconds")
    for arm in ARMS:
        for bench in picked:
            summary["results"][arm][bench] = summarize(bench, picked[bench], [r for r in rows if r["arm"] == arm],
                                                       overlap_ids, timeout)
    summary["rescore"] = {
        "rescored_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scoring_schema_version": SCHEMA_VERSION,
        "scoring_git": git or git_state(),
        "replies_from_run_schema_version": summary["schema_version"],
        "rescored": sorted(picked),
        "not_rescored": sorted(set(summary["benchmarks"]) - set(picked)),
        "changes": {arm: {b: {"before": r["before"], "after": r["after"], "changed_ids": r["changed_ids"]}
                          for b, r in benches.items()} for arm, benches in report.items()},
    }
    summary["schema_version"] = SCHEMA_VERSION
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")
    return summary


def load_run_items(summary_path, only=()):
    """Every item of each benchmark's test split, at the dataset revision the run recorded."""
    with open(summary_path, encoding="utf-8") as f:
        benches = json.load(f)["benchmarks"]
    out = {}
    for bench, info in benches.items():
        if only and bench not in only:
            continue
        items, _ = load_all_items(bench, None if bench in PROBE_FILES else info["revision"])
        out[bench] = items
    return out


def print_table(summary):
    print(f"\n{summary['checkpoint']['tag']} | {summary['status']} | {summary['settings']} | seed {summary['seed']}")
    for arm, benches in summary["results"].items():
        print(arm)
        for bench, r in benches.items():
            s = r["score"]
            text = (f"{s['rate']:.1%}  [{s['ci95'][0]:.1%}, {s['ci95'][1]:.1%}]  {s['passed']}/{s['total']}"
                    if s else f"no score, {r['items_done']}/{r['items_planned']} items done")
            print(f"  {bench:14s} {text}")


def parse_sizes(only, limit):
    names = [n.strip() for n in only.split(",") if n.strip()] or list(DEFAULT_SIZES)
    unknown = set(names) - set(DEFAULT_SIZES)
    if unknown:
        raise SystemExit(f"unknown benchmark {sorted(unknown)}; choose from {list(DEFAULT_SIZES)}")
    return {n: min(DEFAULT_SIZES[n], limit) if limit else DEFAULT_SIZES[n] for n in names}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--weights-root", default="/weights", help="folder that holds <MODEL_TAG>/model.pt, meta.json, tokenizer.pkl")
    p.add_argument("--out", required=True, help="summary JSON; replies go next to it as .jsonl")
    p.add_argument("--only", default="", help="comma-separated benchmarks (default: all)")
    p.add_argument("--limit", type=int, default=0, help="cap items per benchmark, for a quick trial")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--temperature", type=float, default=0.8, help="default is what the frontend sends")
    p.add_argument("--top-k", type=int, default=50, help="1 is greedy; temperature 0 is NOT greedy in serve.py")
    p.add_argument("--max-tokens", type=int, default=512, help="default is what the frontend sends")
    p.add_argument("--mode", choices=["default", "think"], default="default")
    p.add_argument("--max-minutes", type=float, default=None, help="stop cleanly after this long; rerun to resume")
    p.add_argument("--overlap", default=None, help="report from scripts/check_overlap.py")
    p.add_argument("--rescore", default=None, metavar="RESCORED_JSON",
                   help="no model: score the saved replies of --out again with the current rules and write RESCORED_JSON")
    a = p.parse_args()
    if a.rescore:
        only = [n.strip() for n in a.only.split(",") if n.strip()]
        print_table(rescore_summary(a.out, load_run_items(a.out, only), a.rescore))
        return
    run(weights_root=a.weights_root, out=a.out, sizes=parse_sizes(a.only, a.limit), seed=a.seed,
        temperature=a.temperature, top_k=a.top_k, max_tokens=a.max_tokens, mode=a.mode,
        max_minutes=a.max_minutes, overlap_path=a.overlap)


if __name__ == "__main__":
    main()
