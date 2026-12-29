# Answer formats

What the model writes and the chat UI draws. `nanochat/answer_formats.py` is the reference parser, and
`scripts/gen_answer_formats.py` makes the training rows. Change all three together, plus the renderer in
`services/frontend`.

The blocks are line based, not JSON. In JSON a chart keeps its labels and values in separate arrays, so a small
model has to keep two lists aligned, and one lost bracket breaks the whole block. Here every value sits beside
its label. (This is a design judgement, not a measured result.)

## Which format for which question

| The person wants | Format |
|---|---|
| One fact, one number, a yes or no, a chat | plain sentence |
| How a number changes over time | `chart`, type line |
| How amounts compare across things | `chart`, type bar |
| How a whole is split | `chart`, type pie |
| Several things compared on several points, or data tidied up | markdown table |
| Key details of one thing (event, trip, recipe, product) | `card` |
| To try something or see it move | `widget`, one of the ready-made types |
| Something to do in order | numbered list |
| Groups with items inside them | nested bullet list |
| A program, query, command or config | fenced code with a language tag |

An explicit request wins: "as a table" gets a table and "just the number" gets a sentence. A chart needs
numbers. If the person gave none, the model asks for them and does not invent any. Mentioning a format is not a
request for one: "What is a pie chart?" gets a sentence.

## Chart

    ```chart
    type: line
    title: Monthly rainfall
    unit: mm
    Month | Delhi | Mumbai
    Jan | 20 | 1
    Feb | 24 | 2
    ```

- `type` is `bar`, `line` or `pie`. `title` is required, `unit` is optional. All come before the column row.
- The column row names the label column, then 1 to 4 series. A pie has exactly one.
- 2 to 24 data rows. Every row has the same number of cells as the column row.
- Values are plain numbers: `1200`, `-3.5`. No commas, units or `%`. Pie values are not negative.

## Card

    ```card
    title: Team offsite
    Date: 14 March
    Starts: 9:30 am
    ```

- `title` first, then 2 to 8 `Label: value` lines, split at the first colon. Values are plain text.

## Widget

Interactive scenes that the UI draws. The UI owns the picture and all the maths; the model picks a type and copies
the numbers it was given. Around it goes a line on what to press, and one line of takeaway.

    ```widget
    type: projectile
    speed: 30
    angle: 50
    ```

| Type | Fields (range) |
|---|---|
| `projectile` | speed 1 to 100 m/s, angle 5 to 90 degrees, gravity 1 to 25 |
| `toss` (ball on a moving train) | train_speed 0 to 60 m/s, throw_speed 1 to 15 m/s |
| `line` (y = ax + b) | a -10 to 10, b -20 to 20 |
| `quadratic` (y = ax^2 + bx + c) | a -5 to 5, b -10 to 10, c -20 to 20 |
| `interest` (added yearly) | amount 100 to 1000000, rate 0 to 30 percent, years 1 to 50 |

Every field is optional and has a default. There is no unit conversion, so a speed given in km/h is left out.
A question that only wants the number ("what will $500 be worth?") still goes to the calculator. The list lives in
`services/frontend/lib/widget.ts`.

## Tables, lists and code

Ordinary GitHub markdown. Code always has a language tag. Leading spaces carry meaning in code and nested lists,
so nothing between the model and the screen may trim them.

## Rules for the renderer

- While a fence is open, show a placeholder or the rows that are complete.
- If a finished block does not parse, show it as a table or as plain code. Never draw an empty or guessed chart.
- Treat everything in a block as untrusted text and escape it.

## Training and testing it (r8)

r8 is r7's data plus the format rows, started from r6 with r7's settings, so the difference between r7 and r8 is
those rows and the extra updates they add (about 1.7M tokens, so roughly 13 more steps). Run it on the same GPU box straight after r7:

```bash
bash runs/sft_r8.sh data     # CPU: 5,597 rows, 200 of them for validation
bash runs/sft_r8.sh train
bash runs/sft_r8.sh eval     # intent test for r6, r7 and r8, then r7's checks on r8
```

`scripts/eval_answer_formats.py` asks 43 hand-written questions in normal and thinking mode. Their wording and
topics are not in the training templates. It scores intent (right kind of answer), valid (the block parses) and
correct (values match, code runs). r8 is worth deploying if, against r7:

1. intent and correct are clearly higher. With 43 questions per mode, 2 or 3 answers either way can be chance.
2. r7's 7 tool probes still pass, and agent, recall, ARC, MMLU and GSM8K scores are no worse beyond noise.

What this cannot fix: the rows are templates, so wording far from them may still get the wrong format, and a model
of this size may miscopy long or many-digit numbers. If intent is good but `correct` is low, have the server copy
the numbers from the message instead of adding more rows.
