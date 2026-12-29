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

## Tables, lists and code

Ordinary GitHub markdown. Code always has a language tag. Leading spaces carry meaning in code and nested lists,
so nothing between the model and the screen may trim them.

## Rules for the renderer

- While a fence is open, show a placeholder or the rows that are complete.
- If a finished block does not parse, show it as a table or as plain code. Never draw an empty or guessed chart.
- Treat everything in a block as untrusted text and escape it.
