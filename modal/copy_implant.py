"""
Test the hand-written copy circuit on the real r6 weights. Prints a table and saves every reply.

  modal run modal/copy_implant.py

Uses the production GPU type, packages and weights in a separate app. The weights are mounted
read-only and the live app is not touched. The job is killed after 30 minutes.
"""
import json
import os
import sys

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE) if modal.is_local() else "/repo"
sys.path[:0] = [REPO, os.path.join(REPO, "modal")]
import serve  # noqa: E402  production image, volume, GPU type and model tag

app = modal.App("samosachaat-copy-implant")
image = serve.inference_image
if modal.is_local():
    for folder in ("modal", "experiments"):
        image = image.add_local_dir(os.path.join(REPO, folder), f"/repo/{folder}", ignore=["**/__pycache__/**"])


@app.function(image=image, gpu=serve.GPU_TYPE, timeout=1800, volumes={"/weights": serve.volume.read_only()})
def evaluate(n: int) -> dict:
    import torch
    from _model import GPT, GPTConfig
    from _tokenizer import get_tokenizer
    from _tools import build_default_tool_registry
    from experiments.copy_implant.evaluate import run

    folder = f"/weights/{serve.MODEL_TAG}"
    with open(f"{folder}/meta.json") as f:
        meta = json.load(f)
    raw = dict(meta.get("model_config", meta))
    raw.setdefault("sequence_len", raw.get("n_positions") or raw.get("n_ctx") or 2048)
    raw.setdefault("window_pattern", "L")
    config = GPTConfig(**{k: v for k, v in raw.items() if k in GPTConfig.__dataclass_fields__})
    state = torch.load(f"{folder}/model.pt", map_location="cuda", weights_only=True)
    state = {k.removeprefix("_orig_mod."): v.float() if v.is_floating_point() else v for k, v in state.items()}
    host = GPT(config)
    host.load_state_dict(state, strict=True, assign=True)
    host.to("cuda").eval()
    host.init_rotary(device="cuda", dtype=torch.float32)
    report = run(host, get_tokenizer(folder), build_default_tool_registry(), "cuda", n=n)
    return {"model": serve.MODEL_TAG, "gpu": torch.cuda.get_device_name(), "torch": torch.__version__, **report}


@app.local_entrypoint()
def main(n: int = 120):
    report = evaluate.remote(n)
    out = os.path.join(REPO, "experiments", "copy_implant", f"results-{report['model']}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    for arm, k in report["correct"].items():
        print(f"{arm:15s} {k:4d} / {report['n']}   {report['seconds'][arm]} s")
    print("silent on ordinary prompts:", report["silent_on_ordinary_prompts"])
    print("saved", out)
