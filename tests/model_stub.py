"""A stand-in model endpoint: two canned replies, one tool call.

Lets the harness's model path be exercised without a real model or an API key:

    python tests/model_stub.py --port 8899 &
    MODEL_NAME=stub MODEL_BASE_URL=http://127.0.0.1:8899/v1 MODEL_API_KEY=stub \
      PORT=8800 python serve.py &
    python tests/evaluator_stub.py --port 8800

The first reply asks for `bash: echo hi > <workdir>/model.txt`; the second,
sent after the tool result, answers in text. That is one full loop: task ->
tool call -> tool result -> final message.
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOOL_CALL = {
    "id": "call_1",
    "type": "function",
    "function": {
        "name": "bash",
        "arguments": json.dumps({"command": "echo hi > /tmp/stub-work/model.txt"}),
    },
}

REPLY_WITH_TOOL = {
    "id": "chatcmpl-stub-1",
    "object": "chat.completion",
    "created": 0,
    "model": "stub",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [TOOL_CALL],
            },
            "finish_reason": "tool_calls",
        }
    ],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
}

REPLY_FINAL = {
    "id": "chatcmpl-stub-2",
    "object": "chat.completion",
    "created": 0,
    "model": "stub",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "Wrote model.txt with the bash tool.",
            },
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 20, "completion_tokens": 7, "total_tokens": 27},
}


class Handler(BaseHTTPRequestHandler):
    """Answers every chat-completions call with the next canned reply."""

    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:  # noqa: N802 (http.server's spelling)
        """Reads the request body and replies with one canned completion."""
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        messages = body.get("messages") or []
        answered_tool = any(m.get("role") == "tool" for m in messages)
        reply = REPLY_FINAL if answered_tool else REPLY_WITH_TOOL
        payload = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt: str, *args) -> None:
        """Keeps the stub quiet."""
        return


def main() -> None:
    """Serves the stub endpoint until interrupted."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8899)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"model stub on http://127.0.0.1:{args.port}/v1", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
