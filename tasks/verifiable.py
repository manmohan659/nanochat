"""
Automatically checkable tasks for RL on reasoning and tool use.

Three pieces live here, all free of network access and of a model:

1) make_rows(split, n): generates varied tasks. Train and held-out rows use different
   wordings, different numbers and different invented entities, and some task families
   exist only in held-out.
2) CorpusSearchBackend: an offline web_search over the rows' own (invented) documents,
   so a search task can only be solved by searching, and rollouts cost nothing.
3) parse_rollout + score: grade the *tokens and masks* the Engine returned, not decoded
   text, so a model cannot forge a tool result by writing one itself.

Reward (see score):
    malformed or cut off                0
    wrong, no useful tool call          0
    wrong, but useful tool call(s)      up to 0.2   (only when the task needs a tool)
    right                               0.8 + up to 0.2 for good tool behaviour
"""

import ast
import json
import math
import random
import re
from dataclasses import dataclass, field

from nanochat.tools import CalculatorTool, SearchHit, ToolRegistry, WebSearchTool, parse_tool_call_payload, parse_tool_result_payload
from tasks.common import Task

CORRECT_REWARD = 0.8
TOOL_REWARD = 0.2
MAX_USEFUL_CALLS = 6 # more calls than this in one reply earns no tool credit

# Same prefix that production uses in thinking mode (and scripts/eval_suite_v2.py)
SYS_THINK = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. "
    "Think step by step inside <think>...</think> tags, "
    "then give your final answer after the closing tag."
)

# -----------------------------------------------------------------------------
# Offline search

WORD_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = set("a an and are at by did do does for from how in is it many much of on or that the there to was what when which who".split())

def _words(text):
    return [w for w in WORD_RE.findall(text.lower()) if w not in STOPWORDS]

class CorpusSearchBackend:
    """Ranks documents by summed inverse document frequency of the matching query words."""

    def __init__(self, docs):
        self.docs = list({d["url"]: d for d in docs}.values())
        self.index = {}
        for i, doc in enumerate(self.docs):
            for word in set(_words(doc["title"] + " " + doc["snippet"])):
                self.index.setdefault(word, []).append(i)

    def search(self, query, top_k):
        scores = {}
        for word in set(_words(query)):
            hits = self.index.get(word, [])
            for i in hits:
                scores[i] = scores.get(i, 0.0) + math.log(1 + len(self.docs) / len(hits))
        ranked = sorted(scores, key=lambda i: (-scores[i], i))[:top_k]
        return [SearchHit(url=self.docs[i]["url"], title=self.docs[i]["title"], snippet=self.docs[i]["snippet"]) for i in ranked]

def build_offline_registry(docs):
    """Built explicitly, so rollouts never reach a paid or live search API whatever is in the environment."""
    return ToolRegistry([CalculatorTool(), WebSearchTool(search_backend=CorpusSearchBackend(docs))])

# -----------------------------------------------------------------------------
# Parsing a rollout

SPECIALS = ["<|bos|>", "<|user_start|>", "<|user_end|>", "<|assistant_start|>", "<|assistant_end|>",
            "<|python_start|>", "<|python_end|>", "<|output_start|>", "<|output_end|>"]

@dataclass
class ToolUse:
    payload: str
    result: str | None = None # only ever filled from tokens that the Engine forced

@dataclass
class Rollout:
    calls: list = field(default_factory=list)
    final_text: str = "" # what follows the last tool result and the closing think tag
    problem: str | None = None # why the reply is malformed or cut off, None if it is well formed

def parse_rollout(tokenizer, tokens, masks, truncated):
    """
    tokens, masks: the generated part only. mask is 1 for tokens the model sampled and
    0 for tokens the Engine forced (tool results).
    """
    name_of = {tokenizer.encode_special(s): s for s in SPECIALS}
    rollout = Rollout()
    if truncated:
        rollout.problem = "truncated"
    def fail(reason):
        rollout.problem = rollout.problem or reason

    texts, buffer, state = [""], [], "text"
    for token, mask in zip(tokens, masks):
        special = name_of.get(token)
        if special is None:
            buffer.append(token)
        elif special == "<|python_start|>" and state == "text":
            texts[-1] += tokenizer.decode(buffer)
            buffer, state = [], "call"
        elif special == "<|python_end|>" and state == "call":
            rollout.calls.append(ToolUse(payload=tokenizer.decode(buffer)))
            buffer, state = [], "text"
        elif special == "<|output_start|>" and state == "text" and mask == 0 and rollout.calls:
            texts[-1] += tokenizer.decode(buffer)
            buffer, state = [], "result"
        elif special == "<|output_end|>" and state == "result" and mask == 0:
            rollout.calls[-1].result = tokenizer.decode(buffer)
            texts.append("")
            buffer, state = [], "text"
        elif special in ("<|output_start|>", "<|output_end|>") and mask == 1:
            fail("forged_tool_result")
        else:
            fail("misplaced_special_token")
    if state == "text":
        texts[-1] += tokenizer.decode(buffer)
    else:
        fail("unclosed_block")

    full_text = "\n".join(texts)
    if any(s in full_text for s in SPECIALS):
        fail("special_token_spelled_out")
    opens, closes = full_text.count("<think>"), full_text.count("</think>")
    if opens != closes or opens > 1 or full_text.find("</think>") < full_text.find("<think>"):
        fail("bad_think_tags")
    rollout.final_text = texts[-1].split("</think>")[-1].strip()
    if "<think>" in rollout.final_text:
        fail("bad_think_tags")
    if not rollout.final_text:
        fail("no_final_answer")
    return rollout

# -----------------------------------------------------------------------------
# Checking the answer

NUM_RE = re.compile(r"(?<![\w.])-?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\d])")
MARKERS = [re.compile(r"####\s*(.+)"), re.compile(r"\\boxed\{([^}]*)\}"), re.compile(r"answer(?:\s+is|:)\s*(.+)", re.IGNORECASE)]

def numbers_in(text):
    return [float(m.replace("$", "").replace(",", "")) for m in NUM_RE.findall(text)]

def _marked_answer(text):
    for marker in MARKERS:
        found = marker.findall(text)
        if found:
            return found[-1]
    return None

def _close(a, b, tol):
    return abs(a - b) <= tol + 1e-9

def is_correct(spec, final_text):
    """Exactly one candidate is taken from the reply, so listing many answers does not help."""
    marked = _marked_answer(final_text)
    if spec["kind"] == "number":
        ignore = spec.get("ignore", [])
        candidates = numbers_in(marked) if marked is not None else []
        if candidates:
            return _close(candidates[0], spec["answer"], spec["tol"])
        candidates = numbers_in(final_text)
        # numbers restated from the question ("45, which is 18% of 250") are not the answer
        candidates = [c for c in candidates if c not in ignore] or candidates
        return bool(candidates) and _close(candidates[-1], spec["answer"], spec["tol"])
    if spec["kind"] == "choice":
        sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", final_text) if s.strip()]
        segment = marked if marked is not None else (sentences[-1] if sentences else "")
        named = {c for c in spec["choices"] if re.search(rf"\b{re.escape(c)}\b", segment, re.IGNORECASE)}
        return named - set(spec.get("ignore", [])) == {spec["answer"]}
    raise ValueError(f"Unknown answer kind: {spec['kind']}")

# -----------------------------------------------------------------------------
# Checking the tool calls

def _does_arithmetic(expression):
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return any(isinstance(node, (ast.BinOp, ast.Call)) for node in ast.walk(tree))

def inspect_call(call):
    """Returns (succeeded, computed value or None, set of urls found)."""
    if call.result is None:
        return False, None, set()
    invocation = parse_tool_call_payload(call.payload)
    result = parse_tool_result_payload(call.result)
    if result is None: # legacy calculator calls return the bare number
        try:
            value = float(call.result)
        except ValueError:
            return False, None, set()
        return True, value if _does_arithmetic(invocation.arguments.get("expression", "")) else None, set()
    if not result.success or not isinstance(result.output, dict):
        return False, None, set()
    if result.tool_name == "calculator":
        # a bare number is not a computation, it only echoes what the model already wrote
        value = result.output.get("value")
        return True, value if _does_arithmetic(str(invocation.arguments.get("expression", ""))) else None, set()
    urls = {r.get("url") for r in result.output.get("results", [])}
    return bool(urls), None, urls

def tool_quality(spec, calls):
    """0..1: how well the tools were used, judged by what they returned and not by their number."""
    inspected = [inspect_call(call) for call in calls]
    if len(calls) > MAX_USEFUL_CALLS:
        return 0.0
    if spec["tool"] == "none":
        return float(not calls)
    if spec["tool"] == "optional":
        return float(all(ok for ok, _, _ in inspected))
    assert spec["tool"] == "required", spec["tool"]
    if spec["urls"]: # share of the needed documents that were actually retrieved
        found = set().union(*(urls for _, _, urls in inspected)) if inspected else set()
        return len(found & set(spec["urls"])) / len(spec["urls"])
    # some call has to have computed the answer or a listed step towards it
    values = [v for _, v, _ in inspected if v is not None]
    return float(any(_close(v, step, max(spec["tol"], 0.005)) for v in values for step in spec["steps"]))

def score(spec, rollout):
    """Returns a dict with the reward and the parts it is made of."""
    out = {"reward": 0.0, "correct": False, "tool_quality": 0.0, "num_calls": len(rollout.calls), "problem": rollout.problem}
    if rollout.problem is not None:
        return out
    out["correct"] = is_correct(spec, rollout.final_text)
    out["tool_quality"] = tool_quality(spec, rollout.calls)
    if out["correct"]:
        out["reward"] = CORRECT_REWARD + TOOL_REWARD * out["tool_quality"]
    elif spec["tool"] == "required":
        out["reward"] = TOOL_REWARD * out["tool_quality"]
    return out

# -----------------------------------------------------------------------------
# Task families. Each returns a dict with:
#   v: values for the wording, answer, and optionally decimals (default 0), steps, docs, choices, ignore,
#   expr: calculator expression(s) for the reference solution, or say: a reference solution in words

def _money(rng, lo, hi):
    return rng.randrange(lo * 4, hi * 4) / 4 # .00 .25 .50 .75

def percent_of(rng):
    p, n = rng.randrange(3, 97), rng.randrange(120, 9900)
    return dict(v=dict(p=p, n=n), answer=p * n / 100, decimals=2, expr=[f"{n}*{p}/100"])

def percent_change(rng):
    old = rng.randrange(40, 900)
    new = old + rng.randrange(5, 700)
    return dict(v=dict(old=old, new=new), answer=(new - old) / old * 100, decimals=2, expr=[f"({new}-{old})/{old}*100"])

def multiply(rng):
    a, b, c = rng.randrange(112, 989), rng.randrange(23, 989), rng.randrange(11, 999)
    return dict(v=dict(a=a, b=b, c=c), answer=a * b + c, steps=[a * b], expr=[f"{a}*{b}+{c}"])

def compound(rng):
    p, r, y = rng.randrange(5, 400) * 100, rng.randrange(2, 15), rng.randrange(2, 12)
    return dict(v=dict(p=p, r=r, y=y), answer=p * (1 + r / 100) ** y, decimals=2, expr=[f"compound_interest({p},{r},1,{y})"])

def loan_payment(rng):
    p, r, m = rng.randrange(20, 900) * 1000, rng.randrange(4, 16), rng.choice([24, 36, 60, 120, 180, 240, 300])
    g = (1 + r / 1200) ** m
    return dict(v=dict(p=p, r=r, m=m), answer=p * r / 1200 * g / (g - 1), decimals=2, expr=[f"emi({p},{r},{m})"])

def split_bill(rng):
    bill, tip, k = _money(rng, 30, 400), rng.choice([10, 12, 15, 18, 20, 22, 25]), rng.randrange(2, 9)
    total = bill * (1 + tip / 100)
    return dict(v=dict(bill=f"{bill:.2f}", tip=tip, k=k), answer=total / k, decimals=2, steps=[total, bill * tip / 100], expr=[f"{bill}*(1+{tip}/100)/{k}"])

def sale_price(rng):
    price, off, tax = _money(rng, 20, 900), rng.randrange(5, 60, 5), rng.randrange(4, 13)
    cut = price * (1 - off / 100)
    return dict(v=dict(price=f"{price:.2f}", off=off, tax=tax), answer=cut * (1 + tax / 100), decimals=2, steps=[cut], expr=[f"{price}*(1-{off}/100)*(1+{tax}/100)"])

def average(rng):
    xs = [rng.randrange(12, 480) for _ in range(rng.randrange(4, 8))]
    return dict(v=dict(xs=", ".join(map(str, xs))), answer=sum(xs) / len(xs), decimals=2, steps=[sum(xs)], expr=[f"({'+'.join(map(str, xs))})/{len(xs)}"])

def shopping(rng):
    a, b = rng.randrange(3, 25), rng.randrange(3, 25)
    x, y = rng.randrange(2, 40), rng.randrange(2, 40)
    c = rng.randrange(2, min(20, a * x))
    return dict(v=dict(a=a, b=b, x=x, y=y, c=c), answer=a * x + b * y - c, tool="optional",
                say=f"The first items cost {a} x {x} = {a*x} and the others {b} x {y} = {b*y}. That is {a*x + b*y}, and minus {c} it is {a*x + b*y - c}.")

def trip(rng):
    s1, t1, s2, t2 = rng.randrange(30, 90, 5), rng.randrange(2, 7), rng.randrange(30, 90, 5), rng.randrange(2, 7)
    return dict(v=dict(s1=s1, t1=t1, s2=s2, t2=t2), answer=s1 * t1 + s2 * t2, tool="optional",
                say=f"The first part is {s1} x {t1} = {s1*t1} and the second {s2} x {t2} = {s2*t2}. The total is {s1*t1 + s2*t2}.")

PEOPLE = "Asha Bilal Chloe Dev Elena Farid Grace Hugo Ines Jonas Kavya Liam Mira Noah Omar Priya Quinn Rosa Sam Tara Uma Victor Wen Yara Zane".split()
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

def ages(rng):
    a, b, c = rng.sample(PEOPLE, 3)
    n, k, d = rng.randrange(4, 19), rng.randrange(2, 5), rng.randrange(2, 12)
    return dict(v=dict(a=a, b=b, c=c, n=n, k=k, d=d), answer=n * k + d, tool="optional",
                say=f"{b} is {k} x {n} = {n*k}, so {a} is {n*k} + {d} = {n*k + d}.")

def neither(rng):
    both, only_a, only_b, none = rng.randrange(2, 15), rng.randrange(3, 20), rng.randrange(3, 20), rng.randrange(2, 20)
    return dict(v=dict(n=both + only_a + only_b + none, a=both + only_a, b=both + only_b, both=both), answer=none, tool="optional",
                say=f"At least one: {both + only_a} + {both + only_b} - {both} = {both + only_a + only_b}. That leaves {none}.")

def minutes_between(rng):
    start, length = rng.randrange(60, 480), rng.randrange(65, 235)
    clock = lambda t: f"{t // 60}:{t % 60:02d} pm"
    end = start + length
    ignore = [float(x) for t in (start, end) for x in (t // 60, t % 60)]
    return dict(v=dict(s=clock(start), e=clock(end)), answer=length, ignore=ignore, tool="optional",
                say=f"From {clock(start)} to {clock(end)} is {length} minutes.")

def weekday(rng):
    today, n = rng.randrange(7), rng.randrange(9, 95)
    if n % 7 == 0:
        n += 1
    answer = DAYS[(today + n) % 7]
    return dict(v=dict(day=DAYS[today], n=n), answer=answer, choices=DAYS, ignore=[DAYS[today]], tool="none",
                say=f"{n} days is {n // 7} weeks and {n % 7} days. So the day is {answer}.")

def ordering(rng):
    names = rng.sample(PEOPLE, 6)
    facts = [f"{names[i]} is taller than {names[i + 1]}." for i in range(5)]
    rng.shuffle(facts)
    k = rng.randrange(1, 5)
    place = ["tallest", "second tallest", "third tallest", "fourth tallest", "fifth tallest"][k]
    return dict(v=dict(facts=" ".join(facts), place=place), answer=names[k], choices=names, tool="none",
                say=f"From tallest to shortest: {', '.join(names)}.\nThe answer is {names[k]}.")

def remainder(rng):
    n, k = rng.randrange(400, 9000), rng.randrange(13, 97)
    if n % k == 0:
        n += 1
    return dict(v=dict(n=n, k=k), answer=n % k, expr=[f"{n}%{k}"])

def growth_rate(rng):
    a, y = rng.randrange(10, 400) * 10, rng.randrange(3, 11)
    b = a + rng.randrange(5, 300) * 10
    return dict(v=dict(a=a, b=b, y=y), answer=((b / a) ** (1 / y) - 1) * 100, decimals=2, expr=[f"cagr({a},{b},{y})"])

def sequence(rng):
    a, d, e = rng.randrange(2, 40), rng.randrange(3, 14), rng.randrange(1, 6)
    xs = [a]
    for i in range(5):
        xs.append(xs[-1] + d + i * e)
    return dict(v=dict(xs=", ".join(map(str, xs[:5]))), answer=xs[5], tool="none", say=f"The gaps grow by {e} each time, so the next number is {xs[5]}.")

# Invented places, so that the answer is not in any model's memory
ONSETS = "b br d dr f g gl h k kr l m n p pl qu r s sk st t th tr v w z".split()
VOWELS = "a e i o u ai ea oa".split()
ENDINGS = "dale mere ford holm wick stad vik mouth burg haven moor fell".split()
SUBJECTS = [ # (what it is called, what is asked, unit, low, high)
    ("the town of {}", "population", "people", 1200, 98000),
    ("the {} suspension bridge", "length", "metres", 210, 4900),
    ("the {} lighthouse", "number of steps", "steps", 110, 780),
    ("the {} museum", "yearly number of visitors", "visitors", 4100, 890000),
    ("the {} wind farm", "number of turbines", "turbines", 21, 460),
    ("Mount {}", "height", "metres", 900, 7900),
]

def _entity(rng, subject=None):
    name = (rng.choice(ONSETS) + rng.choice(VOWELS) + rng.choice(ONSETS) + rng.choice(VOWELS) + rng.choice(ENDINGS)).capitalize()
    called, asked, unit, lo, hi = subject or rng.choice(SUBJECTS)
    value = rng.randrange(lo, hi)
    title = called.format(name)
    title = title[0].upper() + title[1:]
    founded = rng.randrange(1650, 2010)
    doc = {"url": f"https://atlas.example/{name.lower()}", "title": title,
           "snippet": f"{title}: the {asked} is {value} {unit}. First recorded in {founded}."}
    return dict(name=name, called=called.format(name), asked=asked, unit=unit, value=value, doc=doc)

def lookup(rng):
    e = _entity(rng)
    return dict(v=dict(e=e["called"], asked=e["asked"]), answer=e["value"], docs=[e["doc"]], say=f"The {e['asked']} is {e['value']}.")

def lookup_difference(rng):
    subject = rng.choice(SUBJECTS)
    a, b = _entity(rng, subject), _entity(rng, subject)
    if a["value"] == b["value"]:
        return lookup_difference(rng)
    hi, lo = max(a["value"], b["value"]), min(a["value"], b["value"])
    return dict(v=dict(a=a["called"], b=b["called"], asked=a["asked"]), answer=hi - lo, docs=[a["doc"], b["doc"]], expr=[f"{hi}-{lo}"])

def lookup_percent(rng):
    e, p = _entity(rng), rng.randrange(3, 96)
    return dict(v=dict(e=e["called"], asked=e["asked"], p=p), answer=e["value"] * p / 100, decimals=2, docs=[e["doc"]], expr=[f"{e['value']}*{p}/100"])

# family: (function, share, training wordings, held-out wordings). No training wordings = held-out only.
FAMILIES = {
    "percent_of": (percent_of, 2, ["What is {p}% of {n}?", "Work out {p} percent of {n}.", "I need {p}% of {n}, exact please."], ["How much is {p}% out of {n}?"]),
    "percent_change": (percent_change, 2, ["A price went from {old} to {new}. What is the percent increase, to 2 decimals?", "Sales rose from {old} to {new}. By what percentage did they grow? Give 2 decimals."], ["Our user count climbed from {old} to {new}. Express the growth in percent with 2 decimals."]),
    "multiply": (multiply, 2, ["Compute {a} x {b} + {c}.", "What is {a} times {b}, plus {c}?", "A warehouse has {a} shelves with {b} boxes each, and {c} loose boxes. How many boxes is that?"], ["A printer makes {a} pages an hour for {b} hours, then {c} more pages. How many pages in all?"]),
    "compound": (compound, 1, ["I invest ${p} at {r}% interest compounded yearly for {y} years. What is it worth at the end, to the cent?", "What does ${p} grow to in {y} years at {r}% a year, compounded annually? Round to cents."], ["A savings account pays {r}% once a year. If I put in ${p} and wait {y} years, what is the balance, to the cent?"]),
    "loan_payment": (loan_payment, 1, ["What is the monthly payment on a {p} loan at {r}% annual interest over {m} months? Round to 2 decimals.", "Find the EMI for a loan of {p} at {r}% per year for {m} months, to 2 decimals."], ["I borrow {p} at {r}% yearly interest and repay in {m} equal monthly instalments. How big is each one, to 2 decimals?"]),
    "split_bill": (split_bill, 2, ["The bill is ${bill}. We add a {tip}% tip and split it between {k} people. How much does each pay, to the cent?", "{k} friends share a ${bill} dinner plus {tip}% tip equally. What is one share, to the cent?"], ["Dinner came to ${bill} before a {tip}% tip. Divided evenly by {k}, what does each person owe, to the cent?"]),
    "sale_price": (sale_price, 2, ["A coat costs ${price}. It is {off}% off, then {tax}% sales tax is added. What do I pay, to the cent?", "What is the final price of a ${price} item after a {off}% discount and then {tax}% tax? Round to cents."], ["A ${price} chair is marked down by {off}%, and the shop adds {tax}% tax at the till. What is the total, to the cent?"]),
    "average": (average, 1, ["What is the average of {xs}? Round to 2 decimals.", "Find the mean of these numbers, to 2 decimals: {xs}."], ["My scores were {xs}. What was my average score, to 2 decimals?"]),
    "shopping": (shopping, 2, ["I buy {a} notebooks at ${x} each and {b} pens at ${y} each, and use a ${c} coupon. What do I pay in dollars?", "A school orders {a} balls for ${x} apiece and {b} nets for ${y} apiece, with ${c} taken off. What is the total in dollars?"], ["{a} tickets cost ${x} each and {b} snacks cost ${y} each. After a ${c} voucher, how many dollars are due?"]),
    "trip": (trip, 2, ["A car drives {t1} hours at {s1} km/h, then {t2} hours at {s2} km/h. How many km does it cover?", "A train runs at {s1} mph for {t1} hours and at {s2} mph for {t2} more hours. How many miles is that?"], ["Someone sails {t1} hours at {s1} km/h and then {t2} hours at {s2} km/h. What distance in km do they travel?"]),
    "ages": (ages, 2, ["{c} is {n} years old. {b} is {k} times as old as {c}. {a} is {d} years older than {b}. How old is {a}?", "{a} is {d} years older than {b}, and {b} is {k} times the age of {c}. If {c} is {n}, how old is {a}?"], ["Take {c}'s age, {n}. Multiply it by {k} to get {b}'s age, and add {d} to that to get {a}'s. What age is {a}?"]),
    "neither": (neither, 2, ["In a class of {n}, {a} play chess, {b} play tennis and {both} do both. How many do neither?", "Of {n} guests, {a} had soup, {b} had salad and {both} had both. How many had neither?"], ["{n} people were asked: {a} own a cat, {b} own a dog, {both} own both. How many own no cat and no dog?"]),
    "minutes_between": (minutes_between, 1, ["How many minutes are there between {s} and {e}?", "A film starts at {s} and ends at {e}. How many minutes long is it?"], ["I left at {s} and got back at {e}. For how many minutes was I away?"]),
    "weekday": (weekday, 1, ["If today is {day}, what day of the week is it in {n} days?", "Today is {day}. Which weekday comes {n} days from now?"], ["The shop opened on a {day}. On what day of the week was it open for exactly {n} days?"]),
    "ordering": (ordering, 2, ["{facts} Who is the {place}?", "Read this: {facts} Name the {place} person."], ["Six friends compare heights. {facts} Which one is {place}?"]),
    "lookup": (lookup, 3, ["What is the {asked} of {e}?", "Search the web for {e} and tell me its {asked}.", "Can you find the {asked} of {e}?"], ["I am writing about {e}. Look up its {asked} for me."]),
    "lookup_difference": (lookup_difference, 2, ["Look up {a} and {b}. What is the difference in {asked}?", "By how much does the {asked} differ between {a} and {b}?"], ["Compare {a} with {b}: how far apart are they in {asked}?"]),
    "lookup_percent": (lookup_percent, 2, ["Find the {asked} of {e}, then tell me {p}% of it, to 2 decimals.", "What is {p}% of the {asked} of {e}? Give 2 decimals."], ["Take the {asked} of {e}. How much is {p}% of that figure, to 2 decimals?"]),
    "remainder": (remainder, 2, [], ["{n} eggs are packed in crates of {k}. How many eggs are left over?"]),
    "growth_rate": (growth_rate, 1, [], ["Revenue went from {a} to {b} over {y} years. What is the CAGR in percent, to 2 decimals?"]),
    "sequence": (sequence, 1, [], ["What number comes next: {xs}, ...?"]),
}

def _reference(task, spec):
    """A worked solution as a list of message parts, made by running the real tools."""
    parts = []
    registry = build_offline_registry(task.get("docs", []))
    def call(tool_name, arguments):
        result = registry.execute(tool_name, arguments)
        assert result.success, result.error
        parts.append({"type": "tool_call", "tool_name": tool_name, "arguments": arguments, "text": ""})
        parts.append({"type": "tool_result", "tool_name": tool_name, "output": result.output, "metadata": result.metadata, "text": ""})
    for doc in task.get("docs", []):
        call("web_search", {"query": doc["title"], "top_k": 1})
    for expression in task.get("expr", []):
        call("calculator", {"expression": expression})
    text = task.get("say") or f"The answer is {spec['answer']:.{task.get('decimals', 0)}f}."
    parts.append({"type": "text", "text": text})
    return parts

def make_rows(split, n, seed=0, think_share=0.25):
    """n rows for split 'train' or 'heldout'. Deterministic for a given (split, n, seed)."""
    assert split in ("train", "heldout"), split
    rng = random.Random(f"{split}-{seed}")
    names = [name for name, (_, share, train, _) in FAMILIES.items() for _ in range(share) if train or split == "heldout"]
    rows, seen = [], set()
    while len(rows) < n:
        family = names[len(rows) % len(names)]
        make, _, train_wordings, heldout_wordings = FAMILIES[family]
        task = make(rng)
        prompt = rng.choice(train_wordings if split == "train" else heldout_wordings).format(**task["v"])
        decimals = task.get("decimals", 0)
        docs = task.get("docs", [])
        # Split by hash, so the same numbers or the same place never appear on both sides
        keys = [d["url"] for d in docs] or [json.dumps([family, task["v"]], sort_keys=True)]
        sides = {"heldout" if random.Random(key).random() < 0.1 else "train" for key in keys}
        spec = {"id": f"{split}-{len(rows):05d}", "family": family, "tool": task.get("tool", "required"), "urls": [d["url"] for d in docs]}
        if "choices" in task:
            spec.update(kind="choice", answer=task["answer"], choices=task["choices"], ignore=task.get("ignore", []), tol=0, steps=[])
        else:
            answer = round(float(task["answer"]), decimals)
            prompt_numbers = sorted(set(numbers_in(prompt) + task.get("ignore", [])))
            spec.update(kind="number", answer=answer, tol=0.01 if decimals else 0.0, steps=[task["answer"]] + task.get("steps", []), ignore=prompt_numbers)
            if answer in prompt_numbers or answer == 0: # repeating the question must never be right
                continue
        if sides != {split} or seen & set(keys):
            continue
        seen.update(keys)
        user = f"{SYS_THINK}\n\n{prompt}" if rng.random() < think_share else prompt
        messages = [{"role": "user", "content": user}, {"role": "assistant", "content": _reference(task, spec)}]
        rows.append({"conversation": {"messages": messages}, "spec": spec, "docs": docs})
    return rows

# -----------------------------------------------------------------------------
# Tasks

class VerifiableTask(Task):
    """Rows from make_rows, or from a JSONL file of them."""

    def __init__(self, rows=None, filepath=None, **kwargs):
        super().__init__(**kwargs)
        if rows is None:
            with open(filepath, "r", encoding="utf-8") as f:
                rows = [json.loads(line) for line in f if line.strip()]
        self.rows = rows
        self.docs = [doc for row in rows for doc in row["docs"]]

    @property
    def eval_type(self):
        return "generative"

    def num_examples(self):
        return len(self.rows)

    def get_example(self, index):
        row = self.rows[index]
        return {"messages": row["conversation"]["messages"], "spec": row["spec"]}

class VerifiableGSM8K(Task):
    """GSM8K problems with the same reward as the other tasks. Wraps any GSM8K-style Task."""

    def __init__(self, gsm8k, **kwargs):
        super().__init__(**kwargs)
        self.gsm8k = gsm8k

    @property
    def eval_type(self):
        return "generative"

    def num_examples(self):
        return len(self.gsm8k)

    def get_example(self, index):
        conversation = self.gsm8k[index]
        solution = conversation["messages"][-1]["content"][-1]["text"]
        answer = float(solution.split("####")[-1].strip().replace(",", ""))
        spec = {"id": f"gsm8k-{index:05d}", "family": "gsm8k", "tool": "optional", "urls": [],
                "kind": "number", "answer": answer, "tol": 0.0, "steps": [], "ignore": []}
        return {"messages": conversation["messages"], "spec": spec}
