"""Small clients for ANT: its MCP tools over HTTP, and the model servers on the SSH tunnel.

A batch job uses these to reach ANT directly, so no paper text passes through Claude.

TLS to ANT is verified against ANT's own self-signed certificate (ant_cert.pem,
CN=local-agent-router, SAN includes 172.20.1.78), not switched off.

The model servers are reached through the person's SSH tunnel (`ssh -N ant-models`),
which forwards them to 127.0.0.1. Start it yourself if it is down; this module never does.
"""

from __future__ import annotations

import io
import json
import os
import threading
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
CERT = str(HERE / "ant_cert.pem")
ANT = "https://172.20.1.78:8931"

# Tunnel ports (see ~/.ssh/config, Host ant-models).
GEMMA = "http://127.0.0.1:18036/v1"     # gemma4:26b, extraction
GPT_OSS = "http://127.0.0.1:18035/v1"   # gpt-oss:120b, judging
EMBED = "http://127.0.0.1:18020/v1"     # nemotron-embed


TRANSIENT = (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError)


def patient(fn, what: str):
    """Call fn until it gets through. A dropped connection, a timeout or a 5xx answer means ANT or the
    SSH tunnel is away (a multi-day run will see this), so wait (10 s, doubling to 5 min) and try again
    instead of failing the run. Other errors are raised at once."""
    delay = 10
    while True:
        try:
            return fn()
        except requests.HTTPError as e:
            if e.response is None or e.response.status_code < 500:
                raise
            err = f"HTTP {e.response.status_code}"
        except TRANSIENT as e:
            err = type(e).__name__
        print(f"[{time.strftime('%H:%M:%S')}] waiting for {what} ({err}); retrying in {delay}s", flush=True)
        time.sleep(delay)
        delay = min(delay * 2, 300)


def api_key() -> str:
    key = os.environ.get("ANT_API_KEY", "").strip()
    if not key:
        raise SystemExit("ANT_API_KEY is not set in this environment")
    return key


class Mcp:
    """Minimal MCP Streamable-HTTP client for the local-agent-router."""

    def __init__(self, url: str = f"{ANT}/mcp"):
        self.url = url
        self._id = 0
        self._connect()

    def _connect(self) -> None:
        self.s = requests.Session()
        self.s.verify = CERT
        self.s.headers.update({
            "Authorization": f"Bearer {api_key()}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        })
        r = self._post("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "equation-pilot", "version": "0.1"},
        })
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            self.s.headers["Mcp-Session-Id"] = sid
        patient(lambda: self.s.post(self.url, json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                                    timeout=60), "ANT literature service")

    def _post(self, method: str, params: dict) -> requests.Response:
        self._id += 1
        want = self._id

        def send():
            r = self.s.post(self.url, json={"jsonrpc": "2.0", "id": want, "method": method,
                                            "params": params}, timeout=300)
            r.raise_for_status()
            return r
        r = patient(send, "ANT literature service")
        r.rpc = self._decode(r, want)
        return r

    @staticmethod
    def _decode(r: requests.Response, want_id: int) -> dict:
        if r.headers.get("Content-Type", "").startswith("text/event-stream"):
            # One event can span several "data:" lines; they join with newlines (SSE spec).
            r.encoding = "utf-8"
            for event in r.text.replace("\r\n", "\n").split("\n\n"):
                data = "\n".join(l[5:].removeprefix(" ") for l in event.split("\n") if l.startswith("data:"))
                if data:
                    msg = json.loads(data)
                    if msg.get("id") == want_id:
                        return msg
            raise RuntimeError("no JSON-RPC reply in event stream")
        return r.json()

    def call(self, tool: str, **args):
        """Call a tool; returns its JSON result (or text when it is not JSON)."""
        for attempt in range(3):
            try:
                msg = self._post("tools/call", {"name": tool, "arguments": args}).rpc
                break
            except requests.HTTPError as e:
                # An expired session comes back as 404/400 "Session not found": reconnect.
                if attempt == 2 or e.response is None or e.response.status_code not in (400, 404):
                    raise
                self._connect()
        if "error" in msg:
            raise RuntimeError(f"{tool}: {msg['error']}")
        res = msg["result"]
        if res.get("structuredContent") is not None:
            sc = res["structuredContent"]
            return sc.get("result", sc) if isinstance(sc, dict) and len(sc) == 1 else sc
        text = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        if res.get("isError"):
            raise RuntimeError(f"{tool}: {text[:500]}")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text


def chat(base: str, model: str, prompt: str, *, system: str | None = None, json_mode: bool = False,
         max_tokens: int = 4000, temperature: float = 0.0, reasoning_effort: str | None = None) -> str:
    """One chat completion from an OpenAI-compatible server on the tunnel.

    reasoning_effort="none" turns gemma4's thinking off: on an extraction page it cut a call from
    44 s (8,000 tokens of reasoning, no answer) to 4 s with the right answer.
    A malformed reply raises ValueError; a 4xx (e.g. prompt too long) raises HTTPError.
    """
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": msgs, "max_tokens": max_tokens, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort

    def call():
        r = requests.post(f"{base}/chat/completions", json=body, timeout=600)
        r.raise_for_status()
        return r
    r = patient(call, f"{model} ({base})")
    try:
        return r.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError) as e:
        raise ValueError(f"unexpected reply from {model}") from e


def embed(texts: list[str]) -> list[list[float]]:
    def call():
        r = requests.post(f"{EMBED}/embeddings", json={"model": "nemotron-embed", "input": texts},
                          headers={"Authorization": f"Bearer {api_key()}"}, timeout=300)
        r.raise_for_status()
        return r
    r = patient(call, "nemotron-embed")
    return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]


def ocr_png(png: bytes) -> dict:
    """Chandra OCR on ANT (engine must be named: the default is the slower muse-glimmer)."""
    def call():
        r = requests.post(f"{ANT}/ocr", files={"image": ("page.png", png, "image/png")},
                          data={"engine": "chandra", "max_tokens": "8000"},
                          headers={"X-API-Key": api_key()}, verify=CERT, timeout=600)
        r.raise_for_status()
        return r
    return patient(call, "Chandra OCR").json()


_render_lock = threading.Lock()


def render_png(pdf: bytes, dpi: int = 200) -> bytes:
    """The first page of a PDF as PNG, rendered here with pypdfium2 (PDFium is not thread-safe)."""
    import pypdfium2 as pdfium
    with _render_lock:
        doc = pdfium.PdfDocument(pdf)
        try:
            image = doc[0].render(scale=dpi / 72).to_pil()
        finally:
            doc.close()
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def get_bytes(url: str) -> bytes:
    def call():
        r = requests.get(url, verify=CERT, timeout=300)
        r.raise_for_status()
        return r.content
    return patient(call, "ANT PDF download")
