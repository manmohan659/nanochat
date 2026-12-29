#!/usr/bin/env python3
"""
Generate SFT rows that teach which kind of answer a question wants, and how to write it.

Formats and the rules for choosing them are in docs/answer-formats.md. The rows are built from
templates on this machine: no API key, no network, no cost. The same data is asked about in
different ways (chart, table, one number, "no chart please"), so the model has to read the
request and cannot learn "numbers mean chart".

Every value in an answer comes from the question. The figures themselves are random, so never
reuse them as facts. The formats never include arithmetic the model would have to do in its head.

  python -m scripts.gen_answer_formats --train-out formats_train.jsonl --val-out formats_val.jsonl
"""

from __future__ import annotations

import argparse
import json
import random

from scripts.answer_format_snippets import OTHER, PYTHON
from scripts.gen_joint_think_tool import SYS_JOINT, normalize_question, write_jsonl

# Keep in sync with services/chat-api/src/routes/messages.py _SYS_DEFAULT
SYS_DEFAULT = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)
THINK_SHARE = 0.4  # share of conversations in thinking mode

MONTHS = "Jan,Feb,Mar,Apr,May,Jun,Jul,Aug,Sep,Oct,Nov,Dec".split(",")
WEEK = "Mon,Tue,Wed,Thu,Fri,Sat,Sun".split(",")
YEARS = [str(y) for y in range(2012, 2027)]
QUARTERS = "Q1,Q2,Q3,Q4".split(",")
FRUIT = "Apples,Bananas,Mangoes,Oranges,Grapes,Guavas,Papayas,Pears,Plums,Kiwis".split(",")
SNACKS = "Samosa,Kachori,Pani puri,Bhel puri,Vada pav,Dosa,Idli,Pakora,Aloo tikki,Jalebi".split(",")
CITIES = "Pune,Jaipur,Kochi,Oslo,Lima,Cairo,Osaka,Lyon,Perth,Quito,Boston,Leeds,Nagpur,Turin".split(",")
TEAMS = "Design,Sales,Support,Engineering,Finance,Marketing,Legal,Research,Operations".split(",")
PEOPLE = "Asha,Ben,Chitra,Diego,Emma,Farid,Gita,Hugo,Isha,Jonas,Kavya,Liam,Meera,Noah,Priya,Rafael,Sara,Tariq".split(",")
SUBJECTS = "Maths,Physics,Chemistry,Biology,History,Geography,English,Art,Music,Computing".split(",")
PLANTS = "Basil,Mint,Tomato,Chilli,Coriander,Marigold,Fern,Aloe,Rosemary,Spinach".split(",")

# (what is measured, title, unit, label column, labels in order?, labels, low, high, decimals)
SERIES = [
    ("monthly rainfall", "Monthly rainfall", "mm", "Month", True, MONTHS, 0, 400, 0),
    ("average temperature", "Average temperature", "°C", "Month", True, MONTHS, -9, 41, 0),
    ("website visits", "Website visits", "", "Day", True, WEEK, 120, 9800, 0),
    ("steps I walked", "Steps walked", "", "Day", True, WEEK, 1500, 16000, 0),
    ("hours I slept", "Hours slept", "hours", "Day", True, WEEK, 4, 9, 1),
    ("our revenue", "Revenue", "$", "Quarter", True, QUARTERS, 900, 98000, 0),
    ("yearly sales", "Yearly sales", "units", "Year", True, YEARS, 200, 9900, 0),
    ("my weight", "Weight", "kg", "Month", True, MONTHS, 52, 95, 1),
    ("electricity use", "Electricity use", "kWh", "Month", True, MONTHS, 80, 640, 0),
    ("app downloads", "App downloads", "", "Month", True, MONTHS, 40, 7200, 0),
    ("village population", "Village population", "", "Year", True, YEARS, 800, 9400, 0),
    ("my running distance", "Running distance", "km", "Day", True, WEEK, 1, 18, 1),
    ("fruit sold at my stall", "Fruit sold", "kg", "Fruit", False, FRUIT, 3, 180, 0),
    ("snacks sold today", "Snacks sold", "", "Snack", False, SNACKS, 5, 240, 0),
    ("office headcount", "Office headcount", "people", "City", False, CITIES, 4, 460, 0),
    ("headcount by team", "Headcount by team", "people", "Team", False, TEAMS, 2, 90, 0),
    ("quiz scores", "Quiz scores", "points", "Name", False, PEOPLE, 8, 100, 0),
    ("exam marks", "Exam marks", "marks", "Subject", False, SUBJECTS, 31, 99, 0),
    ("plant heights", "Plant heights", "cm", "Plant", False, PLANTS, 4, 160, 1),
    ("books read this year", "Books read", "books", "Name", False, PEOPLE, 1, 52, 0),
    ("delivery times", "Delivery times", "minutes", "City", False, CITIES, 12, 75, 0),
    ("goals scored", "Goals scored", "", "Name", False, PEOPLE, 1, 31, 0),
    ("open support tickets", "Open support tickets", "", "Team", False, TEAMS, 1, 140, 0),
    ("average rent", "Average rent", "$", "City", False, CITIES, 240, 3200, 0),
]
SHARES = [
    ("my monthly budget", "Monthly budget", "Category", "Rent,Food,Travel,Savings,Bills,Fun,Health".split(",")),
    ("our traffic sources", "Traffic sources", "Source", "Search,Social,Email,Direct,Ads,Referrals".split(",")),
    ("how I spend my day", "How the day is spent", "Activity", "Sleep,Work,Family,Exercise,Meals,Reading,Chores".split(",")),
    ("the survey answers", "Survey answers", "Answer", "Yes,No,Maybe,No answer".split(",")),
    ("our energy mix", "Energy mix", "Source", "Coal,Solar,Wind,Hydro,Nuclear,Gas".split(",")),
    ("drink orders", "Drink orders", "Drink", "Chai,Coffee,Lassi,Juice,Water,Soda".split(",")),
    ("the browser share on our site", "Browser share", "Browser", "Chrome,Safari,Firefox,Edge,Other".split(",")),
]


# ---------------------------------------------------------------------------
# building blocks

def fence(lang: str, body: str) -> str:
    return f"```{lang}\n{body}\n```"


def chart(kind, title, unit, columns, rows) -> str:
    head = [f"type: {kind}", f"title: {title}"] + ([f"unit: {unit}"] if unit else [])
    return fence("chart", "\n".join(head + [" | ".join(map(str, r)) for r in [columns, *rows]]))


def table(columns, rows) -> str:
    lines = ["| " + " | ".join(map(str, r)) + " |" for r in [columns, ["---"] * len(columns), *rows]]
    return "\n".join(lines)


def card(title, facts) -> str:
    return fence("card", "\n".join([f"title: {title}"] + [f"{k}: {v}" for k, v in facts]))


def casual(rng, text: str) -> str:
    """Some people don't use capitals or full stops. Data keeps its capitals so it can be copied."""
    if rng.random() < 0.3 and not text[:2].isupper():
        text = text[0].lower() + text[1:].rstrip(".?")
    return text


def join_request(rng, ask: str, data: str) -> str:
    ask = casual(rng, ask)
    if "\n" in data:
        # One newline when the request comes last: normalize_question keys on the text after the last blank
        # line, and a bare "Put it in a table" key would make the mixer drop unrelated training rows.
        return f"{ask}\n\n{data}" if rng.random() < 0.7 else f"{data}\n{ask}"
    end = "" if ask[-1] in ".?:" else ":"
    return f"{ask} {data}" if ask[-1] in ".?" else f"{ask}{end} {data}"


def number(rng, low, high, decimals):
    return rng.randint(low, high) if not decimals else round(rng.uniform(low, high), decimals)


def show(value) -> str:
    return f"{value:g}" if isinstance(value, float) else str(value)


def write_data(rng, columns, rows) -> str:
    """The same rows, in one of the ways people type them."""
    if len(columns) == 2:
        style = rng.randrange(6)
        pairs = [(a, show(b)) for a, b in rows]
        if style == 0:
            return ", ".join(f"{a} {b}" for a, b in pairs)
        if style == 1:
            return ", ".join(f"{a}: {b}" for a, b in pairs)
        if style == 2:
            return "\n".join(f"{a} - {b}" for a, b in pairs)
        if style == 3:
            return "; ".join(f"{a} = {b}" for a, b in pairs)
        if style == 4:
            return ", ".join(f"{a} was {b}" for a, b in pairs[:-1]) + f" and {pairs[-1][0]} was {pairs[-1][1]}"
    elif rng.random() < 0.5:
        return "\n".join(f"{r[0]}: " + ", ".join(f"{c} {show(v)}" for c, v in zip(columns[1:], r[1:])) for r in rows)
    return "\n".join(",".join(show(cell) if not isinstance(cell, str) else cell for cell in r) for r in [columns, *rows])


def sample_series(rng):
    what, title, unit, column, ordered, labels, low, high, decimals = rng.choice(SERIES)
    n = rng.randint(3, min(9, len(labels)))
    if ordered:
        start = rng.randint(0, len(labels) - n)
        picked = labels[start : start + n]
    else:
        picked = rng.sample(labels, n)
    # different values, so "which is highest" has one answer
    values = set()
    while len(values) < n:
        values.add(number(rng, low, high, decimals))
    values = list(values)
    rng.shuffle(values)
    return {"what": what, "title": title, "unit": unit, "column": column, "ordered": ordered, "rows": list(zip(picked, values)), "spec": (low, high, decimals)}


def amount(value, unit) -> str:
    if unit == "$":
        return f"${show(value)}"
    return f"{show(value)}{unit}" if unit == "°C" else f"{show(value)} {unit}".strip()


def extremes(s) -> str:
    top, bottom = max(s["rows"], key=lambda r: r[1]), min(s["rows"], key=lambda r: r[1])
    return f"The highest is {top[0]} at {amount(top[1], s['unit'])} and the lowest is {bottom[0]} at {amount(bottom[1], s['unit'])}."


def yours(what) -> str:
    return what.replace("my ", "your ").replace("our ", "your ").replace(" I ", " you ")


def turn(question, thought, answer, kind, note=""):
    """note is a remark on the data. It is only added in thinking mode, where the model worked it out first."""
    return {"question": question, "thought": thought, "answer": answer, "kind": kind, "note": note}


# ---------------------------------------------------------------------------
# single turns; each returns turn(...)

LINE_ASKS = [
    "Plot {what}", "Draw a line chart of {what}", "Show me the trend in {what}", "How has {what} changed over time?", "Graph {what} for me",
    "Can you visualise {what}?", "I want to see how {what} moved", "Make a graph from {what}", "Chart {what} please", "Is {what} going up or down? Show it on a chart.",
]
BAR_ASKS = [
    "Make a bar chart of {what}", "Compare {what} visually", "Show {what} as bars", "Chart {what}", "Can you graph {what}?", "Plot {what} so I can compare them",
    "I need a chart of {what} for a slide", "Give me a visual of {what}", "Draw {what} as a bar graph", "Visualise {what}",
]
PIE_ASKS = [
    "Show {what} as a pie chart", "What share does each part of {what} take? Show it.", "Pie chart of {what} please", "Show the split of {what}",
    "Visualise how {what} breaks down", "Draw the proportions of {what}", "How is {what} divided up? Make a chart.",
]
TABLE_ASKS = [
    "Put {what} in a table", "Make a table of {what}", "Tidy {what} into rows and columns", "Turn {what} into a table", "Can I get {what} in table form?",
    "Format {what} as a table please", "Lay out {what} in a neat table", "Table for {what}",
]
ASK_FOR_DATA = [
    ("Make a chart of {what}.", "chart"), ("Plot {what} for me.", "chart"), ("Can you graph {what}?", "chart"), ("Draw a bar chart of {what}.", "chart"),
    ("Put {what} in a table.", "table"), ("I need a table of {what}.", "table"),
]


def chart_turn(rng):
    s = sample_series(rng)
    kind = "line" if s["ordered"] else "bar"
    ask = rng.choice(LINE_ASKS if s["ordered"] else BAR_ASKS)
    why = f"{s['column']}s run in order, so a line chart shows the change." if s["ordered"] else "These are separate things to compare by size, so a bar chart fits."
    if s["ordered"] and rng.random() < 0.15:  # an explicit request beats the default
        ask, kind, why = "Make a bar chart of {what}", "bar", "They asked for bars, so I will use a bar chart."
    data = write_data(rng, [s["column"], s["title"]], s["rows"])
    block = chart(kind, s["title"], s["unit"], [s["column"], s["title"]], [(a, show(b)) for a, b in s["rows"]])
    return turn(join_request(rng, ask.format(what=s["what"]), data), f"They want to see {s['what']}. {why} {extremes(s)}",
                f"Here is a {kind} chart of {yours(s['what'])}.\n\n{block}", "chart", note=extremes(s))


def multi_chart_turn(rng):
    s = sample_series(rng)
    names = rng.sample(CITIES if s["column"] != "City" else PEOPLE, rng.randint(2, 3))
    low, high, decimals = s["spec"]
    rows = [(label, *[number(rng, low, high, decimals) for _ in names]) for label, _ in s["rows"][:6]]
    columns = [s["column"], *names]
    kind = "line" if s["ordered"] else "bar"
    topic = s["title"].lower()
    ask = rng.choice(["Plot {t} for {n}", "Compare {t} for {n} on one chart", "Graph {t}, {n} together", "Show {t} for {n} in a chart"]).format(t=topic, n=" and ".join(names) if len(names) == 2 else ", ".join(names[:-1]) + " and " + names[-1])
    block = chart(kind, s["title"], s["unit"], columns, [(r[0], *map(show, r[1:])) for r in rows])
    return turn(join_request(rng, ask, write_data(rng, columns, rows)), f"There are {len(names)} sets of numbers over the same labels, so one {kind} chart with a series for each works best.",
                f"Here is a {kind} chart of {topic} with one series for each name.\n\n{block}", "chart")


def pie_turn(rng):
    what, title, column, labels = rng.choice(SHARES)
    n = rng.randint(3, min(6, len(labels)))
    cuts = sorted(rng.sample(range(1, 50), n - 1))
    parts = [2 * (b - a) for a, b in zip([0, *cuts], [*cuts, 50])]
    rows = list(zip(rng.sample(labels, n), parts))
    data = write_data(rng, [column, "Percent"], rows) if rng.random() < 0.5 else ", ".join(f"{a} {b}%" for a, b in rows)
    block = chart("pie", title, "%", [column, "Percent"], rows)
    return turn(join_request(rng, rng.choice(PIE_ASKS).format(what=what), data), "These are parts of one whole that add up to 100, so a pie chart shows the split.",
                f"Here is the split.\n\n{block}", "chart")


def table_turn(rng):
    s = sample_series(rng)
    column = s["title"] + (f" ({s['unit']})" if s["unit"] else "")
    data = write_data(rng, [s["column"], s["title"]], s["rows"])
    return turn(join_request(rng, rng.choice(TABLE_ASKS).format(what=s["what"]), data), "They asked for a table, so I will copy each value into its own row.",
                table([s["column"], column], [(a, show(b)) for a, b in s["rows"]]), "table")


def records_turn(rng):
    """Several things with several text attributes: a table without being asked for one."""
    topic, column, names, fields = rng.choice([
        ("phones", "Phone", ["Nova X", "Pixelo 5", "Orbit S", "Lumen 3", "Tara One"], {"Price": lambda: f"${rng.randint(120, 1400)}", "Battery": lambda: f"{rng.randint(30, 60) * 100} mAh", "Storage": lambda: f"{rng.choice([64, 128, 256, 512])} GB"}),
        ("flats", "Flat", ["Hill View", "Lake Road", "Station Lane", "Park Street", "Old Mill"], {"Rent": lambda: f"${rng.randint(400, 3000)}", "Bedrooms": lambda: str(rng.randint(1, 4)), "Pets": lambda: rng.choice(["Yes", "No"])}),
        ("job offers", "Company", ["Bluefin", "Corelane", "Daybreak", "Northstar", "Pinecone Labs"], {"Salary": lambda: f"${rng.randint(50, 190)},000", "Remote": lambda: rng.choice(["Yes", "No", "Partly"]), "Leave": lambda: f"{rng.randint(12, 35)} days"}),
        ("laptops", "Laptop", ["Zen 14", "Aero 13", "Forge 16", "Slate 15", "Mono 14"], {"Price": lambda: f"${rng.randint(400, 2600)}", "Memory": lambda: f"{rng.choice([8, 16, 32])} GB", "Weight": lambda: f"{rng.randint(9, 25) / 10} kg"}),
        ("courses", "Course", ["Intro to Python", "Data Basics", "Web Design", "Statistics", "Machine Learning"], {"Length": lambda: f"{rng.randint(3, 16)} weeks", "Level": lambda: rng.choice(["Beginner", "Intermediate", "Advanced"]), "Cost": lambda: rng.choice(["Free", f"${rng.randint(20, 400)}"])}),
        ("hotels", "Hotel", ["Sea Pearl", "The Banyan", "City Nest", "Hilltop Inn", "Garden Court"], {"Price": lambda: f"${rng.randint(35, 320)}", "Rating": lambda: f"{rng.randint(30, 50) / 10}", "Breakfast": lambda: rng.choice(["Included", "Extra"])}),
        ("tasks", "Task", ["Write tests", "Fix login", "Update docs", "Plan launch", "Review budget"], {"Owner": lambda: rng.choice(PEOPLE), "Due": lambda: f"{rng.randint(1, 28)} {rng.choice(MONTHS)}", "Status": lambda: rng.choice(["Done", "In progress", "Not started"])}),
    ])
    picked, keys = rng.sample(names, rng.randint(2, 4)), list(fields)
    rows = [(name, *[fields[k]() for k in keys]) for name in picked]
    if rng.random() < 0.5:
        data = "\n".join(f"{r[0]}: " + ", ".join(f"{k.lower()} {v}" for k, v in zip(keys, r[1:])) for r in rows)
    else:
        data = " ".join(f"{r[0]} has " + ", ".join(f"{k.lower()} {v}" for k, v in zip(keys, r[1:])) + "." for r in rows)
    ask = rng.choice([f"Compare these {topic} for me", f"Help me compare the {topic} side by side", f"I'm looking at these {topic}, line them up for me", f"Organise these {topic} so I can scan them", f"Which details differ between these {topic}? Lay them out"])
    return turn(join_request(rng, ask, data), f"There are {len(rows)} {topic} with the same {len(keys)} details each. A table puts matching details in one column.",
                f"Here are the {topic} side by side.\n\n{table([column, *keys], rows)}", "table")


def card_turn(rng):
    p, hour = rng.choice(PEOPLE), rng.randint(1, 11)
    time = f"{hour}:{rng.choice(['00', '15', '30', '45'])} {rng.choice(['am', 'pm'])}"
    day = f"{rng.randint(1, 28)} {rng.choice(MONTHS)}"
    city = rng.choice(CITIES)
    name, noun, text, facts = rng.choice([
        lambda: ((t := rng.choice(["Team offsite", "Budget review", "Design workshop", "Launch party", "Book club"])), "event",
                 f"The {t.lower()} is on {day} at {time} in {city}. {p} is hosting and there are {(n := rng.randint(6, 90))} seats.",
                 [("Date", day), ("Time", time), ("Place", city), ("Host", p), ("Seats", n)]),
        lambda: ((t := f"Flight to {city}"), "trip",
                 f"My flight to {city} leaves on {day} at {time} from gate {(g := rng.choice('ABCD') + str(rng.randint(1, 40)))}, seat {(s := str(rng.randint(1, 38)) + rng.choice('ABCDEF'))}, booking code {(c := ''.join(rng.choices('BCDFGHJKLMNPQRSTVWXZ', k=5)))}.",
                 [("Date", day), ("Departs", time), ("Gate", g), ("Seat", s), ("Booking code", c)]),
        lambda: ((t := rng.choice(SNACKS)), "recipe",
                 f"This {t.lower()} recipe serves {(n := rng.randint(2, 8))}, takes {(m := rng.randint(3, 18) * 5)} minutes, is {(l := rng.choice(['easy', 'medium', 'hard']))} to make and costs about ${(c := rng.randint(2, 20))}.",
                 [("Serves", n), ("Time", f"{m} minutes"), ("Difficulty", l.capitalize()), ("Cost", f"${c}")]),
        lambda: ((t := rng.choice(["Nova X phone", "Zen 14 laptop", "Aero headphones", "Forge drill", "Lumen lamp"])), "product",
                 f"I ordered the {t} for ${(c := rng.randint(20, 1900))} on {day}. It has a warranty of {(w := rng.randint(1, 5))} year{'s' if w > 1 else ''} and the order number is {(o := rng.randint(10000, 99999))}.",
                 [("Price", f"${c}"), ("Ordered", day), ("Warranty", f"{w} year{'s' if w > 1 else ''}"), ("Order number", o)]),
        lambda: ((t := p), "contact",
                 f"{p} works in {(d := rng.choice(TEAMS)).lower()} in {city}, joined in {(y := rng.randint(2012, 2026))} and is on extension {(e := rng.randint(100, 999))}.",
                 [("Team", d), ("City", city), ("Joined", y), ("Extension", e)]),
    ])()
    ask = rng.choice([f"Pull out the key details of this {noun}", f"Make a quick summary card for this {noun}", f"Give me the {noun} details at a glance", "Turn this into a card", "Just the key facts from this please", "Summarise this so I can check it quickly"])
    return turn(join_request(rng, ask, text), f"This is one {noun} with a few separate details, so a card is easiest to scan. I will copy each detail exactly.", card(name, facts), "card")


def code_turn(rng, pool):
    question, plan, lang, code = pool.pop()
    return turn(question, f"They want working code. {plan}", f"{plan}\n\n{fence(lang, code)}", "code")


def code_pool(rng):
    pool = [(q, plan, "python", code) for questions, plan, code, _ in PYTHON for q in questions]
    pool += [(q, plan, lang, code) for questions, plan, lang, code in OTHER for q in questions]
    for questions, _, code, _ in PYTHON:
        if code.count("\n") < 2:
            continue
        flat = "\n".join(line.strip() for line in code.splitlines())
        for ask in ("Fix the indentation in this code", "The spacing got lost when I pasted this, can you indent it properly?", "This gives an IndentationError. Fix it."):
            pool.append((f"{ask}\n\n{fence('python', flat)}", "The code lost its indentation. Each block body goes four spaces in, and nested blocks go in further.", "python", code))
    rng.shuffle(pool)
    return pool


def json_turn(rng):
    record = {"name": rng.choice(PEOPLE), "city": rng.choice(CITIES), "active": rng.random() < 0.5, "score": rng.randint(1, 999)}
    if rng.random() < 0.7:
        record["tags"] = rng.sample(["new", "vip", "staff", "trial", "remote"], rng.randint(1, 3))
    if rng.random() < 0.6:
        record["order"] = {"id": rng.randint(1000, 9999), "item": rng.choice(SNACKS), "paid": rng.random() < 0.5}
    if rng.random() < 0.5:
        ask = rng.choice(["Format this JSON", "Pretty print this JSON", "Indent this JSON properly", "Make this JSON readable"])
        return turn(join_request(rng, ask, json.dumps(record, separators=(",", ":"))), "Same data, two spaces of indentation for each level.", fence("json", json.dumps(record, indent=2)), "code")
    flat = {k: v for k, v in record.items() if not isinstance(v, (list, dict))}
    ask = rng.choice(["Turn this into JSON", "Write this as a JSON object", "Convert to JSON"])
    text = f"name {flat['name']}, city {flat['city']}, active {'yes' if flat['active'] else 'no'}, score {flat['score']}"
    return turn(join_request(rng, ask, text), "Text goes in quotes, numbers do not, and yes or no becomes true or false.", fence("json", json.dumps(flat, indent=2)), "code")


def sql_turn(rng):
    thing, label, value = rng.choice([("orders", "city", "total"), ("sales", "product", "amount"), ("payments", "customer", "amount"), ("visits", "page", "views"), ("tickets", "team", "hours")])
    n = rng.randint(3, 25)
    if rng.random() < 0.5:
        return turn(casual(rng, f"Write SQL for the top {n} {label} values by total {value} in the {thing} table."), f"Group by {label}, add up {value}, sort from high to low and keep {n}.",
                    fence("sql", f"SELECT {label}, SUM({value}) AS total_{value}\nFROM {thing}\nGROUP BY {label}\nORDER BY total_{value} DESC\nLIMIT {n};"), "code")
    limit = rng.randint(10, 900)
    return turn(casual(rng, f"SQL query to get {thing} where {value} is above {limit}, newest first by created_at."), f"Filter on {value}, then sort by created_at from newest to oldest.",
                fence("sql", f"SELECT *\nFROM {thing}\nWHERE {value} > {limit}\nORDER BY created_at DESC;"), "code")


STEPS = [
    ("make masala chai", ["Boil one cup of water with crushed ginger and cardamom.", "Add two teaspoons of tea and simmer for two minutes.", "Pour in one cup of milk and bring it back to a boil.", "Sweeten, strain and serve."]),
    ("change a flat tyre", ["Park on level ground and put on the handbrake.", "Loosen the wheel nuts slightly, then jack up the car.", "Remove the nuts and swap the wheel for the spare.", "Hand-tighten the nuts and lower the car.", "Tighten the nuts firmly in a star pattern."]),
    ("repot a plant", ["Pick a pot one size larger, with holes in the bottom.", "Slide the plant out and loosen the roots.", "Set it on fresh soil at the same depth as before.", "Fill around it, press lightly and water well."]),
    ("set up a new GitHub repository", ["Sign in and choose New repository.", "Give it a name and pick public or private.", "Create it and copy the address.", "Run git clone with that address on your computer.", "Add your files, commit them and push."]),
    ("clean a keyboard", ["Unplug it or switch it off.", "Turn it over and tap out the crumbs.", "Blow between the keys with compressed air.", "Wipe the keys with a slightly damp cloth.", "Let it dry before you use it."]),
    ("write a cover letter", ["Name the job and say why you want it.", "Pick two requirements from the advert.", "Give one real example of your work for each.", "Close with a thank you and your contact details.", "Read it aloud and cut anything extra."]),
    ("make a paper plane", ["Fold a sheet in half lengthwise and open it again.", "Fold the two top corners in to the centre line.", "Fold the new slanted edges in to the centre line.", "Fold the plane in half with the folds outside.", "Fold each wing down level with the body."]),
    ("cook plain rice", ["Rinse one cup of rice until the water is clear.", "Add one and a half cups of water and a pinch of salt.", "Bring it to a boil, then cover and turn the heat low.", "Cook for 12 minutes without lifting the lid.", "Rest it for 5 minutes and fluff with a fork."]),
    ("back up a phone", ["Connect to Wi-Fi and plug the phone in.", "Open Settings and find the backup option.", "Turn on backup and choose what to include.", "Start a backup and wait for it to finish.", "Check the date of the last backup."]),
    ("plan a week of meals", ["Check what you already have.", "Choose five dinners that share ingredients.", "Write a shopping list for what is missing.", "Cook one large dish for leftovers.", "Keep one evening free for a change of plan."]),
]


def steps_turn(rng):
    task, steps = rng.choice(STEPS)
    ask = rng.choice(["What are the steps to {t}?", "Give me step by step instructions to {t}.", "Walk me through how to {t}.", "I've never had to {t}. What do I do first, second and so on?", "Steps to {t}?"])
    if rng.random() < 0.35:
        n = rng.randint(3, len(steps))
        return turn(casual(rng, f"Give me only the first {n} steps to {task}."), f"The order matters, so a numbered list fits, and they want {n} steps.", "\n".join(f"{i}. {s}" for i, s in enumerate(steps[:n], 1)), "steps")
    return turn(casual(rng, ask.format(t=task)), "The order matters here, so a numbered list fits.", "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)), "steps")


def outline_turn(rng):
    groups = rng.sample([("Fruit", FRUIT), ("Snacks", SNACKS), ("Teams", TEAMS), ("Subjects", SUBJECTS), ("Plants", PLANTS), ("Cities", CITIES), ("People", PEOPLE)], rng.randint(2, 4))
    picked = [(name, rng.sample(items, rng.randint(2, 4))) for name, items in groups]
    data = "; ".join(f"{name}: {', '.join(items)}" for name, items in picked)
    ask = rng.choice(["Make a nested list from this", "Turn this into bullets with sub-bullets", "Write this as an outline", "Group these as an indented list"])
    body = "\n".join(f"- {name}\n" + "\n".join(f"  - {item}" for item in items) for name, items in picked)
    return turn(join_request(rng, ask, data), "Each group is a bullet, and its items sit two spaces further in.", body, "bullets")


def plain_data_turn(rng):
    """Same data as the charts, but the question wants one fact."""
    s = sample_series(rng)
    data = write_data(rng, [s["column"], s["title"]], s["rows"])
    top, bottom = max(s["rows"], key=lambda r: r[1]), min(s["rows"], key=lambda r: r[1])
    label, value = rng.choice(s["rows"])
    noun = s["column"].lower()
    ask, thought, answer = rng.choice([
        (f"Which {noun} has the highest number here?", f"They want one {noun}. The largest value is {show(top[1])}, for {top[0]}. A sentence is enough.", f"{top[0]} is the highest, at {amount(top[1], s['unit'])}."),
        (f"Which {noun} is lowest?", f"They want one {noun}. The smallest value is {show(bottom[1])}, for {bottom[0]}. A sentence is enough.", f"{bottom[0]} is the lowest, at {amount(bottom[1], s['unit'])}."),
        (f"What is the figure for {label}? Just the number please.", f"They want one number. {label} is {show(value)}.", show(value)),
        (f"Which {noun} is highest? No chart needed.", f"They don't want a chart. The largest value is {show(top[1])}, for {top[0]}.", f"{top[0]}, at {amount(top[1], s['unit'])}."),
        (f"In one sentence, what stands out in {s['what']}?", f"They want one sentence. {extremes(s)}", extremes(s)),
    ])
    return turn(join_request(rng, ask, data), thought, answer, "plain")


PLAIN = [
    ("What is a pie chart used for?", "A pie chart shows how a whole is split into parts, such as how a budget is divided. It works best with a few parts that add up to 100%."),
    ("When should I use a bar chart instead of a line chart?", "Use a bar chart to compare separate things, such as sales by shop. Use a line chart when the labels run in order, such as months, and you care about the change."),
    ("What does a scatter plot show?", "A scatter plot shows how two measurements relate. Each point is one item, and a pattern in the points suggests a link between the two."),
    ("What is a table in a database?", "A database table stores records of one kind. Each row is a record, and each column holds one detail about it, such as a name or a date."),
    ("What does the word chart mean?", "A chart is a picture of data, such as bars or a line. The word can also mean a map used by sailors."),
    ("What is source code?", "Source code is the text a programmer writes to tell a computer what to do. It is translated into instructions the machine can run."),
    ("Is Python hard to learn?", "Python is one of the easier languages to start with, because its syntax is short and readable. Getting good at it still takes regular practice."),
    ("Why does indentation matter in Python?", "Python uses indentation to know which lines belong to a block, such as the body of a loop. Wrong indentation changes what the program does or stops it from running."),
    ("What is JSON?", "JSON is a text format for data. It stores names and values in a way that both people and programs can read, so many web services use it."),
    ("What is SQL used for?", "SQL is a language for working with databases. You use it to find, add, change and delete records."),
    ("Can you make charts?", "Yes. Give me the numbers and what they stand for, and I'll draw a bar, line or pie chart."),
    ("What can you show me besides text?", "I can show charts, tables, cards with key details, numbered steps and formatted code. Tell me what you need, or send the data and I'll pick one."),
    ("Do you prefer tables or charts?", "It depends on the question. A table is better for reading exact values, and a chart is better for seeing a pattern."),
    ("hi", "Hi! What can I help you with?"),
    ("hello there", "Hello! What would you like to do today?"),
    ("thanks, that helps", "You're welcome!"),
    ("good morning", "Good morning! How can I help?"),
    ("Tell me something nice.", "You showed up and asked a question, and that is how most good things start."),
    ("I'm feeling tired today.", "I'm sorry you're worn out. A short walk, some water and an early night can help. Do you want to talk about what is draining you?"),
    ("What does average mean?", "The average is the total divided by how many values there are. For 2, 4 and 6 it is 4."),
    ("What is a trend?", "A trend is the general direction of something over time, such as sales that rise most months even if a few months dip."),
    ("Is a tomato a fruit?", "Yes, botanically it is a fruit, because it grows from a flower and holds seeds. Cooks usually treat it as a vegetable."),
    ("What is a recipe card?", "A recipe card is a small card with the ingredients and steps for one dish, kept so it is easy to find while cooking."),
    ("What is projectile motion?", "Projectile motion is the curved path of something thrown or launched, when gravity is the main force on it. A kicked football is an everyday example."),
    ("What is a parabola?", "A parabola is a U-shaped curve, such as the graph of y = x^2. The path of a thrown ball is close to one."),
    ("Why is compound interest powerful?", "Because you earn interest on the interest already added, so growth speeds up the longer you leave the money alone."),
    ("What does slope mean?", "Slope is how steep a line is: how far it goes up or down for each step to the right."),
    ("What is a spreadsheet good for?", "A spreadsheet is good for lists and calculations that change, such as a budget. It updates totals for you when a number changes."),
]

# (topic, columns, rows). Stable general knowledge only.
KNOWLEDGE_TABLES = [
    ("Python, JavaScript and C", ["Language", "Typing", "Runs through", "Often used for"], [["Python", "Dynamic", "Interpreter", "Data work and scripts"], ["JavaScript", "Dynamic", "Browser or Node.js", "Web pages"], ["C", "Static", "Compiler", "Operating systems"]]),
    ("solids, liquids and gases", ["State", "Shape", "Volume"], [["Solid", "Fixed", "Fixed"], ["Liquid", "Takes the container's", "Fixed"], ["Gas", "Fills the container", "Fills the container"]]),
    ("cats and dogs as pets", ["Point", "Cats", "Dogs"], [["Daily walks", "Not needed", "Needed"], ["Time alone", "Cope well", "Need company"], ["Training", "Harder", "Easier"]]),
    ("buses, trains and planes", ["Transport", "Speed", "Cost", "Best for"], [["Bus", "Slow", "Low", "Short trips"], ["Train", "Medium", "Medium", "City to city"], ["Plane", "Fast", "High", "Long distances"]]),
    ("SSDs and hard drives", ["Point", "SSD", "Hard drive"], [["Speed", "Fast", "Slower"], ["Moving parts", "None", "Spinning disks"], ["Price per GB", "Higher", "Lower"]]),
    ("lists, tuples and sets in Python", ["Type", "Ordered", "Can change", "Allows duplicates"], [["List", "Yes", "Yes", "Yes"], ["Tuple", "Yes", "No", "Yes"], ["Set", "No", "Yes", "No"]]),
    ("Mercury, Earth and Jupiter", ["Planet", "Type", "Moons"], [["Mercury", "Rocky", "None"], ["Earth", "Rocky", "1"], ["Jupiter", "Gas giant", "Dozens"]]),
    ("electric and petrol cars", ["Point", "Electric", "Petrol"], [["Fuel", "Electricity", "Petrol"], ["Exhaust fumes", "None", "Yes"], ["Refuelling", "Slower", "Faster"]]),
    ("tea, coffee and lassi", ["Drink", "Made from", "Caffeine"], [["Tea", "Tea leaves", "Some"], ["Coffee", "Coffee beans", "More"], ["Lassi", "Yogurt", "None"]]),
    ("TCP and UDP", ["Point", "TCP", "UDP"], [["Delivery", "Guaranteed", "Not guaranteed"], ["Order", "Kept", "Not kept"], ["Overhead", "Higher", "Lower"]]),
]


def knowledge_rows():
    for topic, columns, rows in KNOWLEDGE_TABLES:
        for ask in (f"Compare {topic}.", f"Give me a side by side comparison of {topic}.", f"How do {topic} compare on the main points?"):
            yield turn(ask, f"This compares {'several' if len(rows) > 2 else 'a few'} things on the same points, so a table fits.", table(columns, rows), "table")
    for question, answer in PLAIN:
        yield turn(question, "This is a simple question or message. A short plain answer is best.", answer, "plain")


PLAY = ["Let me play with {t}.", "Can I try {t} myself?", "Show me {t} so I can change the numbers.", "Simulate {t}.", "Make {t} interactive.", "I want to see {t} move.", "Give me something hands-on for {t}.", "Show me how {t} works, with sliders."]


def signed(value) -> str:
    return f"{'-' if value < 0 else '+'} {show(abs(value))}"


def widget_turn(rng):
    """The UI draws the widget and does the maths. The model picks one and copies the numbers it was given."""
    kind = rng.choice(["projectile", "toss", "line", "quadratic", "interest"])
    fields, ri = {}, rng.randint
    given = rng.random() < 0.75
    if kind == "projectile":
        topic, press = rng.choice(["throwing a ball", "a ball being launched", "projectile motion", "a cannonball in flight"]), "Move the sliders and launch the ball to see its path."
        takeaway = "The path is a curve called a parabola, and with no air a launch at 45 degrees goes furthest on level ground."
        if given:
            fields = {"speed": ri(2, 90), "angle": ri(6, 85)}
            topic += f" at {fields['speed']} m/s and {fields['angle']} degrees"
            if rng.random() < 0.3:
                fields["gravity"], place = rng.choice([(1.6, "on the Moon"), (3.7, "on Mars"), (24.8, "on Jupiter")])
                topic += f" {place}, where gravity is {fields['gravity']}"
    elif kind == "toss":
        topic, press = rng.choice(["tossing a ball inside a moving train", "a ball thrown straight up on a train", "how a toss looks from the train and from the platform"]), "Toss the ball, then switch between the train and the platform view."
        takeaway = "On the train the ball goes straight up and down. From the platform it follows a curve, because it keeps the train's forward speed."
        if given:
            fields = {"train_speed": ri(1, 60), "throw_speed": ri(1, 15)}
            topic += f", train at {fields['train_speed']} m/s and throw at {fields['throw_speed']} m/s"
    elif kind == "line":
        topic, press, takeaway = "a straight line graph", "Drag a and b to change the line.", "The number a sets how steep the line is, and b sets where it crosses the y axis."
        if given:
            fields = {"a": rng.choice([n for n in range(-10, 11) if n not in (0, 1, -1)]), "b": rng.choice([n for n in range(-20, 21) if n])}
            topic = rng.choice(["y = {e}", "the graph of y = {e}", "the line y = {e}"]).format(e=f"{fields['a']}x {signed(fields['b'])}")
    elif kind == "quadratic":
        topic, press, takeaway = rng.choice(["a parabola", "a quadratic curve"]), "Drag a, b and c to change the curve.", "The curve opens upward when a is positive and downward when a is negative."
        if given:
            fields = {"a": rng.choice([-5, -4, -3, -2, 2, 3, 4, 5]), "b": rng.choice([n for n in range(-10, 11) if n not in (0, 1, -1)]), "c": rng.choice([n for n in range(-20, 21) if n])}
            topic = rng.choice(["y = {e}", "the curve y = {e}", "the graph of y = {e}"]).format(e=f"{fields['a']}x^2 {signed(fields['b'])}x {signed(fields['c'])}")
    else:
        topic, press = rng.choice(["compound interest", "how savings grow with interest", "money growing in a deposit"]), "Change the amount, rate or years to see the balance grow."
        takeaway = "Growth speeds up over time, because each year earns interest on the interest already added."
        if given:
            fields = {"amount": ri(1, 900) * 100, "rate": rng.choice([ri(1, 20), ri(10, 199) / 10]), "years": ri(2, 45)}
            topic += f" on ${fields['amount']} at {show(fields['rate'])}% for {fields['years']} years"
    ask = rng.choice(PLAY)
    body = "\n".join([f"type: {kind}"] + [f"{k}: {show(v)}" for k, v in fields.items()])
    copied = "I will copy the numbers they gave." if fields else "They gave no numbers, so the defaults are fine."
    return turn(casual(rng, ask.format(t=topic)), f"They want to try it, not only read about it, so an interactive widget fits. The type is {kind}. {copied}",
                f"{press}\n\n{fence('widget', body)}\n\n{takeaway}", "widget")


def missing_data_turn(rng):
    s = sample_series(rng)
    ask, form = rng.choice(ASK_FOR_DATA)
    question = casual(rng, ask.format(what=s["what"]))
    return turn(question, f"They want a {form}, but they gave no numbers. I must not make them up, so I will ask.",
                f"I can make that {form}, but I need the numbers for {yours(s['what'])} first. Send them like this: {s['rows'][0][0]} {show(s['rows'][0][1])}, {s['rows'][1][0]} {show(s['rows'][1][1])}.", "plain")


def follow_up(rng):
    """Two turns: the data is only in the first, so the model has to use the earlier message."""
    s = sample_series(rng)
    kind = "line" if s["ordered"] else "bar"
    data = write_data(rng, [s["column"], s["title"]], s["rows"])
    shown = [(a, show(b)) for a, b in s["rows"]]
    as_table = table([s["column"], s["title"] + (f" ({s['unit']})" if s["unit"] else "")], shown)
    as_chart = chart(kind, s["title"], s["unit"], [s["column"], s["title"]], shown)
    first_table = turn(join_request(rng, rng.choice(TABLE_ASKS).format(what=s["what"]), data), "They asked for a table, so I will copy each value into its own row.", as_table, "table")
    first_chart = turn(join_request(rng, rng.choice(LINE_ASKS if s["ordered"] else BAR_ASKS).format(what=s["what"]), data), f"They want to see the numbers. A {kind} chart fits.", as_chart, "chart")
    top = max(s["rows"], key=lambda r: r[1])
    options = [
        (first_table, turn(rng.choice(["Now show it as a chart.", "Make that a graph.", "can you plot that instead"]), f"They want the same numbers as a chart. {s['column']} labels suit a {kind} chart.", as_chart, "chart")),
        (first_chart, turn(rng.choice(["Give me the same thing as a table.", "I'd rather have a table.", "can i get the exact numbers in a table"]), "They want the same numbers as a table.", as_table, "table")),
        (first_chart, turn(rng.choice(["Which one is the highest?", "so what's the top one?", "What is the biggest value?"]), f"They want one fact about the same data. The largest value is {show(top[1])}, for {top[0]}.", f"{top[0]} is the highest, at {amount(top[1], s['unit'])}.", "plain")),
        (first_table, turn(rng.choice(["Thanks!", "perfect, thank you"]), "They are just saying thanks.", "You're welcome!", "plain")),
    ]
    if kind == "line":
        options.append((first_chart, turn("Use bars instead.", "Same numbers, but as bars.", as_chart.replace("type: line", "type: bar"), "chart")))
    return list(rng.choice(options))


# ---------------------------------------------------------------------------

MIX = [  # (builder, training rows at the default size)
    (chart_turn, 800), (multi_chart_turn, 250), (pie_turn, 250), (table_turn, 450), (records_turn, 450), (card_turn, 500), (json_turn, 200), (sql_turn, 200),
    (steps_turn, 60), (outline_turn, 200), (plain_data_turn, 750), (missing_data_turn, 250), (widget_turn, 450), (follow_up, 600),
]


def render(rng, turns) -> list[dict]:
    """Same think setting for the whole conversation, with the system prompt the server sends for it."""
    think = rng.random() < THINK_SHARE
    messages = []
    for i, t in enumerate(turns):
        question = t["question"] if i else f"{SYS_JOINT if think else SYS_DEFAULT}\n\n{t['question']}"
        note = f"\n\n{t['note']}" if t["note"] else ""
        answer = f"<think>\n{t['thought']}\n</think>\n{t['answer']}{note}" if think else t["answer"]
        messages += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    return messages


def build(scale: float = 1.0, seed: int = 7) -> list[tuple[str, list[dict]]]:
    """Unique (group, conversation) pairs in random order."""
    from scripts.eval_answer_formats import HELD_OUT

    rng = random.Random(seed)
    rows, seen = [], set()

    def add(group, turns) -> bool:
        key = tuple(normalize_question(t["question"]) for t in turns)
        full = tuple(" ".join(t["question"].lower().split()) for t in turns)
        if full in seen or any(k in HELD_OUT for k in key):
            return False
        seen.add(full)
        rows.append((group, render(rng, turns)))
        return True

    for t in knowledge_rows():
        add(f"knowledge_{t['kind']}", [t])
    pool = code_pool(rng)
    while pool:
        add("code", [code_turn(rng, pool)])
    for builder, count in MIX:
        made = tries = 0
        while made < int(count * scale):
            tries += 1
            if tries > 200 * count:
                raise SystemExit(f"{builder.__name__} ran out of unique questions at {made}")
            result = builder(rng)
            made += add(builder.__name__, result if isinstance(result, list) else [result])
    rng.shuffle(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description="Generate answer-format SFT JSONL")
    parser.add_argument("--train-out", default="formats_train.jsonl")
    parser.add_argument("--val-out", default="formats_val.jsonl")
    parser.add_argument("--val-rows", type=int, default=200)
    parser.add_argument("--scale", type=float, default=1.0, help="multiply the number of template rows")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    rows = [messages for _, messages in build(args.scale, args.seed)]
    write_jsonl(args.val_out, rows[: args.val_rows])
    write_jsonl(args.train_out, rows[args.val_rows :])
    print(f"Wrote {len(rows) - args.val_rows} train rows to {args.train_out} and {args.val_rows} val rows to {args.val_out}")


if __name__ == "__main__":
    main()
