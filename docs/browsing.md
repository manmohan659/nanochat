# Browsing: search, open pages, answer from them

`open_page` is a tool next to `web_search` and `calculator`. Code: `modal/_browse.py`.

| Call | What it does |
| --- | --- |
| `{"result": 2, "find": "..."}` | opens result 2 of the latest search in this reply |
| `{"url": "...", "find": "..."}` | opens a link that the user sent in this conversation |

It returns the page's title, address and up to three passages (800 characters each) that match `find`.

## Who decides to open a page

- **Checkpoints up to r7:** the server. When the last message has one or two links, it opens them and writes
  the best passage, or two for a question about the whole page, with its source. That is the whole reply:
  r6 copied the page's raw data after it when it was tried. The model itself never opens pages.
- **Checkpoints trained with `chat_sft --browse`:** the model. It may make up to six tool calls in a reply.
  The query classifier is off unless the user switches web search on, and search results come without
  Tavily's summary, so the model has to read. No checkpoint is trained this way yet.

## Limits

- Only search results and the user's own links can be opened. Text on a page cannot send the model to another
  address, so a page cannot smuggle chat text out through a link.
- Tavily fetches the page, not our server. Private addresses, ports and logins in links are refused as well.
- `open_page` needs `TAVILY_API_KEY`. Without it, nothing changes. Tavily bills opened pages on top of searches.
- Pages are read, not used: no clicking, forms, sign-ins or pages that need a browser to load.
- What a page says can still be wrong or try to steer the answer. The source is always shown.

## Training data

    python -m scripts.gen_browse_steps --train-out browse_train.jsonl --val-out browse_val.jsonl --eval-out browse_eval.jsonl

The questions, pages and answers are from HotpotQA (Yang et al. 2018, CC BY-SA 4.0): real questions that need
facts from two Wikipedia pages. If you publish the rows, credit HotpotQA and keep that licence. Four kinds, in
equal parts: open two results, follow one page to the next, read two links, and say plainly that a page is missing.
Tasks for scoring come from HotpotQA's validation split. The rows have the special-token tool format, so train
with `--tool-markers special --browse`, and keep them a small share of a broad SFT mix (about 4% of tokens).

Score with `python -m scripts.eval_agent --tag TAG --step STEP --tasks browse_eval.jsonl`. It reports right answers, right pages
opened, quotes that are really on the opened pages, and replies that finished.

Tool results may use a quarter of the context. At 4,096 tokens that is about two short pages, so model-led browsing
should wait for a checkpoint that works at 16K.

Not proven yet: the generator has only run on hand-written records in HotpotQA's format, and no model has been trained or scored on this.
