"""A stand-in evaluator: speaks the serve protocol to a locally running harness.

It starts nothing itself. Point it at a harness serving on a port:

    PORT=8799 python serve.py &
    python tests/evaluator_stub.py --port 8799

It sends one task, answers the harness's requests against a scratch directory on
this machine, and prints the final message. That exercises the whole contract
without Docker and without a model: with no MODEL_NAME set the harness runs its
skeleton pass, writes a placeholder and sends `done`.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

import websockets

TASK = {
    "type": "task",
    "protocol": 1,
    "session": "stub-session",
    "instruction": (
        "Read the files in the working directory and write your answer to "
        "/tmp/stub-work/answer.md. This is a protocol test, not a real task."
    ),
    "workdir": "/tmp/stub-work",
    "limits": {
        "agent_timeout_sec": 21600,
        "exec_timeout_sec": 60,
        "max_output_bytes": 100000,
        "max_write_bytes": 10000000,
    },
    "mcp_servers": [],
}


def handle(request: dict) -> dict:
    """Answers one harness request against the local filesystem."""
    kind, rid = request.get("type"), request.get("id")
    try:
        if kind == "exec":
            done = subprocess.run(
                ["bash", "-c", request["command"]],
                capture_output=True,
                text=True,
                timeout=min(int(request.get("timeout_sec") or 60), 60),
            )
            out = (done.stdout or "") + (done.stderr or "")
            return {
                "type": "result",
                "id": rid,
                "ok": True,
                "exit_code": done.returncode,
                "output": out[:100000],
                "truncated": len(out) > 100000,
                "timed_out": False,
            }
        if kind == "read_file":
            path = pathlib.Path(request["path"])
            data = path.read_bytes()[:10_000_000]
            return {
                "type": "result",
                "id": rid,
                "ok": True,
                "content_b64": base64.b64encode(data).decode(),
                "size": len(data),
                "truncated": False,
            }
        if kind == "http":
            data = base64.b64decode(request.get("body_b64") or "")
            req = urllib.request.Request(
                request["url"],
                data=data or None,
                method=request.get("method") or "POST",
            )
            for name, value in (request.get("headers") or {}).items():
                req.add_header(name, value)
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
                return {
                    "type": "result",
                    "id": rid,
                    "ok": True,
                    "status": resp.status,
                    "headers": dict(resp.headers),
                    "body_b64": base64.b64encode(body).decode(),
                    "truncated": False,
                }
        if kind == "write_file":
            path = pathlib.Path(request["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            data = base64.b64decode(request.get("content_b64") or "")
            with path.open("ab" if request.get("append") else "wb") as fh:
                fh.write(data)
            return {"type": "result", "id": rid, "ok": True, "size": len(data)}
        return {"type": "result", "id": rid, "ok": False, "error": f"no {kind}"}
    except urllib.error.HTTPError as exc:  # a 4xx/5xx is a normal answer
        body = exc.read()
        return {
            "type": "result",
            "id": rid,
            "ok": True,
            "status": exc.code,
            "headers": dict(exc.headers or {}),
            "body_b64": base64.b64encode(body).decode(),
            "truncated": False,
        }
    except (OSError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        return {"type": "result", "id": rid, "ok": False, "error": str(exc)}


async def run(port: int, timeout: float) -> int:
    """Drives one task and returns a process exit code."""
    url = f"ws://127.0.0.1:{port}"
    pathlib.Path("/tmp/stub-work").mkdir(parents=True, exist_ok=True)
    pathlib.Path("/tmp/stub-work/notes.txt").write_text("stub input file\n")
    print("connecting to", url, flush=True)
    async with websockets.connect(url, max_size=16 * 1024 * 1024) as ws:
        print("connected", flush=True)
        await ws.send(json.dumps(TASK))
        print("task sent", flush=True)
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
            msg = json.loads(raw)
            kind = msg.get("type")
            if kind in ("exec", "read_file", "write_file", "http"):
                await ws.send(json.dumps(handle(msg)))
            elif kind == "log":
                print("log:", msg.get("text", "")[:300])
            elif kind == "usage":
                print("usage:", msg)
            elif kind == "done":
                print("\nDONE:", msg.get("final_message", ""))
                return 0
            elif kind == "error":
                print("\nERROR:", msg.get("message", ""))
                return 1
            elif kind == "cancel":
                print("\nCANCELLED:", msg.get("reason", ""))
                return 1


def main() -> int:
    """Parses arguments and runs the stub evaluator."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument(
        "--mcp",
        default="",
        help="URL of a stub MCP server to offer the harness, e.g. "
        "http://127.0.0.1:8901/mcp/",
    )
    args = ap.parse_args()
    if args.mcp:
        TASK["mcp_servers"] = [
            {"name": "codes", "url": args.mcp, "transport": "streamable-http"}
        ]
    return asyncio.run(run(args.port, args.timeout))


if __name__ == "__main__":
    sys.exit(main())
