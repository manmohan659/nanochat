"""
Send fixed chats to the real model through modal/serve.py, without deploying anything.

  modal run modal/smoke.py

This is a temporary app with one L4 and no web address: it ends with the command, and at the
latest after 15 minutes. The live app is not touched. The requests in modal/smoke_requests.json are what
chat-api sends, and replies are printed and written to smoke_replies.json.
"""
import json
import os
import sys
import time

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import serve  # noqa: E402

app = modal.App("samosachaat-smoke")
image = serve.inference_image.add_local_file(os.path.join(HERE, "serve.py"), "/root/serve.py")


@app.function(image=image, gpu=serve.GPU_TYPE, timeout=900, max_containers=1, scaledown_window=2,
              volumes={"/weights": serve.volume.read_only()},
              secrets=[modal.Secret.from_name(serve.TAVILY_SECRET_NAME)])
async def chat(cases: list[dict]):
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
        yield {"name": case["name"], "expect": case["expect"], "text": text, "end": end,
               "first_token_s": round(first or 0, 2), "total_s": round(time.time() - start, 2)}


@app.local_entrypoint()
def main():
    with open(os.path.join(HERE, "smoke_requests.json"), encoding="utf-8") as f:
        cases = json.load(f)
    replies = []
    for reply in chat.remote_gen(cases):
        replies.append(reply)
        with open("smoke_replies.json", "w", encoding="utf-8") as f:
            json.dump(replies, f, indent=1, ensure_ascii=False)
        print(f"\n=== {reply['name']} | first {reply['first_token_s']}s, total {reply['total_s']}s, {reply['end']}")
        print(f"expect: {reply['expect']}\n{reply['text']}", flush=True)
