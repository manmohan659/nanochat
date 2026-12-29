"""
RL on tasks whose answers can be checked automatically: generated reasoning and tool
tasks (tasks/verifiable.py) mixed with the GSM8K training set.

Same simplified GRPO/REINFORCE as scripts/chat_rl.py: on policy, advantage = reward minus
the mean reward of the samples of the same prompt. A prompt whose samples all score the
same therefore teaches nothing, so the share of prompts with varying rewards is logged
and the run stops early if it stays near zero.

1 GPU:
python -m scripts.chat_tool_rl --model-tag=d24-sft-r7

8 GPUs:
torchrun --standalone --nproc_per_node=8 -m scripts.chat_tool_rl -- --model-tag=d24-sft-r7

See dev/TOOL_RL.md for the evaluation before and after, and the cost estimate.
"""

import argparse
import itertools
import json
import os
from collections import deque

import torch
import torch.distributed as dist
import wandb

from nanochat.checkpoint_manager import load_model, save_checkpoint
from nanochat.common import DummyWandb, autodetect_device_type, compute_cleanup, compute_init, get_base_dir, print0
from nanochat.engine import Engine
from nanochat.tools import DEFAULT_TOOL_SCHEMA
from scripts.rl_eval import evaluate, grade, summarize
from tasks.common import TaskMixture
from tasks.verifiable import VerifiableGSM8K, VerifiableTask, build_offline_registry, make_rows

# The last problems of the GSM8K *training* set are held back to follow progress. The test
# set is only touched by scripts/rl_eval.py, so it plays no part in choosing a checkpoint.
GSM8K_VAL_SIZE = 500

parser = argparse.ArgumentParser(description="RL on automatically checkable reasoning and tool tasks")
parser.add_argument("--run", type=str, default="dummy", help="wandb run name ('dummy' disables wandb logging)")
parser.add_argument("--device-type", type=str, default="", help="cuda|cpu|mps (empty = autodetect)")
# Model
parser.add_argument("--model-tag", type=str, default=None, help="SFT model tag to load from")
parser.add_argument("--model-step", type=int, default=None, help="SFT model step to load from")
parser.add_argument("--output-tag", type=str, default=None, help="tag to save under in chatrl_checkpoints (default: the model tag)")
# Tasks
parser.add_argument("--train-examples", type=int, default=3000, help="number of generated training tasks")
parser.add_argument("--train-jsonl", type=str, default=None, help="use these rows (see scripts/build_rl_tasks.py) instead of generating them")
parser.add_argument("--gsm8k", type=int, default=1, help="1 = mix in the GSM8K training set, 0 = generated tasks only")
# Horizon and batch sizes
parser.add_argument("--num-epochs", type=int, default=1, help="epochs over the task mixture")
parser.add_argument("--num-steps", type=int, default=-1, help="stop after this many steps (-1 = full epochs)")
parser.add_argument("--device-batch-size", type=int, default=8, help="max batch size per forward pass")
parser.add_argument("--examples-per-step", type=int, default=16, help="prompts per optimization step across all ranks")
parser.add_argument("--num-samples", type=int, default=16, help="samples per prompt")
# Generation
parser.add_argument("--max-new-tokens", type=int, default=512, help="max tokens per reply, tool results included")
parser.add_argument("--temperature", type=float, default=1.0, help="sampling temperature")
parser.add_argument("--top-k", type=int, default=50, help="top-k sampling (0 disables)")
# Optimization
parser.add_argument("--embedding-lr", type=float, default=0.2, help="embedding LR")
parser.add_argument("--unembedding-lr", type=float, default=0.004, help="unembedding LR")
parser.add_argument("--matrix-lr", type=float, default=0.02, help="matrix LR")
parser.add_argument("--weight-decay", type=float, default=0.0, help="weight decay")
parser.add_argument("--init-lr-frac", type=float, default=0.05, help="initial LR multiplier")
# Evaluation, checkpoints and safety
parser.add_argument("--eval-every", type=int, default=60, help="evaluate every N steps")
parser.add_argument("--eval-examples", type=int, default=200, help="examples per evaluation set")
parser.add_argument("--save-every", type=int, default=60, help="save every N steps")
parser.add_argument("--min-varied", type=float, default=0.05, help="stop if fewer than this share of prompts had varying rewards over the last 20 steps (0 disables)")
parser.add_argument("--log-rollouts", type=str, default=None, help="append graded samples of rank 0 to this JSONL file")
args = parser.parse_args()
user_config = vars(args).copy()
if args.num_samples < 2:
    parser.error("--num-samples must be at least 2, or every advantage is zero")
if args.num_samples % args.device_batch_size != 0:
    parser.error("--num-samples must be divisible by --device-batch-size")

device_type = autodetect_device_type() if args.device_type == "" else args.device_type
ddp, ddp_rank, ddp_local_rank, ddp_world_size, device = compute_init(device_type)
master_process = ddp_rank == 0
assert args.examples_per_step % ddp_world_size == 0, "examples_per_step must be divisible by the number of ranks"
examples_per_rank = args.examples_per_step // ddp_world_size

use_dummy_wandb = args.run == "dummy" or not master_process
wandb_run = DummyWandb() if use_dummy_wandb else wandb.init(project="nanochat-tool-rl", name=args.run, config=user_config)

model, tokenizer, meta = load_model("sft", device, phase="eval", model_tag=args.model_tag, step=args.model_step)

generated_task = VerifiableTask(filepath=args.train_jsonl) if args.train_jsonl else VerifiableTask(make_rows("train", args.train_examples))
train_tasks = [generated_task]
# Different seed from scripts/rl_eval.py, so that progress is not followed on the final held-out set
val_tasks = {"tools": VerifiableTask(make_rows("heldout", args.eval_examples, seed=1))}
if args.gsm8k:
    from tasks.gsm8k import GSM8K
    gsm8k_size = len(GSM8K(subset="main", split="train"))
    train_tasks.append(VerifiableGSM8K(GSM8K(subset="main", split="train", stop=gsm8k_size - GSM8K_VAL_SIZE)))
    val_tasks["gsm8k"] = VerifiableGSM8K(GSM8K(subset="main", split="train", start=gsm8k_size - GSM8K_VAL_SIZE))
train_task = TaskMixture(train_tasks)
engine = Engine(model, tokenizer, tools=build_offline_registry(generated_task.docs))

num_steps = (len(train_task) // args.examples_per_step) * args.num_epochs
if args.num_steps >= 0:
    num_steps = min(num_steps, args.num_steps)
if num_steps == 0:
    raise ValueError(f"Nothing to do: {len(train_task)} training examples is less than one step of {args.examples_per_step}")
print0(f"Training examples: {len(train_task)} | steps: {num_steps} | sequences per step: {args.examples_per_step * args.num_samples}")


@torch.no_grad()
def get_batch():
    assistant_end = tokenizer.encode_special("<|assistant_end|>") # only used as padding, never in the loss
    for example_idx in itertools.cycle(range(ddp_rank, len(train_task), ddp_world_size)):
        conversation = train_task[example_idx]
        prompt = tokenizer.render_for_completion(conversation)
        model.eval()
        sequences, masks = [], []
        for sampling_step in range(args.num_samples // args.device_batch_size):
            batch_sequences, batch_masks = engine.generate_batch(
                prompt,
                num_samples=args.device_batch_size,
                max_tokens=args.max_new_tokens,
                temperature=args.temperature,
                top_k=args.top_k,
                seed=hash((step, example_idx, sampling_step)) & 0x7FFFFFFF,
            )
            sequences.extend(batch_sequences)
            masks.extend(batch_masks)
        n = len(prompt)
        grades = [grade(tokenizer, conversation["spec"], s[n:], m[n:], args.max_new_tokens) for s, m in zip(sequences, masks)]

        if args.log_rollouts and master_process:
            with open(args.log_rollouts, "a", encoding="utf-8") as f:
                for s, g in zip(sequences, grades):
                    f.write(json.dumps({"step": step, "id": conversation["spec"]["id"], **g, "reply": tokenizer.decode(s[n:])}) + "\n")

        max_length = max(len(s) for s in sequences)
        ids = torch.tensor([s + [assistant_end] * (max_length - len(s)) for s in sequences], dtype=torch.long, device=device)
        mask_ids = torch.tensor([m + [0] * (max_length - len(m)) for m in masks], dtype=torch.long, device=device)
        inputs, targets = ids[:, :-1], ids[:, 1:].clone()
        targets[mask_ids[:, 1:] == 0] = -1 # no loss on the prompt, tool results and padding
        rewards = torch.tensor([g["reward"] for g in grades], dtype=torch.float, device=device)
        yield inputs, targets, rewards - rewards.mean(), grades


def rollout_stats(groups):
    """Averages over all ranks. groups is a list (per prompt) of lists (per sample) of grades."""
    flat = [g for group in groups for g in group]
    spread = [torch.tensor([g["reward"] for g in group]) for group in groups]
    totals = torch.tensor([
        len(flat), sum(g["reward"] for g in flat), sum(g["correct"] for g in flat), sum(g["num_calls"] for g in flat),
        sum(g["problem"] is not None for g in flat), sum(g["problem"] == "truncated" for g in flat),
        sum(g["problem"] == "special_token_spelled_out" for g in flat),
        len(groups), sum(float(r.max() > r.min()) for r in spread), sum(r.std().item() for r in spread),
    ], dtype=torch.float, device=device)
    if ddp:
        dist.all_reduce(totals, op=dist.ReduceOp.SUM)
    samples, reward, correct, calls, problems, truncated, text_markers, prompts, varied, std = totals.tolist()
    return {"reward": reward / samples, "correct": correct / samples, "calls": calls / samples, "malformed": (problems - truncated) / samples,
            "truncated": truncated / samples, "text_markers": text_markers / samples, "varied": varied / prompts, "reward_std": std / prompts}


optimizer = model.setup_optimizer(
    unembedding_lr=args.unembedding_lr,
    embedding_lr=args.embedding_lr,
    matrix_lr=args.matrix_lr,
    weight_decay=args.weight_decay,
)
for group in optimizer.param_groups:
    group["lr"] = group["lr"] * args.init_lr_frac
    group["initial_lr"] = group["lr"]


def run_validation():
    model.eval()
    for name, task in val_tasks.items():
        result = summarize(evaluate(model, tokenizer, task, args.eval_examples, args.max_new_tokens))
        print0(f"Step {step} | val {name}: " + " | ".join(f"{k}={v:.4f}" for k, v in result.items()))
        wandb_run.log({"step": step, **{f"val_{name}/{k}": v for k, v in result.items()}})


def save():
    if not master_process:
        return
    output_tag = args.output_tag or args.model_tag or f"d{model.config.n_layer}"
    checkpoint_dir = os.path.join(get_base_dir(), "chatrl_checkpoints", output_tag)
    save_checkpoint(checkpoint_dir, step, model.state_dict(), None, {
        "step": step,
        "stage": "tool_rl",
        "model_config": model.config.__dict__,
        "user_config": user_config,
        "tool_schema": DEFAULT_TOOL_SCHEMA,
        "source_hf_repo": meta.get("source_hf_repo"),
    })
    print0(f"Saved tool RL checkpoint to {checkpoint_dir}")


recent_varied = deque(maxlen=20)
batch_iterator = get_batch()
for step in range(num_steps):
    if step % args.eval_every == 0:
        run_validation()

    groups = []
    for _ in range(examples_per_rank):
        inputs_all, targets_all, advantages_all, grades = next(batch_iterator)
        groups.append(grades)
        model.train()
        num_passes = inputs_all.size(0) // args.device_batch_size
        for b0 in range(0, inputs_all.size(0), args.device_batch_size):
            inputs = inputs_all[b0:b0 + args.device_batch_size]
            targets = targets_all[b0:b0 + args.device_batch_size]
            advantages = advantages_all[b0:b0 + args.device_batch_size]
            logp = -model(inputs, targets, loss_reduction="none").view_as(inputs)
            num_valid = (targets >= 0).sum().clamp(min=1)
            pg_obj = (logp * advantages.unsqueeze(-1)).sum() / (num_valid * num_passes * examples_per_rank)
            (-pg_obj).backward()

    lrm = 1.0 - step / num_steps
    for group in optimizer.param_groups:
        group["lr"] = group["initial_lr"] * lrm
    optimizer.step()
    model.zero_grad(set_to_none=True)

    stats = rollout_stats(groups)
    print0(f"Step {step}/{num_steps} | " + " | ".join(f"{k}={v:.3f}" for k, v in stats.items()))
    wandb_run.log({"step": step, "lrm": lrm, **{f"train/{k}": v for k, v in stats.items()}})

    if stats["text_markers"] > 0.2:
        raise RuntimeError("The model writes tool markers as plain text instead of special tokens, so its tool calls never run. "
                           "Start from an SFT checkpoint trained with real tool tokens (see dev/TOOL_RL.md).")
    recent_varied.append(stats["varied"])
    if len(recent_varied) == recent_varied.maxlen and sum(recent_varied) / len(recent_varied) < args.min_varied:
        raise RuntimeError("Rewards hardly vary between samples of the same prompt, so there is nothing to learn from. "
                           "Look at --log-rollouts before spending more GPU time.")
    if (step > 0 and step % args.save_every == 0) or step == num_steps - 1:
        save()

step = num_steps
run_validation()
batch_iterator.close()
wandb_run.finish()
compute_cleanup()
