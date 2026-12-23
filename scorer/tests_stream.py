"""#23's tests of the streamed model client (harness/model.py, commit
fd17abd), taken over with it for issue #24: `stream_checks` is
scorer/tests23.py's function on #23's branch, unchanged. ModelClient against a
local server: a streamed reply = the normal one, and a stream that breaks off
is retried, never used as a reply. No model is called.

Run with `python -m scorer.tests_stream` or through `python -m evolve.selftest`.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from harness import model as model_mod
from scorer.tests17 import check


def stream_checks() -> None:
    """ModelClient against a local server that plays one scripted answer per
    request; `sent` keeps the request bodies."""
    print("streamed replies:")
    text = "Move up.\u2028caf\u00e9\n```python\nact(1)\n```"
    usage = {"prompt_tokens": 41, "completion_tokens": 12, "total_tokens": 53}
    script: list[tuple[str, Any]] = []
    sent: list[dict[str, Any]] = []

    def chunks(finish: bool = True, counts: bool = True, pieces: str = text) -> list[Any]:
        out: list[Any] = [{"choices": [{"delta": {"role": "assistant", "content": ""}, "finish_reason": None}]}]
        out += [{"choices": [{"delta": {"content": c}, "finish_reason": None}]} for c in pieces]
        if finish:
            out.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        if counts:
            out.append({"choices": [], "usage": usage})
        return out

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:
            pass

        def do_POST(self) -> None:
            sent.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            kind, data = script.pop(0)
            if kind in ("json", "http524"):
                body = (json.dumps(data) if kind == "json" else data).encode()
                self.send_response(200 if kind == "json" else 524)
                self.send_header("Content-Type", "application/json" if kind == "json" else "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                for item in data:
                    raw = b"data: " + json.dumps(item, ensure_ascii=False).encode() + b"\n\n"
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(raw), raw))
                    if kind == "slow":
                        time.sleep(0.05)
                if kind == "drop":  # the connection dies without the last chunk
                    self.close_connection = True
                    return
                done = b"data: [DONE]\n\n"
                self.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(done), done))
            except OSError:  # the client gave up on a slow stream
                self.close_connection = True

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *args: None  # the client hanging up is part of the test
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sleep, model_mod.time.sleep = time.sleep, lambda s: sleep(min(s, 0.05))  # no real back-off waits

    def client(**kw: Any) -> model_mod.ModelClient:
        script.clear()
        sent.clear()
        return model_mod.ModelClient(base_url=f"http://127.0.0.1:{server.server_port}/v1", model="m", api_key="k",
                                     thinking="off", seed=3, **kw)

    def error_of(c: model_mod.ModelClient) -> Exception | None:
        try:
            c.complete([{"role": "user", "content": "x"}])
        except (model_mod.ModelCallError, model_mod.AbortExperiment) as error:
            return error
        return None

    ask = [{"role": "user", "content": "x"}]
    try:
        c = client(max_tokens=1500)
        plain = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": usage}
        script += [("stream", chunks()), ("json", plain)]
        a, b = c.complete(ask), c.complete(ask)
        check(a.text == b.text == text and (a.tokens_in, a.tokens_out) == (b.tokens_in, b.tokens_out) == (41, 12)
              and a.raw_finish_reason == b.raw_finish_reason == "stop",
              "a streamed reply = the normal one: text (with U+2028 and an accent), token counts, finish reason")
        body = dict(sent[0])
        check(body.pop("stream") is True and body.pop("stream_options") == {"include_usage": True}
              and body == {"model": "m", "messages": ask, "temperature": 0.2, "top_p": 0.9, "max_tokens": 1500,
                           "seed": 3, "chat_template_kwargs": {"enable_thinking": False}},
              "the request is the same but for the two stream fields")

        for kind, data, label in (
            ("drop", chunks(finish=False, counts=False), "a connection dropped halfway"),
            ("stream", chunks(finish=False, counts=False), "a stream that ends without a finish reason"),
            ("stream", chunks(counts=False), "a stream without token counts"),
            ("stream", chunks()[:4] + [{"error": {"message": "engine died"}}], "an error sent inside the stream"),
            ("http524", "<!DOCTYPE html>", "HTTP 524"),
        ):
            c = client()
            script += [(kind, data), ("stream", chunks())]
            got = c.complete(ask)
            check(got.text == text and len(sent) == 2 and c.usage.transient_retries == 1 and c.usage.calls == 1
                  and c.usage.tokens_total == 53,
                  f"{label}: retried, the partial reply not used or counted")
            script += [(kind, data)] * 3
            failed = error_of(c)
            check(isinstance(failed, model_mod.ModelCallError) and len(sent) == 5 and c.usage.calls == 1,
                  f"{label}, three times: the call fails")

        c = client(request_timeout_s=1)                      # 2 s for the whole call
        script += [("slow", chunks(pieces="x" * 200))] * 3   # ~10 s each, a chunk every 0.05 s
        began = time.monotonic()
        failed = error_of(c)
        check(isinstance(failed, model_mod.ModelCallError) and "not finished within" in str(failed)
              and len(sent) == 1 and time.monotonic() - began < 5,
              "a stream that never pauses ends at 2 x the request timeout, all tries together")

        c = client(max_transient_retries=0)
        script += [("drop", chunks(finish=False, counts=False))] * 5
        errors = [error_of(c) for _ in range(5)]
        check(all(isinstance(e, model_mod.ModelCallError) for e in errors[:4])
              and isinstance(errors[4], model_mod.AbortExperiment), "5 failed calls in a row still stop the run")
        c = client()
        script += [("stream", [{"error": {"message": "insufficient quota"}}])]
        check(isinstance(error_of(c), model_mod.AbortExperiment) and len(sent) == 1,
              "a quota error inside the stream still stops the run at once")
    finally:
        model_mod.time.sleep = sleep
        server.shutdown()
        server.server_close()


def main() -> None:
    stream_checks()


if __name__ == "__main__":
    main()
    print("all stream self-tests passed")
