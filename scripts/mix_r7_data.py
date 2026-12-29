#!/usr/bin/env python3
"""
Build the r7 training mixture from the generated rows and the existing SFT files.

The older files store tool calls as marker TEXT inside a plain string. Trained that way,
the markers are ordinary characters and the tool RESULT is supervised too, so the model
learns to write its own fake results. This script turns them into typed parts, which
render as real special tokens with the tool result masked out of the loss.

  python -m scripts.mix_r7_data --source joint_train.jsonl:6 --source tool_use/sft_train.jsonl:2 \\
    --val-source joint_val.jsonl --train-out r7_joint_train.jsonl --val-out r7_joint_val.jsonl
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import re

from nanochat.tools import TOOL_CALL_END, TOOL_CALL_START, TOOL_RESULT_END, TOOL_RESULT_START, parse_tool_call_payload, serialize_tool_call
from scripts.gen_joint_think_tool import HELD_OUT, normalize_question, write_jsonl

THINK_OPEN, THINK_CLOSE = "<think>", "</think>"
MARKERS = (TOOL_CALL_START, TOOL_CALL_END, TOOL_RESULT_START, TOOL_RESULT_END)
BLOCK_RE = re.compile(
    f"({re.escape(TOOL_CALL_START)}.*?{re.escape(TOOL_CALL_END)}|{re.escape(TOOL_RESULT_START)}.*?{re.escape(TOOL_RESULT_END)})", re.DOTALL
)


class Rejected(ValueError):
    pass


def parse_content(content) -> str | list[dict]:
    """Turn marker text in an assistant string into typed parts."""
    if not isinstance(content, str) or not any(m in content for m in MARKERS):
        return content
    parts = []
    for piece in BLOCK_RE.split(content):
        if piece.startswith(TOOL_CALL_START) and piece.endswith(TOOL_CALL_END):
            payload = piece[len(TOOL_CALL_START) : -len(TOOL_CALL_END)]
            if payload.strip().startswith("{"):  # one canonical JSON layout for every call
                call = parse_tool_call_payload(payload)
                payload = serialize_tool_call(call.tool_name, call.arguments)
            parts.append({"type": "python", "text": payload})
        elif piece.startswith(TOOL_RESULT_START) and piece.endswith(TOOL_RESULT_END):
            parts.append({"type": "python_output", "text": piece[len(TOOL_RESULT_START) : -len(TOOL_RESULT_END)]})
        elif any(m in piece for m in MARKERS):
            raise Rejected("unbalanced tool markers")
        elif piece:
            parts.append({"type": "text", "text": piece})
    return parts


def check_assistant(content) -> None:
    parts = content if isinstance(content, list) else [{"type": "text", "text": content}]
    kinds = ["call" if p["type"] in ("python", "tool_call") else "result" if p["type"] in ("python_output", "tool_result") else "text" for p in parts]
    tools = [k for k in kinds if k != "text"]
    if tools != ["call", "result"] * (len(tools) // 2):
        raise Rejected("tool call and result do not alternate")
    text = "".join(p["text"] for p, k in zip(parts, kinds) if k == "text")
    if text.count(THINK_OPEN) != text.count(THINK_CLOSE) or text.count(THINK_OPEN) > 1:
        raise Rejected("think block not closed exactly once")
    # The answer is what follows the last tool result and the think block
    tail = parts[-1]["text"] if kinds and kinds[-1] == "text" else ""
    if not tail.split(THINK_CLOSE)[-1].strip():
        raise Rejected("no answer after thinking or tool result")
    if tools and THINK_CLOSE in text:
        before = "".join(p["text"] for p, k in zip(parts[: kinds.index("call")], kinds) if k == "text")
        if THINK_CLOSE not in before:
            raise Rejected("tool call inside the think block")


def normalize_row(row) -> list[dict]:
    messages = row.get("messages") if isinstance(row, dict) else row
    if not isinstance(messages, list):
        raise Rejected("not a conversation")
    messages = [{"role": m.get("role"), "content": m.get("content")} for m in messages]
    if len(messages) > 1 and messages[0]["role"] == "system" and messages[1]["role"] == "user":
        messages[1]["content"] = f"{messages[0]['content']}\n\n{messages[1]['content']}"
        messages = messages[1:]
    if len(messages) < 2 or len(messages) % 2:
        raise Rejected("does not end with an assistant message")
    for i, message in enumerate(messages):
        if message["role"] != ("user" if i % 2 == 0 else "assistant"):
            raise Rejected("roles do not alternate")
        if i % 2 == 0:
            if not isinstance(message["content"], str):
                raise Rejected("user content is not text")
        else:
            if not message["content"]:
                raise Rejected("empty assistant message")
            message["content"] = parse_content(message["content"])
            check_assistant(message["content"])
    return messages


def load_clean(path: str, blocked: set[str]) -> list[list[dict]]:
    """Unique, valid conversations from one file. Repeats (old upsampling) are collapsed."""
    rows, seen, dropped = [], set(), collections.Counter()
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                messages = normalize_row(json.loads(line))
            except json.JSONDecodeError:
                dropped["bad JSON"] += 1
                continue
            except Rejected as exc:
                dropped[str(exc)] += 1
                continue
            key = json.dumps(messages, sort_keys=True)
            if key in seen:
                dropped["duplicate row"] += 1
            elif any(normalize_question(m["content"]) in blocked for m in messages[::2]):
                dropped["held-out question"] += 1
            else:
                seen.add(key)
                rows.append(messages)
    print(f"{path}: kept {len(rows)}, dropped {dict(dropped) or 0}")
    if not rows:
        raise SystemExit(f"No usable rows in {path}")
    return rows


def main():
    parser = argparse.ArgumentParser(description="Build the r7 SFT mixture")
    parser.add_argument("--source", action="append", required=True, metavar="PATH:WEIGHT", help="training file and how many times to repeat it")
    parser.add_argument("--val-source", action="append", required=True, metavar="PATH", help="validation file; its first questions are removed from training")
    parser.add_argument("--train-out", default="r7_joint_train.jsonl")
    parser.add_argument("--val-out", default="r7_joint_val.jsonl")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    val = [row for path in args.val_source for row in load_clean(path, HELD_OUT)]
    blocked = HELD_OUT | {normalize_question(row[0]["content"]) for row in val}
    train = []
    for source in args.source:
        path, _, weight = source.rpartition(":")
        if not path or not weight.isdigit():
            parser.error(f"--source must look like PATH:WEIGHT, got {source}")
        train.extend(load_clean(path, blocked) * int(weight))
    random.Random(args.seed).shuffle(train)
    write_jsonl(args.train_out, train)
    write_jsonl(args.val_out, val)
    print(f"Wrote {len(train)} train rows to {args.train_out} and {len(val)} val rows to {args.val_out}")


if __name__ == "__main__":
    main()
