"""
Measure whether the model still uses a fact from the first message of a long chat.

The fact is stated once, then unrelated turns fill the context up to a set length,
then the last message asks for the fact.
"""
from __future__ import annotations

from _context import encode_prompt
from _generate import generate_reply

SYSTEM = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)

# (statement, question, words that a correct answer contains)
FACTS = [
    ("My dog is called Biscuit.", "What is my dog called?", ["biscuit"]),
    ("My locker code is 4821.", "What is my locker code?", ["4821"]),
    ("I live in Lisbon.", "Which city do I live in?", ["lisbon"]),
    ("My sister is called Priya.", "What is my sister called?", ["priya"]),
    ("I work as a beekeeper.", "What is my job?", ["beekeeper"]),
    ("I am allergic to peanuts.", "What am I allergic to?", ["peanut"]),
    ("My favourite colour is turquoise.", "What is my favourite colour?", ["turquoise"]),
    ("My train leaves from platform 17.", "Which platform does my train leave from?", ["17"]),
    ("I play the cello.", "Which instrument do I play?", ["cello"]),
    ("My car is a green Volvo.", "What car do I have?", ["volvo"]),
]

FILLER = [
    ("How do tides work?", "Tides are the rise and fall of the sea. The Moon pulls on the water nearest to it more "
     "strongly than on the rest of the Earth, which raises a bulge, and a second bulge forms on the far side."),
    ("How is paper made?", "Wood is broken down into fibres and mixed with water to make pulp. The pulp is spread on a "
     "screen, the water drains away, and the sheet that is left is pressed and dried."),
    ("Why do leaves change colour?", "In autumn trees stop making chlorophyll, the green pigment. As it fades, yellow "
     "and orange pigments that were there all along become visible."),
    ("What does yeast do in bread?", "Yeast feeds on the sugars in the dough and gives off carbon dioxide. The gas is "
     "trapped by the gluten, so the dough rises and the bread becomes light."),
    ("How do vaccines work?", "A vaccine shows the immune system a harmless part of a germ. The body learns to "
     "recognise it, so it can respond faster if it meets the real germ later."),
    ("Why is the sky blue?", "Air scatters short wavelengths of light more than long ones. Blue light therefore reaches "
     "the eye from every direction, while red light mostly passes straight through."),
]


def build_chat(encode, fact: str, question: str, target_tokens: int) -> list[dict]:
    """A chat of at most target_tokens (roughly) that opens with fact and ends with question."""
    messages = [
        {"role": "user", "content": f"{SYSTEM}\n\nPlease remember this for later: {fact}"},
        {"role": "assistant", "content": "Got it, I will remember that."},
    ]
    size = sum(len(encode(m["content"])) + 2 for m in messages) + len(encode(question)) + 4
    i = 0
    while True:
        ask, reply = FILLER[i % len(FILLER)]
        turn = [{"role": "user", "content": ask}, {"role": "assistant", "content": reply}]
        size += sum(len(encode(m["content"])) + 2 for m in turn)
        if size > target_tokens:
            break
        messages += turn
        i += 1
    return messages + [{"role": "user", "content": question}]


def measure(model, tokenizer, lengths, *, facts=FACTS, answer_tokens: int = 60) -> list[dict]:
    """Recall at each context length: [{"length", "correct", "total", "misses"}]."""
    stop_ids = {tokenizer.encode_special(name)[0] for name in ("<|assistant_end|>", "<|bos|>")}
    rows = []
    for length in lengths:
        misses = []
        for fact, question, expected in facts:
            tokens = encode_prompt(
                build_chat(tokenizer.encode, fact, question, length),
                system_prompt=SYSTEM,
                encode=tokenizer.encode,
                special=lambda name: tokenizer.encode_special(name)[0],
                max_tokens=length + 50,
            )
            events = generate_reply(
                model, tokenizer, tokens,
                context_len=len(tokens) + answer_tokens + 50,
                answer_budget=answer_tokens, answer_reserve=answer_tokens, thinking_budget=0, tool_budget=0,
                temperature=0.0, top_k=0, stop_ids=stop_ids,
                run_tool=lambda payload: "{}", max_tool_calls=0,
            )
            reply = "".join(value for kind, value in events if kind == "text")
            if not any(word in reply.lower() for word in expected):
                misses.append({"question": question, "reply": reply[:200]})
        rows.append({"length": length, "correct": len(facts) - len(misses), "total": len(facts), "misses": misses})
    return rows
