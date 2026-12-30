"""
Send fixed chats to the real model through modal/serve.py, without deploying anything.

  modal run modal/smoke.py
  modal run modal/smoke.py --model d24-march    # after: modal run modal/serve.py::download_weights --tag d24-march

This is a temporary app with one L4 and no web address: it ends with the command, and at the
latest after 25 minutes. The live app is not touched. The requests in modal/smoke_requests.json are what
chat-api sends, and replies are printed and written to smoke_replies.json.
"""
import json
import os
import re
import sys
import time

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import serve  # noqa: E402

app = modal.App("samosachaat-smoke")
image = serve.inference_image.add_local_file(os.path.join(HERE, "serve.py"), "/root/serve.py")


@app.function(image=image, gpu=serve.GPU_TYPE, timeout=1500, max_containers=1, scaledown_window=2,
              volumes={"/weights": serve.volume.read_only()},
              secrets=[modal.Secret.from_name(serve.TAVILY_SECRET_NAME)])
async def chat(cases: list[dict], model_tag: str = serve.MODEL_TAG):
    serve.MODEL_TAG = model_tag  # another checkpoint of MODELS in serve.py, for this app alone
    model = serve.Inference._get_user_cls()()
    model.load_model()
    for case in cases:
        start, first, text, end = time.time(), None, "", {}
        response = await model.generate(case["request"])
        async for chunk in response.body_iterator:
            for line in (chunk if isinstance(chunk, str) else chunk.decode()).splitlines():
                if not line.startswith("data: "):
                    continue
                data = json.loads(line[6:])
                if "token" in data:
                    first = first or time.time() - start
                    text += data["token"]
                else:
                    end = data
        yield {**{k: v for k, v in case.items() if k != "request"}, "text": text, "end": end,
               "first_token_s": round(first or 0, 2), "total_s": round(time.time() - start, 2)}


def compare(cases: list[dict], out: str, model: str):
    """Count, for each variant, how many replies hold the right answer, repeat themselves or leak the clock text."""
    replies, table = [], {}
    for reply in chat.remote_gen(cases, model):
        answer = reply["text"].split("</think>")[-1]
        lines = [line.strip() for line in answer.splitlines() if len(line.strip()) > 20]
        # The same line three times, ignoring numbers, as in "Day 41: ... Day 42: ..."
        shapes = [re.sub(r"\d+", "#", line) for line in lines]
        reply["right"] = bool(re.search(reply["good"], answer, re.I)) if reply["good"] else None
        reply["repeats"] = any(shapes.count(shape) >= 3 for shape in shapes)
        reply["leak"] = bool(re.search(r"Asia/|Kolkata|locale|en-IN|local time|UTC|\+05:30", reply["text"]))
        replies.append(reply)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(replies, f, indent=1, ensure_ascii=False)
        row = table.setdefault((reply["name"], reply["variant"]), {"n": 0, "right": 0, "repeats": 0, "leak": 0, "cut": 0})
        row["n"] += 1
        for key in ("right", "repeats", "leak"):
            row[key] += bool(reply[key])
        row["cut"] += reply["end"].get("finish_reason") != "stop"
    for (name, variant), row in table.items():
        print(f"{name:22} {variant:10} {row}")
    for variant in dict.fromkeys(case["variant"] for case in cases):
        rows = [r for r in replies if r["variant"] == variant]
        checked = [r for r in rows if r["right"] is not None]
        print(f"TOTAL {variant}: right {sum(r['right'] for r in checked)}/{len(checked)}, repeats {sum(r['repeats'] for r in rows)}, "
              f"leaks {sum(r['leak'] for r in rows)}, of {len(rows)} replies")


@app.local_entrypoint()
def main(requests: str = "smoke_requests.json", out: str = "smoke_replies.json", only: str = "", model: str = serve.MODEL_TAG):
    with open(os.path.join(HERE, requests), encoding="utf-8") as f:
        cases = [case for case in json.load(f) if only in ("", case["name"])]
    if "variant" in cases[0]:
        return compare(cases, out, model)
    replies = []
    for reply in chat.remote_gen(cases, model):
        replies.append(reply)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(replies, f, indent=1, ensure_ascii=False)
        print(f"\n=== {reply['name']} | first {reply['first_token_s']}s, total {reply['total_s']}s, {reply['end']}")
        print(f"expect: {reply['expect']}\n{reply['text']}", flush=True)
