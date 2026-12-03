"""LLM client cho mọi backend tương thích OpenAI (Ollama, Gemini, Groq, OpenRouter, vLLM...).

- Chỉ dùng thư viện `requests` để dễ cài trên Colab.
- Có cache SQLite: chạy lại không tốn lượt gọi, mất kết nối thì chạy tiếp được.
- Có giới hạn tốc độ (RPM) và tự thử lại khi gặp lỗi 429/5xx.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field

import requests


@dataclass
class BackendConfig:
    base_url: str                     # vd "http://localhost:11434/v1" hoặc "https://generativelanguage.googleapis.com/v1beta/openai"
    model: str                        # vd "qwen2.5:7b" hoặc "gemini-2.5-flash-lite"
    api_key: str = "none"
    rpm: int = 0                      # 0 = không giới hạn
    timeout: int = 180
    json_mode: bool = True            # gửi response_format={"type":"json_object"}
    send_seed: bool = True
    extra: dict = field(default_factory=dict)

    @staticmethod
    def ollama(model: str = "qwen2.5:7b", host: str = "http://localhost:11434") -> "BackendConfig":
        return BackendConfig(base_url=f"{host}/v1", model=model, api_key="ollama")

    @staticmethod
    def gemini(api_key: str, model: str = "gemini-2.5-flash-lite", rpm: int = 12) -> "BackendConfig":
        return BackendConfig(base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                             model=model, api_key=api_key, rpm=rpm, send_seed=False)


class _Cache:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        with sqlite3.connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS c (k TEXT PRIMARY KEY, v TEXT)")

    def get(self, k):
        with self.lock, sqlite3.connect(self.path) as con:
            r = con.execute("SELECT v FROM c WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def set(self, k, v):
        with self.lock, sqlite3.connect(self.path) as con:
            con.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (k, v))


class LLMError(RuntimeError):
    pass


class LLMClient:
    """Một client cho một backend. Thread-safe."""

    def __init__(self, cfg: BackendConfig, cache_path: str | None = "cache/llm_cache.sqlite"):
        self.cfg = cfg
        self.cache = _Cache(cache_path) if cache_path else None
        self._lock = threading.Lock()
        self._last = 0.0
        self.n_calls = 0          # số lần gọi thật (không tính cache)
        self.n_cached = 0

    # ---------------- low level ----------------
    def _throttle(self):
        if not self.cfg.rpm:
            return
        gap = 60.0 / self.cfg.rpm
        with self._lock:
            wait = self._last + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()

    def _post(self, payload: dict) -> str:
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.cfg.api_key}", "Content-Type": "application/json"}
        delay = 4.0
        for attempt in range(7):
            self._throttle()
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=self.cfg.timeout)
            except requests.RequestException as e:
                if attempt == 6:
                    raise LLMError(f"Lỗi kết nối: {e}")
                time.sleep(delay); delay = min(delay * 2, 90); continue
            if r.status_code == 200:
                data = r.json()
                return data["choices"][0]["message"]["content"] or ""
            if r.status_code == 400 and ("response_format" in payload or "seed" in payload):
                # backend không hỗ trợ json_mode / seed -> tắt hẳn và thử lại
                self.cfg.json_mode = False
                self.cfg.send_seed = False
                payload = {k: v for k, v in payload.items() if k not in ("response_format", "seed")}
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(delay); delay = min(delay * 2, 120); continue
            raise LLMError(f"HTTP {r.status_code}: {r.text[:500]}")
        raise LLMError("Hết số lần thử lại (rate limit / server lỗi)")

    def chat(self, messages: list[dict], temperature: float = 0.3, top_p: float = 0.9,
             max_tokens: int = 1200, json_mode: bool = False, seed: int | None = None, tag: str = "") -> str:
        payload = {"model": self.cfg.model, "messages": messages, "temperature": temperature,
                   "top_p": top_p, "max_tokens": max_tokens, **self.cfg.extra}
        if json_mode and self.cfg.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if seed is not None and self.cfg.send_seed:
            payload["seed"] = seed
        key = None
        if self.cache:
            key = hashlib.sha256(json.dumps([self.cfg.model, messages, temperature, top_p, json_mode, seed, tag],
                                            ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            hit = self.cache.get(key)
            if hit is not None:
                self.n_cached += 1
                return hit
        out = self._post(payload)
        self.n_calls += 1
        if self.cache and out.strip():
            self.cache.set(key, out)
        return out

    def chat_json(self, messages: list[dict], retries: int = 2, **kw) -> dict:
        last = ""
        tag = kw.pop("tag", "")
        for i in range(retries + 1):
            msgs = messages if i == 0 else messages + [
                {"role": "assistant", "content": last[:2000]},
                {"role": "user", "content": "Câu trả lời trên không phải JSON hợp lệ. Hãy trả lời lại CHỈ bằng một object JSON hợp lệ, không thêm chữ nào khác."}]
            last = self.chat(msgs, json_mode=True, tag=tag + (f"#retry{i}" if i else ""), **kw)
            obj = parse_json(last)
            if obj is not None:
                return obj
        raise LLMError(f"Không parse được JSON: {last[:300]}")


def parse_json(text: str):
    """Parse JSON chịu lỗi: bỏ ```json, lấy object {...} đầu tiên, sửa dấu phẩy thừa."""
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip(), flags=re.S)
    for cand in (t, _first_obj(t)):
        if not cand:
            continue
        try:
            return json.loads(cand)
        except Exception:
            try:
                return json.loads(re.sub(r",\s*([}\]])", r"\1", cand))
            except Exception:
                pass
    return None


def _first_obj(t: str):
    start = t.find("{")
    if start < 0:
        return None
    depth, ins, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if ins:
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': ins = False
            continue
        if ch == '"': ins = True
        elif ch == "{": depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return t[start:i + 1]
    return None
