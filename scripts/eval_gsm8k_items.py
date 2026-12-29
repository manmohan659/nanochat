"""
GSM8K scored the way scripts/chat_eval.py scores it (first N test questions after its shuffle,
greedy, 512 new tokens, calculator on), but saving every outcome so two checkpoints can be
compared question by question. Progress is saved every 10 questions and a rerun continues.

  python -m scripts.eval_gsm8k_items --tag d24-sft-r6 --step 754 --out r6_gsm8k.json
"""
import argparse
import json
import os


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--source", default="sft")
    p.add_argument("--tag", required=True)
    p.add_argument("--step", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--count", type=int, default=400)
    p.add_argument("--max-new-tokens", type=int, default=512)
    a = p.parse_args()

    from nanochat.checkpoint_manager import load_model
    from nanochat.common import autodetect_device_type, compute_init
    from nanochat.engine import Engine
    from tasks.gsm8k import GSM8K

    *_, device = compute_init(autodetect_device_type())
    model, tokenizer, _ = load_model(a.source, device, phase="eval", model_tag=a.tag, step=a.step)
    engine = Engine(model, tokenizer)  # as chat_eval: the engine runs calculator calls itself
    task = GSM8K(subset="main", split="test")
    count = min(a.count, len(task))
    state = {"tag": a.tag, "step": a.step, "count": count, "outcomes": []}
    if os.path.exists(a.out):
        saved = json.load(open(a.out))
        if (saved["tag"], saved["step"], saved["count"]) == (a.tag, a.step, count):
            state = saved

    def save():
        state["passed"], state["total"] = sum(state["outcomes"]), len(state["outcomes"])
        with open(a.out + ".tmp", "w") as f:
            json.dump(state, f)
        os.replace(a.out + ".tmp", a.out)

    for i in range(len(state["outcomes"]), count):
        conversation = task[i]
        prompt = tokenizer.render_for_completion(conversation)
        results, _ = engine.generate_batch(prompt, num_samples=1, max_tokens=a.max_new_tokens, temperature=0.0, top_k=50)
        completion = tokenizer.decode(results[0][len(prompt):])
        state["outcomes"].append(int(bool(task.evaluate(conversation, completion))))
        if len(state["outcomes"]) % 10 == 0:
            save()
            print(f"{a.tag}: {sum(state['outcomes'])}/{len(state['outcomes'])}", flush=True)
    save()
    print(f"{a.tag} GSM8K: {state['passed']}/{state['total']}")


if __name__ == "__main__":
    main()
