#!/usr/bin/env python3
"""
Generate the r7 SFT data: <think>, then an optional tool call, then the answer.

  web     think -> web_search -> answer grounded in the result
  calc    think -> calculator -> answer (values come from the real CalculatorTool)
  direct  think -> answer, no tool
  long    many of the turns above in one chat, with a fact near the start to recall at the end

Everything is built locally from templates: no API key, no network, no cost.
Every question is unique, and train and val never share a question.

NOTE: web results are invented on purpose (random temperatures, prices and names).
The skill being taught is to copy what the tool returned rather than recall it, so
the same question may not have a memorable answer. Do not use these rows as facts.

  python -m scripts.gen_joint_think_tool --train-out joint_train.jsonl --val-out joint_val.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re

from nanochat.tools import CalculatorTool

# Keep in sync with services/chat-api/src/routes/messages.py _SYS_THINK
SYS_JOINT = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. "
    "Think step by step inside <think>...</think> tags, "
    "then give your final answer after the closing tag."
)

# Same file, _SYS_DEFAULT: the prompt when thinking mode is off
SYS_DEFAULT = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)

# Probe questions from scripts/eval_suite_v2.py. They must never appear in training data.
HELD_OUT_QUESTIONS = [
    "Who is the current president of America?",
    "What's the weather in Mumbai today?",
    "How do I make samosa chaat?",
    "Calculate an 18% tip on a $60 bill.",
    "what's the weather in Seoul",
    "calculate a 17% tip on $45",
    "how do airplanes fly",
    "Is it warmer in Rio de Janeiro or Ottawa today?",
    "What would 7 ounces of palladium cost at today's price?",
    "Which is cheaper per egg: 12 for $4.20 or 30 for $9.30?",
]


def normalize_question(text: str) -> str:
    """Question without the system prompt, case or punctuation, for duplicate checks."""
    question = text.rsplit("\n\n", 1)[-1]
    return " ".join(re.sub(r"[^\w\s.%$/*+-]", "", question.lower()).rstrip(". ").split())


HELD_OUT = {normalize_question(q) for q in HELD_OUT_QUESTIONS}


def conversation(question: str, thought: str, answer: str, call=None, result=None) -> list[dict]:
    think = f"<think>\n{thought}\n</think>\n"
    if call is None:
        parts = [{"type": "text", "text": think + answer}]
    else:
        tool_name, arguments = call
        parts = [
            {"type": "text", "text": think},
            {"type": "tool_call", "tool_name": tool_name, "arguments": arguments},
            {"type": "tool_result", "tool_name": tool_name, "success": True, **result},
            {"type": "text", "text": answer},
        ]
    return [
        {"role": "user", "content": SYS_JOINT + "\n\n" + question},
        {"role": "assistant", "content": parts},
    ]


# ---------------------------------------------------------------------------
# web_search

CITIES = (
    "Delhi,Bengaluru,Chennai,Kolkata,Hyderabad,Pune,Jaipur,Ahmedabad,Lucknow,Kochi,London,Paris,Berlin,Madrid,"
    "Rome,Lisbon,Vienna,Prague,Warsaw,Oslo,Stockholm,Helsinki,Dublin,Amsterdam,Brussels,Zurich,Athens,Istanbul,"
    "Cairo,Nairobi,Lagos,Accra,Cape Town,Dubai,Doha,Riyadh,Karachi,Dhaka,Colombo,Kathmandu,Bangkok,Hanoi,Jakarta,"
    "Manila,Singapore,Tokyo,Osaka,Beijing,Shanghai,Hong Kong,Sydney,Melbourne,Auckland,New York,Boston,Chicago,"
    "Seattle,Denver,Austin,Miami,Toronto,Vancouver,Mexico City,Lima,Bogota,Santiago,Buenos Aires,Sao Paulo"
).split(",")
COUNTRIES = (
    "India,France,Germany,Italy,Spain,Portugal,Poland,Norway,Sweden,Finland,Ireland,Greece,Turkey,Egypt,Kenya,"
    "Ghana,South Africa,Japan,South Korea,Indonesia,Vietnam,Thailand,Australia,New Zealand,Canada,Mexico,Peru,"
    "Chile,Argentina,Brazil,Nepal,Bangladesh,Sri Lanka,Pakistan,Philippines,Colombia,Austria,Hungary,Romania,Iceland"
).split(",")
COMPANIES = (
    "Microsoft,Apple,Google,Amazon,Nvidia,Intel,AMD,IBM,Oracle,Adobe,Netflix,Spotify,Uber,Airbnb,Toyota,Honda,"
    "Ford,BMW,Boeing,Airbus,Samsung,Sony,Nintendo,Infosys,Wipro,TCS,Reliance Industries,HDFC Bank,Nestle,Unilever,"
    "Nike,Adidas,Starbucks,Walmart,Costco,Visa,Mastercard,Pfizer,Siemens,Shopify"
).split(",")
FIRST = "Asha,Daniel,Mira,Tomas,Leila,Victor,Ines,Rohan,Greta,Samuel,Noor,Felix,Elena,Arjun,Clara,Mateo,Yuki,Olga,Kofi,Ruth".split(",")
LAST = "Vardan,Hollis,Okafor,Lindqvist,Marchetti,Desai,Ferreira,Novak,Tanaka,Whitlock,Baptiste,Kowal,Raman,Eriksen,Salgado,Moreau,Adeyemi,Petrov,Quill,Haddad".split(",")
SKIES = "clear skies,light rain,scattered clouds,overcast skies,thunderstorms in the evening,haze in the morning,strong winds,patchy fog".split(",")
COMMODITIES = "gold per ounce,silver per ounce,crude oil per barrel,copper per pound,Bitcoin,Ethereum,coffee per pound,wheat per bushel".split(",")
CURRENCIES = "US dollar,euro,British pound,Japanese yen,Indian rupee,Swiss franc,Canadian dollar,Australian dollar,Singapore dollar".split(",")
SOFTWARE = "Python,Node.js,Ubuntu,PostgreSQL,Rust,Go,Kubernetes,PyTorch,React,Django,Blender,Firefox,Android,iOS,Docker,Redis".split(",")
EVENTS = (
    "the Cricket World Cup,the Super Bowl,the Champions League final,the NBA Finals,the IPL,the FIFA World Cup,"
    "the Stanley Cup,the World Series,the Wimbledon men's final,the Wimbledon women's final,the Ashes,the Copa America,"
    "the Rugby World Cup,the Australian Open women's final,the Tour de France,the Masters golf tournament"
).split(",")

THINK_WEB = [
    "{why} I should not answer from memory, so I will search the web first.",
    "{why} My training data may be out of date. A web search will give me the current answer.",
    "The user wants current information. {why} I will call web_search and answer from the result.",
    "{why} That needs a live lookup, so web_search is the right tool.",
]


def web_candidates(rng: random.Random):
    """Yield (questions, why, query, fact, answer)."""
    person = lambda: f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    for city in CITIES:
        low = rng.randint(-5, 28)
        high, sky = low + rng.randint(4, 11), rng.choice(SKIES)
        yield (
            [f"What's the weather like in {city} right now?", f"weather in {city} today", f"Do I need an umbrella in {city} today?",
             f"How hot will it get in {city} this afternoon?", f"Give me today's forecast for {city}."],
            "Weather changes every day.", f"{city} weather today",
            f"{city} today: {sky}, with a high of {high}°C and a low of {low}°C.",
            f"{city} has {sky} today, with a high of {high}°C and a low of {low}°C.",
        )
        population = f"{rng.randint(6, 240) / 10:.1f} million"
        yield (
            [f"What is the current population of {city}?", f"How many people live in {city} these days?"],
            "Population figures are updated regularly.", f"{city} current population",
            f"The latest estimate puts the population of {city} at about {population}.",
            f"About {population} people live in {city}, according to the latest estimate I found.",
        )
        topic, count = rng.choice([("metro extension", "stations"), ("bus fleet upgrade", "electric buses"), ("park restoration", "acres"), ("housing plan", "homes")]), rng.randint(5, 900)
        yield (
            [f"What's the latest news from {city}?", f"Any big headlines in {city} today?"],
            "News is time-sensitive.", f"{city} latest news",
            f"Officials in {city} approved a {topic[0]} covering {count} {topic[1]}.",
            f"The top story I found is that officials in {city} approved a {topic[0]} covering {count} {topic[1]}.",
        )
    for country in COUNTRIES:
        for role in ("president", "prime minister", "finance minister", "central bank governor"):
            name = person()
            yield (
                [f"Who is the {role} of {country} right now?", f"whos the present {role} of {country}", f"Name the current {role} of {country}."],
                "Office holders change after elections and appointments.", f"current {role} of {country}",
                f"The current {role} of {country} is {name}.",
                f"According to the search result, {name} is the current {role} of {country}.",
            )
        rate = f"{rng.randint(5, 120) / 10:.1f}%"
        yield (
            [f"What is the inflation rate in {country} at the moment?", f"latest inflation figure for {country}"],
            "Inflation figures are published every month.", f"{country} latest inflation rate",
            f"Annual inflation in {country} was {rate} in the latest monthly release.",
            f"Annual inflation in {country} is {rate}, based on the latest monthly release.",
        )
    for company in COMPANIES:
        name = person()
        yield (
            [f"Who is the CEO of {company}?", f"who runs {company} now", f"Is there a new CEO at {company}?"],
            "Executives change jobs.", f"current CEO of {company}",
            f"{name} is the chief executive officer of {company}.",
            f"The search result lists {name} as the CEO of {company}.",
        )
        price, move = f"${rng.randint(1500, 90000) / 100:,.2f}", f"{rng.choice(['up', 'down'])} {rng.randint(1, 48) / 10:.1f}%"
        yield (
            [f"What is {company} stock trading at?", f"{company} share price today", f"How did {company} shares do in the latest session?"],
            "Share prices move all the time.", f"{company} share price latest",
            f"{company} shares last closed at {price}, {move} on the day.",
            f"{company} shares last closed at {price}, {move} on the day.",
        )
    for item in COMMODITIES:
        price = f"${rng.randint(300, 9000000) / 100:,.2f}"
        yield (
            [f"What is the price of {item} today?", f"How much is {item} going for right now?", f"latest price for {item}"],
            "Market prices move constantly.", f"{item} price today",
            f"The price of {item} is {price} in the latest quote.", f"The latest quote for {item} is {price}.",
        )
    for a in CURRENCIES:
        for b in CURRENCIES:
            if a != b:
                rate = f"{rng.randint(100, 99999) / 1000:.3f}"
                yield (
                    [f"What is the exchange rate from the {a} to the {b}?", f"How many {b}s do I get for one {a} today?"],
                    "Exchange rates change through the day.", f"{a} to {b} exchange rate",
                    f"1 {a} = {rate} {b} at the latest rate.", f"At the latest rate, 1 {a} equals {rate} {b}.",
                )
    for software in SOFTWARE:
        version = f"{rng.randint(2, 40)}.{rng.randint(0, 12)}"
        yield (
            [f"What is the latest version of {software}?", f"Which {software} release is the newest?", f"Is there a new stable release of {software}?"],
            "New releases come out regularly.", f"{software} latest stable version",
            f"The latest stable release of {software} is {version}.", f"The newest stable release of {software} is {version}.",
        )
    for event in EVENTS:
        name = person()
        yield (
            [f"Who won {event} most recently?", f"Who is the reigning champion of {event}?", f"latest winner of {event}"],
            "Sports results change with every edition.", f"most recent winner of {event}",
            f"{name}'s side won the most recent edition of {event}.",
            f"{name}'s side won the most recent edition of {event}.",
        )


def web_rows(rng: random.Random):
    for questions, why, query, fact, answer in web_candidates(rng):
        for question in questions:
            thought = rng.choice(THINK_WEB).format(why=why)
            # Same shape as WebSearchTool + TavilySearchBackend: a direct answer first, then pages.
            results = [{"url": "https://tavily.com/answer", "title": "Tavily direct answer", "snippet": fact}]
            top_k, reply = 1, answer
            roll = rng.random()
            if roll < 0.06:
                results = []
                reply = "I searched for this, but the search returned no results, so I can't give you a current answer. Please check an official source, or ask me to try a different search."
            elif roll < 0.30:
                top_k = 3
                slug = re.sub(r"\W+", "-", query.lower()).strip("-")
                results += [
                    {"url": f"https://www.example.com/{slug}", "title": query.capitalize(), "snippet": fact},
                    {"url": f"https://www.example.org/{slug}/background", "title": f"{query.capitalize()}: background", "snippet": "Background, history and frequently asked questions."},
                ]
                reply = f"{answer} Source: https://www.example.com/{slug}"
            yield conversation(
                question, thought, reply,
                call=("web_search", {"query": query, "top_k": top_k}),
                result={
                    "output": {"query": query, "results": results},
                    "metadata": {"search_backend": "TavilySearchBackend", "fetch_backend": None, "num_results": len(results)},
                },
            )


# ---------------------------------------------------------------------------
# calculator

def _num(value: float, digits: int = 2) -> str:
    text = f"{value:,.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _money(value: float) -> str:
    return f"${value:,.2f}"


def calc_rows(rng: random.Random):
    """Endless stream; the caller takes what it needs."""
    tool = CalculatorTool()
    ri, ch = rng.randint, rng.choice

    def row(question, plan, expression, answer):
        result = tool.run({"expression": expression})
        assert result.success, (expression, result.error)
        thought = ch([
            f"{plan} I will use the calculator so the number is exact.",
            f"This is arithmetic. {plan} The calculator will give the exact value.",
            f"{plan} Let me run {expression} in the calculator.",
        ])
        return conversation(
            question, thought, answer(result.output["value"]),
            call=("calculator", {"expression": expression}), result={"output": result.output},
        )

    def tip():
        bill, pct = ch([ri(12, 400), ri(1200, 30000) / 100]), ri(8, 30)
        q = ch([f"Calculate a {pct}% tip on ${bill}.", f"What's a {pct}% tip on a ${bill} bill?", f"tip on ${bill} at {pct}%"])
        return row(q, f"A {pct}% tip is {pct} percent of the ${bill} bill.", f"percent({bill},{pct})", lambda v: f"A {pct}% tip on ${bill} is {_money(v)}.")

    def split():
        bill, pct, n = ri(40, 600), ri(10, 25), ri(2, 9)
        return row(f"{n} of us are splitting a ${bill} dinner with a {pct}% tip. How much does each person pay?",
                   f"Add {pct}% to ${bill}, then divide by {n}.", f"({bill}+percent({bill},{pct}))/{n}", lambda v: f"Each person pays {_money(v)}, including the {pct}% tip.")

    def discount():
        price, pct = ri(15, 2500), ri(5, 70)
        q = ch([f"A jacket costs ${price} and is {pct}% off. What is the sale price?", f"What do I pay for a ${price} item with a {pct}% discount?"])
        return row(q, f"Subtract {pct} percent of {price} from {price}.", f"{price}-percent({price},{pct})", lambda v: f"The sale price is {_money(v)}.")

    def percent_of():
        base, pct = ri(20, 9000), ri(2, 95)
        q = ch([f"What is {pct}% of {base}?", f"{pct} percent of {base}"])
        return row(q, f"I need {pct} percent of {base}.", f"percent({base},{pct})", lambda v: f"{pct}% of {base} is {_num(v)}.")

    def change():
        old, new = ri(20, 5000), ri(20, 5000)
        if old == new:
            new += 1
        q = ch([f"Sales went from {old} to {new}. What is the percent change?", f"percent change from {old} to {new}"])
        return row(q, f"Percent change compares the difference with the starting value {old}.", f"percent_change({old},{new})",
                   lambda v: f"That is {'an increase' if v > 0 else 'a decrease'} of {_num(abs(v))}%.")

    def arithmetic():
        a, b, c = ri(12, 9999), ri(12, 999), ri(2, 999)
        op, word = ch([("*", "times"), ("+", "plus"), ("-", "minus")])
        if rng.random() < 0.5:
            return row(ch([f"What is {a} {word} {b}?", f"{a} {op} {b} = ?"]), f"I need {a} {word} {b}.", f"{a}{op}{b}", lambda v: f"{a} {word} {b} is {_num(v)}.")
        return row(f"Multiply {a} by {b}, then add {c}. What do you get?", f"Multiply {a} by {b} first, then add {c}.", f"{a}*{b}+{c}", lambda v: f"You get {_num(v)}.")

    def emi():
        p, r, n = ri(10, 900) * 1000, ri(10, 60) / 4, ch([12, 24, 36, 48, 60, 120, 180, 240, 360])
        cur = ch(["$", "₹"])
        return row(f"What is the monthly EMI on a {cur}{p:,} loan at {r}% annual interest over {n} months?",
                   f"The EMI formula needs the principal {p}, the annual rate {r} and {n} months.", f"emi({p},{r},{n})", lambda v: f"The monthly EMI is about {cur}{v:,.2f}.")

    def compound():
        p, r, y = ri(5, 500) * 100, ri(4, 48) / 4, ri(2, 30)
        per, word = ch([(1, "yearly"), (4, "quarterly"), (12, "monthly")])
        return row(f"If I invest ${p:,} at {r}% compounded {word}, how much will I have after {y} years?",
                   f"This is compound interest with {per} compounding period{'s' if per > 1 else ''} a year for {y} years.",
                   f"compound_interest({p},{r},{per},{y})", lambda v: f"After {y} years you will have about {_money(v)}.")

    def simple():
        p, r, y = ri(5, 900) * 100, ri(4, 60) / 4, ri(1, 15)
        return row(f"How much simple interest does ${p:,} earn at {r}% a year for {y} year{'s' if y > 1 else ''}?",
                   f"Simple interest is principal times rate times time.", f"simple_interest({p},{r},{y})", lambda v: f"It earns {_money(v)} in simple interest.")

    def cagr():
        a, y = ri(10, 900) * 1000, ri(2, 12)
        b = int(a * rng.uniform(1.1, 5))
        return row(f"Revenue grew from ${a:,} to ${b:,} in {y} years. What is the CAGR?",
                   f"CAGR needs the start value, the end value and {y} years.", f"cagr({a},{b},{y})", lambda v: f"The CAGR is about {_num(v)}% a year.")

    def average():
        xs = [ri(10, 500) for _ in range(ri(3, 6))]
        return row(f"Find the average of {', '.join(map(str, xs))}.", f"Add the {len(xs)} numbers and divide by {len(xs)}.",
                   f"({'+'.join(map(str, xs))})/{len(xs)}", lambda v: f"The average is {_num(v)}.")

    def unit_price():
        n, price = ri(3, 60), ri(300, 20000) / 100
        return row(f"A pack of {n} costs ${price:.2f}. What does each one cost?", f"Divide the ${price:.2f} price by {n} items.", f"{price}/{n}", lambda v: f"Each one costs about {_money(v)}.")

    def circle():
        r = ri(2, 250)
        return row(f"What is the area of a circle with radius {r} cm?", f"The area is pi times the radius squared, with radius {r}.", f"pi*{r}**2", lambda v: f"The area is about {_num(v)} square cm.")

    def trip():
        km, kmpl, price = ri(50, 2500), ri(8, 30), ri(80, 250) / 100
        return row(f"My car does {kmpl} km per litre and fuel costs ${price:.2f} a litre. What will a {km} km trip cost?",
                   f"Divide {km} km by {kmpl} km per litre to get litres, then multiply by the fuel price.", f"{km}/{kmpl}*{price}", lambda v: f"The fuel for the trip will cost about {_money(v)}.")

    kinds = [tip, split, discount, percent_of, change, arithmetic, emi, compound, simple, cagr, average, unit_price, circle, trip]
    while True:
        yield ch(kinds)()


# ---------------------------------------------------------------------------
# direct answers

# (phrasings of the question, one-line thought, answer)
EXPLANATIONS = [
    (["What is photosynthesis?", "How do plants make food from sunlight?"], "This is basic plant biology.", "Photosynthesis is how plants use sunlight to turn water and carbon dioxide into sugar and oxygen. It happens in chloroplasts, where chlorophyll absorbs the light."),
    (["Why do we have seasons?", "What causes summer and winter?"], "The cause is Earth's tilt, not its distance from the Sun.", "Earth's axis is tilted by about 23.5 degrees. As Earth orbits, each hemisphere leans toward the Sun for part of the year, which brings summer, and away for another part, which brings winter."),
    (["How does a refrigerator keep food cold?", "How do fridges work?"], "This is about moving heat with a refrigerant.", "A refrigerator moves heat from inside to outside. A refrigerant evaporates in the inner coils and absorbs heat, then a compressor pushes it to the outer coils, where it condenses and releases that heat."),
    (["What is gradient descent?", "Explain gradient descent in plain words."], "This is a standard machine learning idea.", "Gradient descent trains a model by taking small steps downhill on the error. The gradient points toward higher error, so each step moves the parameters the opposite way until the error stops falling."),
    (["What is overfitting?", "What does it mean when a model overfits?"], "This is a standard machine learning idea.", "Overfitting means a model has memorised its training data, including the noise, so it does badly on new data. More data, regularisation or a simpler model can help."),
    (["What is the difference between a list and a tuple in Python?", "Python list vs tuple"], "The key difference is mutability.", "A list can be changed after you create it, and a tuple cannot. Use a list for a collection that grows or changes, and a tuple for fixed records or dictionary keys."),
    (["What is recursion?", "Explain recursion with an example."], "I should define it and give one example.", "Recursion is when a function solves a problem by calling itself on a smaller version of it. For example, factorial(n) is n times factorial(n-1), and it stops at the base case factorial(0) = 1."),
    (["How does the internet send data?", "What are packets on the internet?"], "This is about packets and routing.", "Data is cut into small packets, each labelled with a destination address. Routers pass the packets along, possibly by different paths, and the receiving computer puts them back in order."),
    (["Why does ice float on water?", "Why doesn't ice sink?"], "This is about density.", "Water expands when it freezes because its molecules lock into an open crystal structure. That makes ice about 9% less dense than liquid water, so it floats."),
    (["How do I boil eggs?", "What's the way to make hard-boiled eggs?"], "This is simple cooking advice.", "Put the eggs in a pan, cover them with cold water and bring it to a boil. Turn off the heat, cover the pan for 10 to 12 minutes, then cool the eggs in ice water before peeling."),
    (["How do I make masala chai?", "Give me a simple masala chai recipe."], "This is a recipe, so I can answer directly.", "Simmer one cup of water with crushed ginger and cardamom for three minutes. Add two teaspoons of black tea and one cup of milk, bring it to a boil, sweeten to taste and strain."),
    (["How do I cook plain basmati rice?", "How much water does basmati rice need?"], "This is simple cooking advice.", "Rinse one cup of basmati until the water runs clear and soak it for 20 minutes. Add one and a half cups of water and some salt, bring to a boil, cover on low heat for 10 to 12 minutes, then rest it for 5."),
    (["What is chaat?", "Tell me what chaat is in Indian food."], "This is general food knowledge.", "Chaat is a family of Indian street snacks that mix crisp, soft, sweet, sour and spicy elements. A typical plate has a fried base with potatoes or chickpeas, yogurt, chutneys, onion, sev and chaat masala."),
    (["Who created you?", "Who made samosaChaat?", "Which person built you?"], "The user is asking about my creator, which I know.", "I'm samosaChaat, and I was created by Manmohan Sharma."),
    (["What is the difference between weather and climate?", "climate vs weather"], "This is a definition, so I don't need live data.", "Weather is what the atmosphere is doing at a particular time and place. Climate is the usual pattern of weather in a region over decades."),
    (["What is inflation?", "What does inflation mean in economics?"], "The user wants the concept, not a current figure.", "Inflation is a general rise in prices over time. As prices rise, each unit of money buys less, so central banks often raise interest rates to slow it down."),
    (["What does a CEO do?", "What is the job of a chief executive?"], "This asks about the role, not about who holds it.", "A CEO is the top executive of a company. They set the strategy, make the major decisions, lead the senior team and answer to the board of directors."),
    (["What is a stock?", "What does owning a share mean?"], "This is a definition and needs no live price.", "A stock is a share of ownership in a company. If the company does well, the share can rise in value or pay dividends, and if it does badly, the share can lose value."),
    (["How does compound interest work?", "What is compound interest?"], "They want the idea, and there is nothing to calculate.", "Compound interest is interest earned on both your original money and the interest already added. Because each period starts from a larger balance, growth speeds up over time."),
    (["What is DNA?", "What does DNA do?"], "This is basic biology.", "DNA is the molecule that stores genetic instructions. Its sequence of four bases, A, T, C and G, tells cells how to build proteins, and it is copied each time a cell divides."),
    (["What is a black hole?", "How does a black hole form?"], "This is settled physics.", "A black hole is a region where gravity is so strong that not even light can escape. Many form when a massive star runs out of fuel and its core collapses."),
    (["Why do we dream?", "What is the purpose of dreams?"], "Scientists don't fully agree, so I should say that.", "Nobody knows for certain. Leading ideas are that dreams help the brain process emotions and strengthen memories, or that they are a side effect of brain activity during REM sleep."),
    (["How can I fall asleep faster?", "Any tips for sleeping better?"], "This is general wellbeing advice.", "Keep a regular bedtime, make the room dark and cool, and avoid caffeine after midday and screens in the last hour. If you're still awake after 20 minutes, get up and do something quiet until you feel sleepy."),
    (["How do I prepare for a job interview?", "Give me interview tips."], "This is general advice.", "Study the job description and match each requirement to an example from your work. Practise short answers that cover the situation, what you did and the result, and prepare two or three questions to ask."),
    (["What is an API?", "Explain APIs to a beginner."], "This is a definition.", "An API is a set of rules that lets one program ask another for something. A weather app, for example, sends a request to a weather service's API and gets the forecast back as data."),
    (["What is Git used for?", "Why do programmers use Git?"], "This is common software knowledge.", "Git records the history of a project's files. It lets you go back to earlier versions, work on separate branches and merge changes from several people."),
    (["What is the difference between RAM and storage?", "RAM vs storage"], "This is a definition question.", "RAM is fast, temporary memory for what the computer is using at the moment, and it is cleared when the power goes off. Storage, such as an SSD, is slower but keeps your files permanently."),
    (["How does a rainbow form?", "What makes a rainbow?"], "This is about light in water droplets.", "Sunlight bends as it enters a raindrop, reflects off the back and bends again on the way out. Each colour bends by a slightly different angle, so the light spreads into a coloured arc."),
    (["Why do onions make you cry?", "Why do my eyes water when I cut onions?"], "This is simple chemistry.", "Cutting an onion breaks its cells and releases a gas that irritates your eyes, which make tears to wash it away. Chilling the onion and using a sharp knife both reduce the gas."),
    (["How do electric cars work?", "What powers an electric car?"], "This is general engineering knowledge.", "An electric car stores energy in a large battery, and an inverter feeds it to a motor that turns the wheels. When you slow down, the motor works as a generator and returns some energy to the battery."),
    (["What is a democracy?", "How does a democracy work?"], "This is a definition.", "A democracy is a system in which power comes from the people, usually by electing representatives. It depends on free elections, equal votes, the rule of law and protection of basic rights."),
    (["Write a haiku about rain.", "Give me a short rain poem in haiku form."], "A haiku has lines of five, seven and five syllables.", "Soft rain on tin roofs\nthe street hums a silver tune\nchai steams by the door"),
    (["Tell me a joke about samosas.", "Got a samosa joke?"], "The user wants something light.", "Why did the samosa win every argument? It always covered the topic from three corners."),
]
CAPITALS = dict(zip(
    "France,Japan,Italy,Spain,Germany,Canada,Australia,Brazil,Egypt,Kenya,India,Nepal,Norway,Sweden,Greece,Turkey,Peru,Chile,Cuba,Thailand,Vietnam,Poland,Portugal,Austria,Hungary,Ireland,Iceland,Finland,Denmark,Argentina".split(","),
    "Paris,Tokyo,Rome,Madrid,Berlin,Ottawa,Canberra,Brasilia,Cairo,Nairobi,New Delhi,Kathmandu,Oslo,Stockholm,Athens,Ankara,Lima,Santiago,Havana,Bangkok,Hanoi,Warsaw,Lisbon,Vienna,Budapest,Dublin,Reykjavik,Helsinki,Copenhagen,Buenos Aires".split(","),
))
ELEMENTS = dict(zip(
    "gold,silver,iron,copper,sodium,potassium,lead,tin,mercury,helium,oxygen,carbon,calcium,zinc,nickel,neon,chlorine,tungsten".split(","),
    "Au,Ag,Fe,Cu,Na,K,Pb,Sn,Hg,He,O,C,Ca,Zn,Ni,Ne,Cl,W".split(","),
))
DAYS = "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday".split(",")


def direct_rows(rng: random.Random):
    no_tool = ["I can answer this without a tool.", "No search or calculation is needed.", "I already know this, so no tool is needed."]
    for questions, thought, answer in EXPLANATIONS:
        for question in questions:
            yield conversation(question, f"{thought} {rng.choice(no_tool)}", answer)
    for country, capital in CAPITALS.items():
        for q in (f"What is the capital of {country}?", f"Which city is the capital of {country}?"):
            yield conversation(q, f"Capitals are stable facts. {rng.choice(no_tool)}", f"The capital of {country} is {capital}.")
    for element, symbol in ELEMENTS.items():
        for q in (f"What is the chemical symbol for {element}?", f"Which element has the symbol {symbol}?"):
            answer = f"The chemical symbol for {element} is {symbol}." if "for" in q.split() else f"{symbol} is the symbol for {element}."
            yield conversation(q, f"This is a fixed fact from the periodic table. {rng.choice(no_tool)}", answer)
    # "today" does not always mean search: these only need reasoning.
    for i, day in enumerate(DAYS):
        for n in rng.sample(range(2, 61), 22):
            weeks, rest = divmod(n, 7)
            for ago in (False, True):
                target = DAYS[(i - n if ago else i + n) % 7]
                q = f"If today is {day}, what day was it {n} days ago?" if ago else f"If today is {day}, what day will it be in {n} days?"
                steps = f"{n} days is {weeks} full week{'s' if weeks != 1 else ''} and {rest} extra day{'s' if rest != 1 else ''}. Full weeks don't change the day. "
                steps += "So the day is the same." if rest == 0 else f"Counting {rest} {'back' if ago else 'forward'} from {day} gives {target}."
                yield conversation(q, f"The user told me today's day, so I don't need to search. {steps}", f"It {'was' if ago else 'will be'} {target}.")
    for _ in range(250):
        xs = rng.sample(range(10, 1000), rng.randint(3, 6))
        up = rng.random() < 0.5
        order = sorted(xs, reverse=not up)
        yield conversation(
            f"Sort these from {'smallest to largest' if up else 'largest to smallest'}: {', '.join(map(str, xs))}",
            f"There are {len(xs)} numbers. The smallest is {min(xs)} and the largest is {max(xs)}. This is ordering, not arithmetic, so no tool is needed.",
            ", ".join(map(str, order)),
        )
    for _ in range(400):
        names = rng.sample(FIRST, 3)
        word = rng.choice(["taller", "older", "faster"])
        top = {"taller": "tallest", "older": "oldest", "faster": "fastest"}[word]
        clues = [f"{names[0]} is {word} than {names[1]}.", f"{names[1]} is {word} than {names[2]}."]
        rng.shuffle(clues)
        yield conversation(
            f"{' '.join(clues)} Who is the {top}?",
            f"From the clues, {names[0]} is ahead of {names[1]}, and {names[1]} is ahead of {names[2]}. So the order is {', '.join(names)}.",
            f"{names[0]} is the {top}.",
        )


# ---------------------------------------------------------------------------
# long conversations

# (what the user says, what they ask later, the answer)
# Keep these, and the questions above, different from modal/_recall.py, which measures recall.
FACTS = [
    ("My manager is {name}.", "Who is my manager?", "Your manager is {name}."),
    ("I'm working on a project called {code}.", "What is my project called?", "Your project is called {code}."),
    ("I'm visiting {city} next month.", "Where did I say I'm travelling next month?", "You said you're visiting {city} next month."),
    ("My budget for this month is ${number}.", "What did I say my budget was?", "You said your budget for this month is ${number}."),
    ("My invoice number is {number}.", "What's my invoice number again?", "Your invoice number is {number}."),
    ("My meeting starts at {small}:30.", "When does my meeting start?", "Your meeting starts at {small}:30."),
    ("I'm cooking {dish} on Friday.", "What am I cooking on Friday?", "On Friday you're cooking {dish}."),
    ("I'm learning {language}.", "Which language am I learning?", "You're learning {language}."),
]
DISHES = "lasagna,biryani,ramen,paella,moussaka,dosa,risotto,tacos".split(",")
LANGUAGES = "Spanish,Tamil,Korean,Swahili,Italian,Arabic,Finnish,Bengali".split(",")
CODE_A, CODE_B = "Copper,Silent,Paper,Northern,Velvet,Hidden,Solar,Quiet".split(","), "Lantern,Harbor,Falcon,Orchard,Compass,Glacier,Meadow,Signal".split(",")
THINK_BLOCK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def without_thinking(message: dict) -> dict:
    parts = [{**p, "text": THINK_BLOCK_RE.sub("", p["text"])} if p["type"] == "text" else p for p in message["content"]]
    return {**message, "content": [p for p in parts if p.get("text") != ""]}


def _chars(message: dict) -> int:
    content = message["content"]
    return len(content) if isinstance(content, str) else sum(len(json.dumps(p)) for p in content)


def long_rows(rng: random.Random, turns: list, count: int, min_chars: int = 6_000, max_chars: int = 44_000) -> list:
    """Chats of roughly 2K to 13K tokens, stitched from short rows in `turns`."""
    out = []
    for _ in range(count):
        told, asked = [], []
        for says, asks, answer in rng.sample(FACTS, 3):
            values = {
                "name": rng.choice(FIRST), "dish": rng.choice(DISHES), "city": rng.choice(CITIES), "language": rng.choice(LANGUAGES),
                "code": f"{rng.choice(CODE_A)} {rng.choice(CODE_B)}", "number": rng.randint(1000, 9999), "small": rng.randint(1, 12),
            }
            told.append(says.format(**values))
            asked.append((asks, answer.format(**values)))
        # Three facts, so the model must find the right one and not just any early detail
        thinks = rng.random() < 0.5  # half the chats use normal mode: its own prompt and no think blocks
        text = lambda thought, answer: [{"type": "text", "text": (f"<think>\n{thought}\n</think>\n" if thinks else "") + answer}]
        chat = [
            {"role": "user", "content": f"{SYS_JOINT if thinks else SYS_DEFAULT}\n\nA few things to remember for later. {' '.join(told)}"},
            {"role": "assistant", "content": text("The user is sharing details to remember. No tool is needed.", "Got it, I'll keep those in mind. What would you like to do first?")},
        ]
        budget, used = rng.randint(min_chars, max_chars), 0
        while used < budget:
            question, reply = rng.choice(turns)
            reply = reply if thinks else without_thinking(reply)
            chat += [{"role": "user", "content": question["content"].rsplit("\n\n", 1)[-1]}, reply]
            used += _chars(chat[-2]) + _chars(reply)
        asks, answer = rng.choice(asked)
        chat += [
            {"role": "user", "content": asks},
            {"role": "assistant", "content": text("The user told me this at the start of our chat, so I don't need a tool.", answer)},
        ]
        out.append(chat)
    return out


# ---------------------------------------------------------------------------

def take_unique(rows, count: int, seen: set[str], max_tries: int = 200_000) -> list:
    """First `count` rows whose question is new and not held out."""
    out = []
    for tries, row in enumerate(rows):
        if len(out) == count or tries == max_tries:
            break
        key = normalize_question(row[0]["content"])
        if key not in seen and key not in HELD_OUT:
            seen.add(key)
            out.append(row)
    return out


def build(per_pattern: int, seed: int) -> dict[str, list]:
    rng = random.Random(seed)
    seen: set[str] = set()
    web = list(web_rows(rng))
    rng.shuffle(web)
    data = {
        "web": take_unique(web, per_pattern, seen),
        "calc": take_unique(calc_rows(rng), per_pattern, seen),
        "direct": take_unique(direct_rows(rng), per_pattern, seen),  # in order, so the knowledge rows are always kept
    }
    rng.shuffle(data["direct"])
    for name, rows in data.items():
        if len(rows) < per_pattern:
            raise SystemExit(f"Only {len(rows)} unique '{name}' questions exist, {per_pattern} requested")
    return data


def write_jsonl(path: str, rows: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Generate joint think+tool SFT JSONL")
    parser.add_argument("--train-out", default="joint_train.jsonl")
    parser.add_argument("--val-out", default="joint_val.jsonl")
    parser.add_argument("--per-pattern", type=int, default=1000, help="training rows for each of web, calc and direct")
    parser.add_argument("--val-per-pattern", type=int, default=50)
    parser.add_argument("--long-out", default=None, help="also write long conversations here (they get their own mixing weight)")
    parser.add_argument("--long", type=int, default=300, help="number of long training conversations; 5%% as many go to val")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    data = build(args.per_pattern + args.val_per_pattern, args.seed)
    val = [row for rows in data.values() for row in rows[: args.val_per_pattern]]
    train = [row for rows in data.values() for row in rows[args.val_per_pattern :]]
    rng = random.Random(args.seed)
    rng.shuffle(train)
    if args.long_out:
        # Train chats use only train turns and val chats only val turns
        write_jsonl(args.long_out, long_rows(rng, train, args.long))
        val += long_rows(rng, val, max(1, args.long // 20))
        print(f"Wrote {args.long} long conversations to {args.long_out}")
    write_jsonl(args.train_out, train)
    write_jsonl(args.val_out, val)
    print(f"Wrote {len(train)} train rows to {args.train_out} and {len(val)} val rows to {args.val_out}")


if __name__ == "__main__":
    main()
