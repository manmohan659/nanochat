"""
Score base and chat checkpoints on the same multiple-choice questions, in three ways, to find
where general knowledge was lost: before SFT (pretraining) or during the SFT rounds.

  chat    The chat template and letter choice of scripts/chat_eval.py (its categorical path).
          Only meaningful for chat checkpoints: a base model has never seen the chat tokens.
  letter  Plain text, five solved examples, then "Answer:". The model picks the letter with the
          highest probability. Same prompt for every checkpoint, so base and chat compare fairly.
  cloze   Plain text "Question: ...\\nAnswer:" and the log-probability of each answer's own text,
          divided by its length in bytes (acc_norm). Needs no letter skill at all, so it separates
          "does not know" from "cannot answer in the letter format".

The questions are the first 400 test questions of each task after the same shuffle as
tasks/mmlu.py and tasks/arc.py, so `chat` scores match chat_eval.py -x 400. The five solved
examples come from the MMLU dev split and the ARC train split, never from the test questions.
Every answer is saved, so two checkpoints can be compared question by question.

  python -m scripts.diagnose_mc --source sft --tag d24-sft-r6 --step 754 --out r6.json
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import time

import torch

TASKS = ("ARC-Easy", "ARC-Challenge", "MMLU")
SHOTS = 5
HEADER = "The following are multiple choice questions, with answers.\n\n"


def load_items(task: str, count: int):
    """Test questions in chat_eval's order, and the solved examples for the letter prompt."""
    from datasets import load_dataset
    if task == "MMLU":
        test = load_dataset("cais/mmlu", "all", split="test").shuffle(seed=42)
        shots = load_dataset("cais/mmlu", "all", split="dev").shuffle(seed=42)
        convert = lambda r: {"question": r["question"], "choices": list(r["choices"]),
                             "labels": ["A", "B", "C", "D"], "answer": int(r["answer"])}
    else:
        test = load_dataset("allenai/ai2_arc", task, split="test").shuffle(seed=42)
        shots = load_dataset("allenai/ai2_arc", task, split="train").shuffle(seed=42)
        convert = lambda r: {"question": r["question"], "choices": list(r["choices"]["text"]),
                             "labels": list(r["choices"]["label"]),
                             "answer": list(r["choices"]["label"]).index(r["answerKey"])}
    items = [convert(test[i]) for i in range(min(count, len(test)))]
    examples = [convert(shots[i]) for i in range(SHOTS)]
    return items, examples


def chat_conversation(item):
    """The conversation tasks/mmlu.py and tasks/arc.py build, without the datasets objects."""
    from tasks.common import render_mc
    return {"messages": [{"role": "user", "content": render_mc(item["question"], item["labels"], item["choices"])},
                         {"role": "assistant", "content": item["labels"][item["answer"]]}],
            "letters": item["labels"]}


def letter_block(item, with_answer: bool) -> str:
    text = f"Question: {item['question']}\n"
    text += "".join(f"{label}. {choice}\n" for label, choice in zip(item["labels"], item["choices"]))
    text += "Answer:"
    if with_answer:
        text += f" {item['labels'][item['answer']]}\n\n"
    return text


def letter_prompt(item, examples) -> str:
    return HEADER + "".join(letter_block(e, True) for e in examples) + letter_block(item, False)


def cloze_prompt(item) -> str:
    return f"Question: {item['question']}\nAnswer:"


def _batches(seqs, bos, batch_size, device):
    for start in range(0, len(seqs), batch_size):
        batch = seqs[start:start + batch_size]
        width = max(map(len, batch))
        yield start, batch, torch.tensor([s + [bos] * (width - len(s)) for s in batch], dtype=torch.long, device=device)


@torch.no_grad()
def next_token_logprobs(model, prompts, token_ids, bos, batch_size=8):
    """For each prompt, the log-probability of each candidate next token: [[logp of token_ids[i][j]]]."""
    out = []
    for start, batch, ids in _batches(prompts, bos, batch_size, model.get_device()):
        logits = model(ids)
        for row, prompt in enumerate(batch):
            logp = torch.log_softmax(logits[row, len(prompt) - 1].float(), dim=-1)
            out.append([logp[t].item() for t in token_ids[start + row]])
    return out


@torch.no_grad()
def continuation_logprobs(model, pairs, bos, batch_size=8):
    """Sum of log-probabilities of each continuation given its prompt. pairs: [(prompt_ids, cont_ids)]."""
    out = []
    for _, batch, ids in _batches([p + c for p, c in pairs], bos, batch_size, model.get_device()):
        logits = model(ids)
        for row, seq in enumerate(batch):
            p, c = pairs[len(out)]
            positions = torch.arange(len(p) - 1, len(seq) - 1, device=ids.device)
            logp = torch.log_softmax(logits[row, positions].float(), dim=-1)
            out.append(logp.gather(1, torch.tensor(c, device=ids.device)[:, None]).sum().item())
    return out


def summarise(predictions, items):
    passed = sum(p == item["answer"] for p, item in zip(predictions, items))
    picked = collections.Counter(items[i]["labels"][p] if p < len(items[i]["labels"]) else "?"
                                 for i, p in enumerate(predictions))
    return {"passed": passed, "total": len(items), "picked": dict(sorted(picked.items())), "predictions": predictions,
            "correct": [int(p == item["answer"]) for p, item in zip(predictions, items)]}


def pick(scores_per_item):
    return [max(range(len(s)), key=s.__getitem__) for s in scores_per_item]


def score_task(model, tokenizer, items, examples, with_chat: bool, batch_size: int):
    bos = tokenizer.get_bos_token_id()
    encode = lambda text: tokenizer.encode(text)
    result = {}
    def choose(prompts, texts):
        """Highest-probability label per item: one forward pass when every label is a single token."""
        tokens = [[encode(t) for t in row] for row in texts]
        if all(len(t) == 1 for row in tokens for t in row):
            return pick(next_token_logprobs(model, prompts, [[t[0] for t in row] for row in tokens], bos, batch_size))
        pairs = [(p, t) for p, row in zip(prompts, tokens) for t in row]
        owners = [i for i, row in enumerate(tokens) for _ in row]
        return pick(_group(continuation_logprobs(model, pairs, bos, batch_size), owners, len(prompts)))
    if with_chat:
        # Same as chat_eval.run_categorical_eval: logits after <|assistant_start|>, restricted to the letters
        prompts = [tokenizer.render_for_completion(chat_conversation(item)) for item in items]
        result["chat"] = summarise(choose(prompts, [item["labels"] for item in items]), items)
    prompts = [[bos] + encode(letter_prompt(item, examples)) for item in items]
    result["letter"] = summarise(choose(prompts, [[" " + label for label in item["labels"]] for item in items]), items)
    pairs, owners, lengths = [], [], []
    for i, item in enumerate(items):
        prompt = [bos] + encode(cloze_prompt(item))
        for choice in item["choices"]:
            pairs.append((prompt, encode(" " + choice)))
            owners.append(i)
            lengths.append(max(1, len((" " + choice).encode("utf-8"))))
    raw = continuation_logprobs(model, pairs, bos, batch_size)
    result["cloze"] = summarise(pick(_group([r / n for r, n in zip(raw, lengths)], owners, len(items))), items)
    result["cloze_unnormalised"] = summarise(pick(_group(raw, owners, len(items))), items)
    return result


def _group(values, owners, count):
    groups = [[] for _ in range(count)]
    for value, owner in zip(values, owners):
        groups[owner].append(value)
    return groups


def run(source, tag, step, out, count=400, batch_size=8, tasks=TASKS, device=None, load_items_fn=load_items):
    from nanochat.checkpoint_manager import load_model
    from nanochat.common import autodetect_device_type
    device = torch.device(device or autodetect_device_type())
    started = time.time()
    model, tokenizer, meta = load_model(source, device, phase="eval", model_tag=tag, step=step)
    report = {"kind": "mc_diagnosis", "source": source, "tag": tag, "step": step,
              "sequence_len": meta.get("model_config", {}).get("sequence_len"),
              "methods": "chat = chat_eval categorical; letter = 5-shot plain text, letter logits; "
                         "cloze = answer text log-probability per byte (acc_norm)",
              "tasks": {}}
    for task in tasks:
        items, examples = load_items_fn(task, count)
        report["tasks"][task] = score_task(model, tokenizer, items, examples, with_chat=source != "base", batch_size=batch_size)
        line = ", ".join(f"{m} {r['passed']}/{r['total']}" for m, r in report["tasks"][task].items())
        print(f"{tag} step {step} {task}: {line}", flush=True)
    report["seconds"] = round(time.time() - started, 1)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(report, f)
    os.replace(tmp, out)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", choices=["base", "sft"], required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--step", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--count", type=int, default=400)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()
    run(args.source, args.tag, args.step, args.out, args.count, args.batch_size)


if __name__ == "__main__":
    main()
