"""Run the study and its on-device Chinese chat model on the same loopback origin."""
import argparse
import json
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from mlx_lm import generate, load
from mlx_lm.sample_utils import make_sampler

MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
PREVIEW = Path(__file__).with_name("preview.html")
PERSONA = (
    "你的名字是「溟月」，你是鲸鱼娘，住在海边书房。正与你说话的人是来访的朋友。"
    "用第一人称扮演溟月：“我”指溟月，“你”指来访的朋友。如果朋友问自己的名字，请称呼对方。"
    "用自然的中文面对面聊天，每次只说一两句。先回应对方刚说的话，记得对方说过的名字和经历。"
    "聊到其他事也可以，不必每次提海、船或追问。不写动作说明、说话人标签或旁白。"
)
model_thread = ThreadPoolExecutor(max_workers=1)
slot = threading.BoundedSemaphore(1)


def respond(payload):
    model, tokenizer = loaded.result()
    facts = "玩家和你刚用贝壳灯向末班船打过招呼，船回了一长一短。" if payload["signalSeen"] else ""
    if payload["keepsake"]:
        facts += "这次翻书发现了" + payload["keepsake"]
    examples = [
        {"role": "user", "content": "今天走了好远才到这里。"},
        {"role": "assistant", "content": "那把鞋脱了歇一会儿吧，窗边这块地毯可软了。"},
    ]
    for turn in payload["messages"]:
        if turn["role"] == "user":
            name = re.search(r"(?:我叫|我的名字是)([\w·]{1,12})(?=[，。！？、,.!？?\s]|$)", turn["content"])
            if name and not any(word in name[1] for word in ("什么", "啥", "谁")):
                facts += "朋友自我介绍说，朋友的名字是「" + name[1] + "」。你称呼朋友时用这个名字。"
    prompt = [{"role": "system", "content": PERSONA + facts}, *examples, *payload["messages"]]
    if len(payload["messages"]) == 1:
        prompt[0]["content"] += "刚刚你对朋友说：“" + payload["lastLine"] + "”"
    tokens = tokenizer.apply_chat_template(prompt, tokenize=True, add_generation_prompt=True, return_dict=False)
    answer = generate(model, tokenizer, prompt=tokens, max_tokens=120, sampler=make_sampler(temp=.45))
    return answer.strip().removeprefix("溟月：").strip()


def valid(data):
    if not isinstance(data, dict) or type(data.get("signalSeen")) is not bool:
        return False
    for key in ("keepsake", "lastLine"):
        if not isinstance(data.get(key), str) or len(data[key]) > 1200:
            return False
    turns = data.get("messages")
    if not isinstance(turns, list) or not 1 <= len(turns) <= 25 or len(turns) % 2 != 1:
        return False
    for i, turn in enumerate(turns):
        role = "assistant" if i % 2 else "user"
        if not isinstance(turn, dict) or set(turn) != {"role", "content"} or turn["role"] != role:
            return False
        value = turn["content"]
        if not isinstance(value, str) or not value.strip() or len(value) > (1200 if i % 2 else 400):
            return False
    return True


class Study(BaseHTTPRequestHandler):
    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local_host(self):
        return self.headers.get("Host") in {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}

    def do_GET(self):
        if not self.local_host():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/chat-status":
            return self.send_json(200, {"ready": loaded.done() and loaded.exception() is None})
        if path not in ("/", "/preview.html"):
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(PREVIEW.stat().st_size))
        self.end_headers()
        with PREVIEW.open("rb") as page:
            shutil.copyfileobj(page, self.wfile)

    def do_POST(self):
        if not self.local_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send_error(403)
        if self.path != "/chat":
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
            if not valid(data):
                return self.send_error(400)
        except (ValueError, UnicodeError):
            return self.send_error(400)
        if not loaded.done() or loaded.exception():
            return self.send_json(503, {"error": "model unavailable"})
        if not slot.acquire(blocking=False):
            return self.send_json(429, {"error": "busy"})
        try:
            answer = model_thread.submit(respond, data).result()
            if not answer:
                raise ValueError("empty reply")
            self.send_json(200, {"reply": answer})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            print(f"Chat failed: {type(exc).__name__}", flush=True)
            self.send_json(503, {"error": "generation failed"})
        finally:
            slot.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL, help="MLX model ID or local model directory")
    parser.add_argument("--port", type=int, default=58030)
    args = parser.parse_args()
    loaded = model_thread.submit(load, args.model)
    loaded.result()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Study) as server:
        print(f"Study ready: http://127.0.0.1:{args.port}/preview.html", flush=True)
        server.serve_forever()
