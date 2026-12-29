# samosaChaat local checkpoint · 28 December 2026

Branch `codex/samosachaat-continuation`, based on canonical master `de39473`.
The application checkpoint is `04a85c2`. The branch also contains the R7 runner
(`265dc1d`), agent and API changes (`c6cfa43`), landing patch (`d5f8ff4`) and
the Thar and calendar integration (`08c03eb`, from Claude tips `351b2f3` and
`7714bc2`). The separate 51lzcz experiment is excluded. All changes are local.

## Training and stop conditions

At 23:10 PST, Modal showed deployed inference (zero tasks) and detached R6 baseline
`ap-7cGkdo1urlDpLJYhkKvbGb` (one task). The last logged progress was 175/1006,
GSM8K, at 26.8 minutes. The watchdog last reported detached at 23:08. Volume
`samosachaat-evals` held the JSONL and overlap artifacts for `a3cea376`.
The expected final `d24-sft-r6-a3cea376.json` was absent. No duplicate or R7 job
was started. Check again before acting. No model improvement has been measured.

The [R7 runbook](r7-training.md) covers the single-H100 180-minute approval, commands,
partial reports, clean-commit requirement, shutdown reserve and separately approved recovery.
The planning allowance is $16. Execution has a time limit. A strict invoice cap requires
account-level controls. Before spending, inspect active jobs and any existing claims,
obtain approval for the image, isolated storage and one attempt, then record its full Git SHA.
Wait for the existing baseline to finish and keep its serving results separate from paired
checkpoint tests. If the attempt ends early, inspect status, logs, snapshots and completed
pairs. Do not silently renew, publish weights, change serving or infer missing results.
Review the proposed thresholds and run the outstanding external 33 probes before promotion.

| CPU verification | Result |
|---|---|
| Pinned real sources and tokenizer, weights skipped | 40,757 training rows, 19,186,995 tokens, longest 13,478 |
| Validation | 818 rows, 379,768 tokens, longest 12,670 |
| Agent evaluation | 100 separate cases |
| Recovery | Tiny two-layer CPU GPT resumed from step 2 and matched uninterrupted final weights and validation exactly |
| Local Modal checks | Module import, CLI help and shell syntax passed. Remote image, volume commits, GPU memory and runtime remain unverified |

## Mobile chat comparison

The baseline and integrated production builds ran on localhost. Five alternating pairs used
fresh Chromium contexts at 360 × 640, en-IN, Asia/Kolkata, 3× CPU slowdown, 220 ms latency
and 1.6 Mbps download. Auth and API fixtures delayed each response by 220 ms. A DOM observer
timed the first textarea and the first fixture text after Enter. These timings exclude real
login, network regions and model inference. They measure DOM updates, not frame presentation.

| Measurement | master | Integrated |
|---|---:|---:|
| Composer in DOM, median ms | 2,725 | 2,718 |
| Script response bytes by composer | 224,731 | 146,712 |
| First reply in DOM, median ms | 784 | 463 |
| First-send POSTs | 2 | 1 |
| Next build first-load JS for /chat | 224 kB | 136 kB |

| Pair | Master composer ms | Integrated composer ms | Master reply ms | Integrated reply ms |
|---|---:|---:|---:|---:|
| 1 | 5127 | 2627 | 798 | 446 |
| 2 | 2679 | 2718 | 668 | 484 |
| 3 | 2704 | 2693 | 784 | 463 |
| 4 | 2728 | 2830 | 699 | 469 |
| 5 | 2725 | 2948 | 1054 | 463 |

The 7 ms composer difference is inconclusive. Script bytes fell 34.7% and median
reply latency fell 40.9%. The first message creates the conversation in the same
authenticated POST. The browser batches stream updates and loads Markdown on demand.
A separate real Next proxy test used a gated local SSE upstream. After a session 503
and retry, the first split UTF-8 token appeared before upstream completion.

The landing handoff measured headline visibility of 2.72 s to 0.49 s at 150 ms and
1.6 Mbps in its separate builds. Integrated verification covered layout and navigation
with JavaScript disabled and mocked signed-in and signed-out sessions. The landing
timing was not repeated on the integrated build.

## Verification and follow-up

- Main CPU suite passed 286 tests with 10 skipped and one slow test deselected.
  The dedicated R7 run passed all eight including the slow recovery test. Counts overlap.
  Existing Python deprecation warnings include use of ast.Num.
- Chat API passed 95 tests, inference 60 and frontend 33. Next production build passed.
  Clock cases include both US DST transitions, midnight in India, invalid or absent
  zones, local Today and Yesterday, and explicit geographic requests. Direct English
  clock answers cover a limited place list. Other questions use model context.
  Indian festivals follow Indian dates. User messages keep their original text.
- Browser checks exercised Thar, Kanchi, Bengal, Kashmir, Kutch, Dhaar, Safar and Plain,
  a Gangaur preview and source links, saved selections, day and night, no art requests
  on Plain, first send, interrupted reply retry, Markdown, multiline input, scrolling,
  jump to latest, 320 × 430 and desktop resizing. The Gangaur preview uses a test override.
- Before any rollout, verify real signed-in traffic, physical iOS and Android keyboards,
  regional time to first token and the deployed proxy path. No production changes were made.

From the repository root with the local environments installed, use Node 22 and set
`CHROME_PATH` to a compatible Chromium executable. Build and serve the frontend locally
before the first two browser scripts. The proxy script starts its own server on port 3721.
For the benchmark, serve an isolated master build on 3714 and the integrated build on 3715.

```bash
NANOCHAT_BASE_DIR="$PWD/dev-ignore/test-base" HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 .venv/bin/python -m pytest -q tests -m 'not slow'
OMP_NUM_THREADS=1 .venv/bin/python -m pytest -q tests/test_r7_run.py
(cd services/chat-api && .venv/bin/python -m pytest -q)
(cd services/inference && .venv/bin/python -m pytest -q)
(cd services/frontend && npm test && npm run build)
PORT=3715 CHROMIUM_PATH="$CHROME_PATH" node scripts/test_landing.cjs
PORT=3715 node scripts/test_chat_mobile.cjs
node scripts/test_chat_proxy.cjs
PORTS=3714,3715 REPEATS=5 node scripts/bench_chat.cjs
```
