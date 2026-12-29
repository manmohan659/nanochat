"""
How long a context can the live checkpoint really use?

    modal run modal/eval_context.py

Reads the weights that serve.py already stored in the Modal volume and measures
recall of the first message at each length. It does not touch the live endpoint.
Each length runs with two window sizes for the sliding-window layers: 1024, which
r6's chat training used, and 4096, which its earlier 16K training used.
"""
from __future__ import annotations

import modal

MODEL_DIR = "/weights/d24-sft-r6"  # keep in step with MODEL_TAG in serve.py
LENGTHS = [500, 1000, 2000, 3000, 4000, 6000, 8000, 12000, 16000]
HELPERS = ["_model.py", "_load.py", "_context.py", "_generate.py", "_tokenizer.py", "_recall.py"]

app = modal.App("samosachaat-context-eval")
image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "torch==2.5.1", "numpy", "tiktoken>=0.11.0", extra_index_url="https://download.pytorch.org/whl/cu124"
)
for name in HELPERS:
    image = image.add_local_file(f"modal/{name}", f"/root/{name}")


@app.function(
    image=image,
    gpu="L4",
    volumes={"/weights": modal.Volume.from_name("samosachaat-weights")},
    timeout=3600,
)
def evaluate(lengths: list[int]) -> dict:
    import torch
    from _load import load_model
    from _recall import measure
    from _tokenizer import get_tokenizer

    model, config = load_model(MODEL_DIR, torch.device("cuda"))
    tokenizer = get_tokenizer(MODEL_DIR)
    results = {"trained_length": config.sequence_len, "windows": {}}
    trained = list(model.window_sizes)
    for window in (1024, 4096):
        model.window_sizes = [(w if w < 0 else window, r) for w, r in trained]
        results["windows"][str(window)] = measure(model, tokenizer, lengths)
    return results


@app.local_entrypoint()
def main():
    import json

    results = evaluate.remote(LENGTHS)
    print(f"Trained length: {results['trained_length']} tokens")
    print("tokens   recall, 1024 window   recall, 4096 window")
    for small, large in zip(results["windows"]["1024"], results["windows"]["4096"]):
        print(f"{small['length']:>6}   {small['correct']:>2}/{small['total']}"
              f"                 {large['correct']:>2}/{large['total']}")
    with open("context_eval.json", "w") as f:
        json.dump(results, f, indent=2)
    print("Replies that missed the fact are in context_eval.json")
