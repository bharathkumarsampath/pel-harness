"""A stand-in MCP server: one tool, called `lookup_code`.

Serves the Streamable HTTP JSON-RPC methods a task's project app would:
`initialize`, `notifications/initialized`, `tools/list`, `tools/call`. It exists
so the harness's MCP path can be exercised without a real task container:

    python tests/mcp_stub.py --port 8901 &
    python tests/evaluator_stub.py --port 8800 --mcp http://127.0.0.1:8901/mcp/

Every `tools/call` is printed, so a test can see the call arrived.
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "2025-06-18"

TOOLS = [
    {
        "name": "lookup_code",
        "description": "Look up a clause in a building code table and return its text.",
        "inputSchema": {
            "type": "object",
            "properties": {"clause": {"type": "string", "description": "e.g. 310.16"}},
            "required": ["clause"],
        },
    }
]


class Handler(BaseHTTPRequestHandler):
    """Answers MCP JSON-RPC posts."""

    protocol_version = "HTTP/1.1"

    def _reply(self, status: int, payload: dict | None) -> None:
        body = json.dumps(payload).encode() if payload is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 (http.server's spelling)
        """Dispatches one JSON-RPC message."""
        length = int(self.headers.get("Content-Length") or 0)
        message = json.loads(self.rfile.read(length) or b"{}")
        method, rid = message.get("method"), message.get("id")
        if rid is None:  # a notification: no reply body
            self._reply(202, None)
            return
        if method == "initialize":
            result = {
                "protocolVersion": VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "stub-codes", "version": "1.0"},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = message.get("params") or {}
            arguments = params.get("arguments") or {}
            print(
                f"tools/call {params.get('name')} {json.dumps(arguments)}",
                flush=True,
            )
            result = {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "NEC 310.16 ampacity for "
                            f"{arguments.get('clause', 'the requested clause')}: "
                            "stub row, 20 A at 60 C."
                        ),
                    }
                ]
            }
        else:
            self._reply(
                200,
                {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {"code": -32601, "message": f"no method {method}"},
                },
            )
            return
        self._reply(200, {"jsonrpc": "2.0", "id": rid, "result": result})

    def log_message(self, fmt: str, *args) -> None:
        """Keeps the stub quiet."""
        return


def main() -> None:
    """Serves the stub MCP endpoint until interrupted."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8901)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"mcp stub on http://127.0.0.1:{args.port}/mcp/", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
