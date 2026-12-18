"""HTTP-інтерфейс до локальних моделей. Слухає лише 127.0.0.1, без журналу запитів."""
import argparse
import json
import threading
import gc
from concurrent.futures import ThreadPoolExecutor
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import build_opener, ProxyHandler, Request

from workshop import BASE, INSTRUCT, ROOT, RUN, chat_prompt, complete, open_model, mx

MODELS = ("base", "sft", "instruct")
DEFAULT = ROOT / "reference"
_server = None


class Models:
    """Один робочий потік MLX. За раз у пам'яті тримаємо одну модель."""
    def __init__(self, adapter):
        self.loaded = None
        self.key = None
        self.adapter = adapter

    def generate(self, key, text, limit, temp, callback=None):
        if self.key != key or self.loaded is None:
            self.loaded = None
            gc.collect()
            mx.clear_cache()
            path = INSTRUCT if key == "instruct" else BASE
            self.loaded = open_model(path, self.adapter if key == "sft" else None)
            self.key = key
        model, tok = self.loaded
        query = chat_prompt(text) if key == "instruct" else text
        result = complete(model, tok, query, limit, temp, callback)
        return {"model": key, "input": query, "object": "text_completion",
                "choices": [{"index": 0, "text": result["text"], "finish_reason": result["finish"]}],
                "usage": {"prompt_tokens": result["prompt_tokens"],
                          "completion_tokens": result["tokens"]}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def valid_host(self):
        return self.headers.get("Host") == self.server.host and self.headers.get("Origin") in (None, self.server.url)

    def headers_for(self, status, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'")
        self.end_headers()

    def emit(self, data, status=200):
        self.headers_for(status, "application/json")
        self.line(data)

    def line(self, data):
        self.wfile.write((json.dumps(data, ensure_ascii=False) + "\n").encode())
        self.wfile.flush()

    def do_GET(self):
        if not self.valid_host():
            return self.emit({"error": "Лише локальний доступ."}, 403)
        if self.path == "/":
            self.headers_for(200, "text/html")
            return self.wfile.write((ROOT / "lab.html").read_bytes())
        if self.path == "/v1/status":
            return self.emit({"adapter": self.server.models.adapter.name})
        if self.path == "/v1/models":
            return self.emit({"object": "list", "data": [{"id": k, "object": "model"} for k in MODELS]})
        return self.emit({"error": "Невідома адреса."}, 404)

    def do_POST(self):
        if not self.valid_host():
            return self.emit({"error": "Лише локальний доступ."}, 403)
        if self.path != "/v1/completions":
            return self.emit({"error": "Невідома адреса."}, 404)
        if self.headers.get_content_type() != "application/json":
            return self.emit({"error": "Потрібні дані у форматі JSON."}, 415)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 20000:
                raise ValueError
            item = json.loads(self.rfile.read(n))
            key, text = item["model"], item["prompt"]
            limit, temp = item.get("max_tokens", 96), item.get("temperature", 0)
            stream = item.get("stream", False)
            if (key not in MODELS or not isinstance(text, str) or not text.strip() or len(text)>1200
                    or type(limit) is not int or not 1<=limit<=320
                    or type(temp) not in (float,int) or not 0<=temp<=1.2 or type(stream) is not bool):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.emit({"error": "Перевірте модель, текст до 1200 знаків, ліміт від 1 до 320 та температуру від 0 до 1,2."}, 400)
        try:
            cb = None
            if stream:
                self.headers_for(200, "application/x-ndjson")
                cb = lambda chunk: self.line({"delta": chunk})
            response = self.server.worker.submit(self.server.models.generate, key, text, limit, temp, cb).result()
            self.line(response) if stream else self.emit(response)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            err = {"error": str(exc)}
            self.line(err) if stream else self.emit(err, 500)


def start(adapter=DEFAULT, port=0):
    global _server
    stop()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.models = Models(adapter)
    srv.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
    srv.host = f"127.0.0.1:{srv.server_port}"
    srv.url = "http://" + srv.host
    _server = srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.url


def stop():
    global _server
    if _server:
        _server.shutdown()
        _server.server_close()
        _server.worker.shutdown(cancel_futures=True)
        _server.models = None
        _server = None


def request(url, **data):
    req = Request(url + "/v1/completions", json.dumps(data).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=120) as res:
        return json.load(res)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=0)
    cli.add_argument("--trained", action="store_true", help="взяти останнє навчання з ноутбука")
    cli.add_argument("--open", action="store_true")
    args = cli.parse_args()
    adapter = RUN if args.trained else DEFAULT
    if not (adapter / "adapters.safetensors").exists():
        cli.error("Спершу збережіть адаптер у блокноті або відкрийте комплект із резервними вагами.")
    url = start(adapter=adapter, port=args.port)
    print(f"Локальна лабораторія   {url}/   •   адаптер {adapter.name}\nДля виходу натисніть Ctrl+C.", flush=True)
    if args.open:
        webbrowser.open(url + "/")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        stop()
