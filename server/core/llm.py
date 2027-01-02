"""Nói chuyện với AI: Ollama trên máy, Claude, và các dịch vụ dùng chuẩn của OpenAI (Gemini, ChatGPT, OpenRouter, LM Studio...).

Tin nhắn dùng chung một dạng, từng nhà cung cấp tự đổi sang dạng của mình:
  {"role": "user", "text"}   {"role": "assistant", "text", "calls": [{"id", "name", "args"}], "raw"}   {"role": "tool", "id", "name", "text"}
"""
from __future__ import annotations

import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import market as mk
from . import secret
from . import chon_mo_hinh as policy

PROVIDERS = {
    "ollama": {"name": "Ollama", "kind": "ollama", "base": "http://127.0.0.1:11434", "key": False, "link": "https://ollama.com/download",
               "note": "Chạy ngay trên máy bạn, miễn phí, không gửi dữ liệu đi đâu. Cần máy khỏe."},
    "gemini": {"name": "Gemini", "kind": "openai", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "key": True,
               "link": "https://aistudio.google.com/apikey", "note": "Của Google, có mức dùng miễn phí. Lấy khóa bằng tài khoản Google."},
    "claude": {"name": "Claude", "kind": "anthropic", "base": "https://api.anthropic.com/v1", "key": True,
               "link": "https://platform.claude.com/settings/keys", "note": "Của Anthropic, trả tiền theo lượng dùng."},
    "openai": {"name": "OpenAI", "kind": "openai", "base": "https://api.openai.com/v1", "key": True,
               "link": "https://platform.openai.com/api-keys", "note": "Của OpenAI, trả tiền theo lượng dùng."},
    "openrouter": {"name": "OpenRouter", "kind": "openai", "base": "https://openrouter.ai/api/v1", "key": True,
                   "link": "https://openrouter.ai/keys", "note": "Một khóa dùng được model của nhiều hãng."},
    "other": {"name": "Dịch vụ khác", "kind": "openai", "base": "", "key": True, "link": "",
              "note": "Bất kỳ dịch vụ nào theo chuẩn OpenAI, ví dụ Groq, DeepSeek hoặc LM Studio trên máy."},
}
ANTHROPIC_VERSION = "2026-10-21"


class LLMError(Exception):
    """Lỗi hiện nguyên văn cho người dùng. kind: key, quota, model, busy, net, other."""

    def __init__(self, text, kind="other", wait=None, *, rate=False, account=False, possible_account=False):
        super().__init__(text)
        self.kind, self.wait = kind, wait
        self.rate, self.account = rate, account
        self.possible_account = possible_account


class Stopped(Exception):
    """Người dùng bấm dừng."""


class Stop:
    """Cờ dừng. Bật lên thì cắt luôn các kết nối đang chờ trả lời, để không tốn thêm tiền."""

    def __init__(self):
        self.on, self._socks, self._lock = False, set(), threading.Lock()

    def set(self):
        with self._lock:
            self.on = True
            for s in self._socks:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def add(self, sock):
        with self._lock:
            if sock:
                self._socks.add(sock)
            if self.on:
                raise Stopped()

    def drop(self, sock):
        with self._lock:
            self._socks.discard(sock)

    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self.on:
                raise Stopped()
            time.sleep(0.1)


# ---------- gọi HTTP ----------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None   # không để khóa API đi theo sang máy chủ khác


outside = None      # bản web gán hàm chỉ nối tới địa chỉ công khai, xem cloud/net.py


def _open(url, headers, body=None, timeout=60):
    local = urllib.parse.urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")
    parts = [_NoRedirect(), urllib.request.HTTPSHandler(context=mk._CTX)] + ([urllib.request.ProxyHandler({})] if local else [])
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "so-giao-dich", "Accept": "application/json", **({"Content-Type": "application/json"} if data else {}), **headers})
    if outside:
        return outside(req, timeout)
    return urllib.request.build_opener(*parts).open(req, timeout=timeout)


def _headers(cfg):
    kind, key = PROVIDERS[cfg["provider"]]["kind"], cfg.get("key")
    if kind == "anthropic":
        return {"x-api-key": key or "", "anthropic-version": ANTHROPIC_VERSION}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _detail(raw):
    """Câu báo lỗi của nhà cung cấp, mỗi nơi một dạng."""
    try:
        j = json.loads(raw)
        j = j[0] if isinstance(j, list) and j else j
        e = j.get("error", j)
        return str(e.get("message") or e) if isinstance(e, dict) else str(e)
    except (ValueError, AttributeError):
        return re.sub(r"<[^<>]+>|\s+", " ", raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)).strip()


def _explain(cfg, code, raw):
    name, model, text = PROVIDERS[cfg["provider"]]["name"], cfg.get("model") or "", _detail(raw)
    if cfg.get("key"):
        text = text.replace(cfg["key"], "[đã ẩn]")
    low, tail = text.lower(), text[:220]
    if "api key" in low and re.search(r"not valid|invalid|incorrect|expired", low) or code == 401:
        return LLMError(f"Khóa API của {name} không đúng hoặc đã hết hiệu lực.", "key")
    if code == 402 or code in (400, 403, 429) and re.search(
            r"credit balance|insufficient balance|out of credits|billing (?:account )?(?:disabled|suspended)|"
            r"(?:account|organization)(?:-wide|'s)? quota|quota for (?:your |this )?(?:account|organization)", low):
        return LLMError(f"Tài khoản {name} hết hạn mức hoặc chưa nạp tiền.", "quota", account=True)
    mentions_model = "model" in low or bool(model and model.lower() in low)
    if code == 403:
        subject = r"(?:account|organization|workspace|tài khoản)"
        blocked = subject + r"[ _-]+(?:(?:is|was|has been) )?(?:blocked|disabled|locked|suspended|deactivated|banned)"
        if re.search(blocked, str(raw).lower()) or re.search(subject, low) and not mentions_model and "billing" not in low:
            return LLMError(f"Tài khoản {name} bị từ chối truy cập.", "key", account=True)
    if "tool" in low and re.search(r"not support|unsupported|doesn't support|not available|not allowed", low):
        return LLMError(f"Mô hình {model} không dùng được công cụ.", "tools")
    if code == 403 and model and not mentions_model and "api key" not in low:
        return LLMError(f"{name} từ chối yêu cầu (403). Kiểm tra quyền truy cập.", "model")
    if (code in (403, 410) and model and (mentions_model or "api key" not in low)
            or code == 400 and mentions_model and re.search(r"not supported|unsupported|unavailable|access|not allowed|permission|refused", low)):
        return LLMError(f"{name} không cho dùng {model}.", "model")
    if code == 429:
        detail = str(raw).lower()
        again = re.search(r'(?:retry in|try again in|retry after|retrydelay["\s:]+)\s*(\d+(?:\.\d+)?)\s*(ms|s|m)', detail)
        wait = float(again[1]) * {"ms": .001, "s": 1, "m": 60}[again[2]] if again else None
        if re.search(r"per[ _-]?day|daily quota", detail):
            return LLMError(f"Hết lượt dùng trong ngày của {model} ở {name}.", "quota")
        # Gemini có thể kèm hướng dẫn xem billing và retry dù hạn mức mô hình bằng 0.
        zero = re.search(r'limit["\s:]+0\b', detail)
        minute = re.search(r"per[ _-]?minute|\b[rt]pm\b", detail)
        if zero or "insufficient_quota" in detail or not minute and ("billing" in low or "quota" in low and not again):
            # Mã chung, không nhắc mô hình, có thể là tài khoản hết tiền. Cho thử thêm một mẫu.
            ambiguous = ("insufficient_quota" in detail and cfg["provider"] != "gemini" and not zero
                         and "model" not in detail and not (model and model.lower() in detail))
            return LLMError(f"{name} hết hạn mức cho {model}.", "quota", possible_account=ambiguous)
        if minute and wait is None:
            wait = 60
        return LLMError(f"{name} đang giới hạn số lần gọi.", "busy", wait, rate=True)
    if "more system memory" in low or "out of memory" in low:
        return LLMError(f"Máy không đủ bộ nhớ để chạy {model}.", "model")
    if code == 404 or "model" in low and re.search(r"not found|does not exist|not exist", low):
        return LLMError(f"{name} không có model {model or 'này'}.", "model")
    if code >= 500:
        return LLMError(f"{name} đang quá tải hoặc gặp sự cố (lỗi {code}).", "busy")
    if code == 403:
        return LLMError(f"{name} từ chối khóa này: {tail}", "key")
    return LLMError(f"{name} báo lỗi {code}: {tail}")


def _unreachable(cfg, e):
    name = PROVIDERS[cfg["provider"]]["name"]
    if isinstance(e, (socket.timeout, TimeoutError)) or "timed out" in str(e):
        return LLMError(f"{name} không trả lời kịp. Thử lại sau.", "net")
    if cfg["provider"] == "ollama":
        return LLMError("Ollama chưa chạy. Mở ứng dụng Ollama rồi thử lại.", "net")
    return LLMError(f"Không kết nối được tới {name}. Kiểm tra mạng rồi thử lại.", "net")


MAX_LIST_BYTES = 4 * 1024 * 1024
MAX_LIST_PAGES = 5
MAX_MODELS = 1000


def _base(cfg):
    return cfg["base"] if cfg["provider"] == "other" else PROVIDERS[cfg["provider"]]["base"]


def _get(cfg, path, body=None, timeout=6):
    try:
        with _open(_base(cfg).rstrip("/") + path, _headers(cfg), body, timeout) as r:
            raw = r.read(MAX_LIST_BYTES + 1)
            if len(raw) > MAX_LIST_BYTES:
                raise LLMError("Danh sách mô hình quá lớn. Thử lại sau.", "net")
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            return data
    except urllib.error.HTTPError as e:
        with e:
            raise _explain(cfg, e.code, e.read(20_000))
    except (OSError, ValueError, mk.http.client.HTTPException) as e:
        raise _unreachable(cfg, e)


# ---------- đổi dạng tin nhắn ----------

def _to_anthropic(messages):
    out = []
    for m in messages:
        if m["role"] == "user":
            block = {"role": "user", "content": [{"type": "text", "text": m["text"]}]}
        elif m["role"] == "assistant":
            content = m.get("raw") if m.get("by") == "anthropic" and m.get("raw") else \
                ([{"type": "text", "text": m["text"]}] if m.get("text") else []) + [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]} for c in m.get("calls") or []]
            if not content:
                continue
            block = {"role": "assistant", "content": content}
        else:
            block = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": m["id"], "content": m["text"]}]}
        if out and out[-1]["role"] == block["role"]:
            out[-1]["content"] = out[-1]["content"] + block["content"]
        else:
            out.append(block)
    return out


def _to_openai(system, messages):
    out = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["text"]})
        elif m["role"] == "assistant":
            x = {"role": "assistant", "content": m.get("text") or None}
            if m.get("by") == "openai" and m.get("raw"):
                x["reasoning_details"] = m["raw"]
            if m.get("calls"):
                x["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)},
                                    **({"extra_content": c["extra"]} if c.get("extra") else {})} for c in m["calls"]]
            elif not m.get("text"):
                continue
            out.append(x)
        else:
            out.append({"role": "tool", "tool_call_id": m["id"], "content": m["text"]})
    return out


def _to_ollama(system, messages):
    out = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "tool":
            out.append({"role": "tool", "tool_name": m["name"], "content": m["text"]})
        else:
            x = {"role": m["role"], "content": m.get("text") or ""}
            if m.get("calls"):
                x["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["args"]}} for c in m["calls"]]
            out.append(x)
    return out


class _Hide:
    """Bỏ phần <think>...</think> mà vài model để lẫn trong câu trả lời, kể cả khi thẻ bị cắt giữa hai đoạn."""

    def __init__(self):
        self.buf, self.inside = "", False

    def feed(self, s, last=False):
        self.buf += s
        out = ""
        while True:
            tag = "</think>" if self.inside else "<think>"
            k = self.buf.find(tag)
            if k >= 0:
                out += "" if self.inside else self.buf[:k]
                self.buf, self.inside = self.buf[k + len(tag):], not self.inside
                continue
            keep = 0 if last else next((n for n in range(min(len(tag) - 1, len(self.buf)), 0, -1) if tag.startswith(self.buf[-n:])), 0)
            done, self.buf = (self.buf[:len(self.buf) - keep], self.buf[len(self.buf) - keep:])
            return out + ("" if self.inside else done)


# ---------- đọc câu trả lời theo dòng chảy ----------

def _sse(lines):
    for line in lines:
        line = line.decode("utf-8", "replace").strip()
        if line.startswith("data:"):
            body = line[5:].strip()
            if body and body != "[DONE]":
                yield json.loads(body)


def _args(text):
    try:
        x = json.loads(text) if text else {}
        return x if isinstance(x, dict) else {}
    except ValueError:
        return {}


def _read_anthropic(lines, cfg):
    blocks, part, usage, why = {}, {}, {"in": 0, "out": 0}, None
    model = None
    for e in _sse(lines):
        k = e.get("type")
        if k == "message_start":
            cfg["_started"] = True
            model = e["message"].get("model")
            u = e["message"].get("usage") or {}
            if u:
                cfg["_usage"] = usage
                usage["out"] = u.get("output_tokens") or 0
            usage["in"] = sum(u.get(x) or 0 for x in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        elif k == "content_block_start":
            cfg["_started"] = True
            blocks[e["index"]] = dict(e["content_block"])
        elif k == "content_block_delta":
            b, d = blocks[e["index"]], e["delta"]
            if d["type"] == "text_delta":
                b["text"] = b.get("text", "") + d["text"]
                yield "text", d["text"]
            elif d["type"] == "input_json_delta":
                part[e["index"]] = part.get(e["index"], "") + d["partial_json"]
            elif d["type"] == "thinking_delta":
                b["thinking"] = b.get("thinking", "") + d["thinking"]
                yield "think", ""
            elif d["type"] == "signature_delta":
                b["signature"] = b.get("signature", "") + d["signature"]
        elif k == "message_delta":
            why = (e.get("delta") or {}).get("stop_reason") or why
            if e.get("usage"):
                cfg["_usage"] = usage
            usage["out"] = (e.get("usage") or {}).get("output_tokens") or usage["out"]
        elif k == "error":
            t = (e.get("error") or {}).get("type")
            raise _explain(cfg, 529 if t == "overloaded_error" else 500 if t == "api_error" else 400, json.dumps(e))
    for i, s in part.items():
        blocks[i]["input"] = _args(s)
    raw = [blocks[i] for i in sorted(blocks)]
    if why == "refusal":
        raise LLMError("Claude từ chối trả lời câu này.")
    yield "end", {"model": model, "text": "".join(b.get("text", "") for b in raw if b["type"] == "text"), "raw": raw, "by": "anthropic", "usage": usage, "cut": why == "max_tokens",
                  "calls": [{"id": b["id"], "name": b["name"], "args": b.get("input") or {}} for b in raw if b["type"] == "tool_use"]}


def _read_openai(lines, cfg):
    text, calls, usage, why, hide = "", [], {"in": 0, "out": 0}, None, _Hide()
    slots, model, reasoning = {}, None, []
    for e in _sse(lines):
        model = e.get("model") or model
        u = e.get("usage")
        if u:
            usage = {"in": u.get("prompt_tokens") or 0, "out": max(u.get("completion_tokens") or 0, (u.get("total_tokens") or 0) - (u.get("prompt_tokens") or 0))}
            cfg["_usage"] = usage
        if e.get("error"):
            code = e["error"].get("code") if isinstance(e["error"], dict) else None
            raise _explain(cfg, code if isinstance(code, int) else 400, json.dumps(e))
        if not e.get("choices"):
            continue
        cfg["_started"] = True
        c = e["choices"][0]
        d, why = c.get("delta") or {}, c.get("finish_reason") or why
        reasoning.extend(d.get("reasoning_details") or [])
        if d.get("reasoning_content") or d.get("reasoning"):
            yield "think", ""
        if d.get("content"):
            s = hide.feed(d["content"])
            if s:
                text += s
                yield "text", s
        for t in d.get("tool_calls") or []:
            f, k = t.get("function") or {}, t.get("index")   # Gemini có lúc không gửi index, mỗi mẩu là một lệnh gọi trọn vẹn
            x = slots.get(k) if k is not None else None
            if x is None or (t.get("id") and x["id"] and t["id"] != x["id"]):
                x = {"id": t.get("id") or f"goi_{len(calls)}", "name": "", "args": "", "extra": None}
                calls.append(x)
                if k is not None:
                    slots[k] = x
            x["name"] += f.get("name") or ""
            a = f.get("arguments")
            x["args"] += a if isinstance(a, str) else json.dumps(a) if a else ""
            x["extra"] = t.get("extra_content") or x["extra"]
    s = hide.feed("", last=True)
    if s:
        text += s
        yield "text", s
    yield "end", {"model": model, "text": text, "raw": reasoning or None, "by": "openai", "usage": usage, "cut": why == "length", "calls": [{**c, "args": _args(c["args"])} for c in calls if c["name"]]}


def _read_ollama(lines, cfg):
    text, calls, usage, why, hide = "", [], {"in": 0, "out": 0}, None, _Hide()
    for line in lines:
        if not line.strip():
            continue
        e = json.loads(line.decode("utf-8", "replace"))
        if e.get("error"):
            raise _explain(cfg, 500, json.dumps(e))
        m = e.get("message") or {}
        if m:
            cfg["_started"] = True
        if m.get("thinking"):
            yield "think", ""
        s = hide.feed(m.get("content") or "", last=bool(e.get("done")))
        if s:
            text += s
            yield "text", s
        for t in m.get("tool_calls") or []:
            f = t.get("function") or {}
            a = f.get("arguments")
            calls.append({"id": f"goi_{len(calls)}", "name": f.get("name") or "", "args": a if isinstance(a, dict) else _args(a)})
        if e.get("done"):
            why, usage = e.get("done_reason"), {"in": e.get("prompt_eval_count") or 0, "out": e.get("eval_count") or 0}
            cfg["_usage"] = usage
    yield "end", {"text": text, "raw": None, "by": "ollama", "usage": usage, "cut": why == "length", "calls": calls}


def _responses(system, messages, schema, model, effort):
    """GPT-6 dùng Responses khi gọi công cụ. Giữ trạng thái trong lượt chat này."""
    items = []
    for m in messages:
        if m["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": m["id"], "output": m["text"]})
        elif m.get("by") == "responses" and m.get("raw"):
            items.extend(m["raw"])
        else:
            if m["text"]:
                items.append({"role": m["role"], "content": m["text"]})
            for call in m.get("calls") or []:
                items.append({"type": "function_call", "call_id": call["id"], "name": call["name"],
                              "arguments": json.dumps(call["args"])})
    return "/responses", {"instructions": system, "input": items, "model": model, "stream": True, "store": False,
                          "tools": [{"type": "function", **t, "strict": False} for t in schema],
                          "reasoning": {"effort": effort}}


def _read_responses(lines, cfg):
    text = ""
    for event in _sse(lines):
        kind = event.get("type")
        response = event.get("response") or {}
        if kind and kind.startswith("response.") and kind != "response.failed":
            cfg["_started"] = True
        if response.get("usage"):
            usage = response["usage"]
            cfg["_usage"] = {"in": usage.get("input_tokens", 0), "out": usage.get("output_tokens", 0)}
        if kind == "response.output_text.delta":
            text += event["delta"]
            yield "text", event["delta"]
        elif kind in ("error", "response.failed"):
            raise _explain(cfg, 400, json.dumps(response or event))
        elif kind in ("response.completed", "response.incomplete"):
            raw, usage = response.get("output") or [], response.get("usage") or {}
            calls = [{"id": x["call_id"], "name": x["name"], "args": _args(x["arguments"])}
                     for x in raw if x["type"] == "function_call"]
            yield "end", {"text": text, "by": "responses", "raw": raw, "calls": calls, "model": response.get("model"),
                          "cut": kind == "response.incomplete",
                          "usage": {"in": usage.get("input_tokens", 0), "out": usage.get("output_tokens", 0)}}
            return
    raise LLMError("AI ngắt giữa chừng. Thử lại.", "net")


READERS = {"/responses": _read_responses, "anthropic": _read_anthropic, "openai": _read_openai, "ollama": _read_ollama}


def _request(cfg, system, messages, tools, effort, ctx):
    kind, caps, model = PROVIDERS[cfg["provider"]]["kind"], cfg.get("caps") or {}, cfg["model"]
    schema = [{"name": t["name"], "description": t["description"], "parameters": t["schema"]} for t in tools]
    if kind == "anthropic":
        body = {"model": model, "max_tokens": min(16_000, caps.get("max") or 16_000), "system": system, "messages": _to_anthropic(messages), "stream": True}
        if schema:
            body["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in schema]
        body.update(policy.options(cfg, effort))
        return "/messages", body
    if kind == "openai":
        if cfg["provider"] == "openai" and model.startswith("gpt-6") and (tools or cfg.get("job") == "chat"):
            return _responses(system, messages, schema, model, effort)
        body = {"model": model, "messages": _to_openai(system, messages), "stream": True}
        body.update(policy.options(cfg, effort))
        if cfg["provider"] != "other":
            body["stream_options"] = {"include_usage": True}
        if schema:
            body["tools"] = [{"type": "function", "function": t} for t in schema]
        return "/chat/completions", body
    body = {"model": model, "messages": _to_ollama(system, messages), "stream": True, "keep_alive": "15m", "options": {"num_ctx": ctx, "temperature": 0.4, "num_predict": 2000}}      # model nhỏ đôi khi nói mãi không dừng
    body.update(policy.options(cfg, effort))
    if schema:
        body["tools"] = [{"type": "function", "function": t} for t in schema]
    return "/api/chat", body


def _stream_one(cfg, system, messages, tools, effort, ctx, stop, on_wait):
    """Một yêu cầu duy nhất. Giữ lại cả số token đã nhận nếu luồng bị ngắt."""
    kind = PROVIDERS[cfg["provider"]]["kind"]
    if kind == "ollama" and not cfg["caps"].get("tools"):
        tools = ()
    path, body = _request(cfg, system, messages, tools, effort, ctx)
    sock = None
    try:
        stop.add(None)
        timeout = 420 if kind == "ollama" else 180
        with _open(_base(cfg).rstrip("/") + path, _headers(cfg), body, timeout) as r:
            sock = getattr(getattr(r.fp, "raw", None), "_sock", None)
            stop.add(sock)
            for event in READERS[path if path == "/responses" else kind](r, cfg):
                if stop.on:
                    raise Stopped()
                yield event
    except urllib.error.HTTPError as e:
        with e:
            err = _explain(cfg, e.code, e.read(20_000))
        after = e.headers.get("Retry-After") if e.headers else None
        if after and re.fullmatch(r"\d+(\.\d+)?", after):
            err.wait = float(after)
        raise err
    except (OSError, ValueError, KeyError, mk.http.client.HTTPException) as e:
        if stop.on:
            raise Stopped()
        raise _unreachable(cfg, e)
    finally:
        stop.drop(sock)


def _account(cfg):
    # Cả khi nhận "end" và khi đóng luồng đều vào đây. Mỗi lần thử chỉ cộng một lần.
    spend = cfg.pop("_spend", None)
    usage = cfg.pop("_usage", None)
    if spend and (usage is not None or cfg.get("_started")):
        spend(usage or {"in": 0, "out": 0}, mk.now_vn().date().isoformat())


def stream(cfg, system, messages, tools=(), effort="medium", ctx=8192, stop=None, on_wait=None):
    """Tối đa ba lần gọi cho một lượt, chỉ đổi khi chưa bắt đầu trả lời."""
    stop = stop or Stop()
    if "_catalog" not in cfg:
        yield from _stream_one(cfg, system, messages, tools, effort, ctx, stop, on_wait)
        return
    job, last, tries, waited = cfg["job"], None, 0, False
    for service in [cfg, *cfg.get("_alternates", ())]:
        p, catalog = service["provider"], service["_catalog"]
        # Phản biện thử dịch vụ độc lập trước, chừa một lần cho dịch vụ chính.
        limit = 2 if service is cfg and cfg.get("_alternates") else 3
        if tries >= limit:
            break
        try:
            avoid = service.get("_avoid", "")
            rows = catalog.choices(p, job, lambda: models(service)[0], avoid)
        except LLMError as e:
            last = e
            rows = []
        if not rows and job == "chat" and p == "ollama":
            rows = catalog.choices(p, "brief")
        while rows and tries < limit:
            if stop.on:
                raise Stopped()
            row = rows.pop(0)
            if not catalog.available(row["id"], job):
                continue
            tries += 1
            candidate = {**service, "model": row["id"], "caps": row["caps"]}
            try:
                for kind, value in _stream_one(candidate, system, messages, tools, policy.JOBS[job][1], ctx, stop, on_wait):
                    candidate["_started"] = True
                    if kind == "end":
                        _account(candidate)
                        if not value["text"].strip() and not value["calls"]:
                            raise LLMError("AI trả lời trống. Thử lại sau.", "empty")
                        catalog.success()
                        cfg["model"] = value["model"] = value.get("model") or row["id"]
                        cfg["caps"] = row["caps"]
                    yield kind, value
                return
            except LLMError as e:
                if candidate.get("_started") or candidate.get("_usage"):
                    raise
                if e.kind == "net" and job == "critic":
                    last = e
                    break
                if e.kind not in ("model", "quota", "busy", "tools", "key"):
                    raise
                last = e
                if e.rate and not waited and tries < limit and (e.wait is None or e.wait <= 60):
                    waited = True
                    delay = 3 if e.wait is None else e.wait + .5
                    if on_wait:
                        on_wait(delay)
                    stop.wait(delay)
                    rows.insert(0, row)
                    continue
                catalog.pause(row["id"], e)
                if not catalog.available():
                    break
            finally:
                _account(candidate)
        paused = catalog.paused(p, job, avoid)
        if paused:
            last = LLMError(paused[1], paused[0])
    raise last or LLMError("Các mô hình phù hợp đang tạm ngừng. Thử lại sau ít phút.", "model")


# ---------- danh sách model ----------

def _available(cfg):
    p = cfg["provider"]
    if p == "ollama":
        for m in (_get(cfg, "/api/tags", timeout=6).get("models") or [])[:32]:
            name = m.get("name") or m.get("model") or ""
            if not name or m.get("remote_host") or m.get("remote_model") or name.endswith("cloud"):
                continue
            if "bert" in ((m.get("details") or {}).get("family") or "") or "embed" in name.lower():
                continue
            try:
                caps = capabilities({**cfg, "model": name})
            except LLMError as e:
                if e.kind == "model":
                    continue
                raise
            yield {"id": name, "name": name, "size": (m.get("size") or 0) / 1e9, "caps": caps}
        return
    path = {"claude": "/models?limit=100", "openrouter": "/models/user"}.get(p, "/models")
    seen = set()
    while path and path not in seen and len(seen) < MAX_LIST_PAGES:
        seen.add(path)
        page = _get(cfg, path)
        for m in (page.get("data") or [])[:MAX_MODELS]:
            if not isinstance(m, dict) or len(str(m.get("id") or "")) > 200:      # tên dài hàng triệu chữ làm các phép tìm phía sau rất chậm
                continue
            name = str(m.get("id") or "").removeprefix("models/")
            caps = {}
            if p == "claude":
                c = m.get("capabilities") or {}
                caps = {"effort": bool((c.get("effort") or {}).get("supported")), "max": m.get("max_tokens") or 0}
            elif p == "openrouter":
                params = m.get("supported_parameters")
                endpoints = m.get("endpoints")
                caps = {"chat": endpoints is None or any(str(x).endswith("/chat/completions") for x in endpoints),
                        "text": "text" in (m.get("architecture") or {}).get("output_modalities", ["text"]),
                        "tools": params is None or "tools" in params, "effort": "reasoning" in (params or [])}
            row = {"id": name, "name": m.get("display_name") or m.get("name") or name,
                   "caps": caps, "created": m.get("created") or 0}
            price = m.get("pricing") or {}
            if price.get("prompt") is not None and price.get("completion") is not None:
                try:
                    row["cost"] = 4 * float(price["prompt"]) + float(price["completion"])
                except (ValueError, TypeError):
                    pass
            yield row
        path = ""
        if page.get("has_more") and page.get("last_id") and len(str(page["last_id"])) <= 512:
            path = "/models?limit=100&after_id=" + urllib.parse.quote(page["last_id"], safe="")
        elif page.get("nextPageToken") and len(str(page["nextPageToken"])) <= 512:
            path = "/models?pageToken=" + urllib.parse.quote(page["nextPageToken"], safe="")


def models(cfg):
    p = cfg["provider"]
    rows = []
    for row in _available(cfg):
        if policy.usable(p, row):
            rows.append(row)
            if len(rows) == MAX_MODELS:
                break
    if not rows:
        if p == "ollama":
            raise LLMError("Ollama chưa có mô hình văn bản trên máy. Có thể tải bằng lệnh ollama pull qwen3:8b", "model")
        raise LLMError(f"{PROVIDERS[p]['name']} không trả về mô hình văn bản dùng được.", "model")
    return rows, [r["id"] for r in policy.ranked(p, rows, "chair")]


def capabilities(cfg):
    info = _get(cfg, "/api/show", {"model": cfg["model"]}, 15)
    got = info.get("capabilities") or []
    levels = (info.get("thinking") or {}).get("values") or []
    return {"tools": "tools" in got, "thinking": "thinking" in got or any(levels), "levels": levels,
            "text": not info.get("remote_host") and not info.get("remote_model") and "embedding" not in got}


# ---------- cấu hình lưu trong sổ ----------

class Settings:
    """Nhà cung cấp, model và khóa đang dùng. Khóa được mã hóa, không bao giờ trả ngược ra giao diện."""
    providers = PROVIDERS

    def __init__(self, db):
        self.db = db
        self.catalogs = {}
        with db.lock:
            main, conn = db.get("ai"), db.get("ai.conn") or {}
            if main and main.get("provider") in PROVIDERS:
                conn[main["provider"]] = main
            if any("auto" not in c for c in conn.values()):
                # forum.roster() đọc trực tiếp ai.conn và cần trường model để hiển thị.
                clean = {p: {"provider": p, "base": c["base"], "model": "", "auto": {}}
                         for p, c in conn.items() if p in PROVIDERS and c.get("base")}
                db.put("ai.upgrade_notice", True)
                db.put("ai.ollama_share", None)
                db.put("ai.conn", clean)
                db.put("ai", clean.get((main or {}).get("provider")))
            if db.get("ai.critic") is not None:
                db.put("ai.critic", None)

    def attach(self, c, job="analyst"):
        if c["provider"] not in self.providers:
            raise LLMError("Dịch vụ này không được hỗ trợ.", "model")
        if c.get("base") != _base(c):
            c = {**c, "base": _base(c)}
            if "key" in c:
                c["key"] = self.key(c["provider"], c["base"])
        with self.db.lock:
            catalog = self.catalogs.setdefault((c["provider"], c["base"]), policy.Catalog())
        return {**c, "job": job, "_catalog": catalog, "_spend": self.spend}

    def seal(self, key, provider, host):
        return secret.seal(key)

    def unseal(self, stored, provider, host):
        return secret.unseal(stored)

    def load(self, role="main"):
        job = "analyst" if role == "main" else role
        with self.db.lock:
            main, conn = self.db.get("ai"), self.db.get("ai.conn") or {}
        routes = policy.routes(self, job, main, conn)
        if not routes:
            return None
        for c in routes:
            c.update(key=self.key(c["provider"], c["base"]), model=policy.pick(c, job))
        return {**routes[0], "_alternates": routes[1:]}

    def key(self, provider, base):
        k = self.db.get(f"ai.key.{provider}") or {}
        return self.unseal(k.get("sealed"), provider, k["host"]) if k.get("host") == _host(base) else ""   # khóa chỉ gửi tới đúng máy chủ đã nhập

    def draft(self, raw):
        """Cấu hình từ những gì người dùng vừa nhập, để trống khóa thì dùng khóa đã lưu."""
        p = raw.get("provider")
        if p not in self.providers:
            raise LLMError("Chọn một dịch vụ AI.")
        spec = PROVIDERS[p]
        base = str(raw.get("base") or "").strip().rstrip("/") if p == "other" else ""
        base = re.sub(r"/chat/completions$", "", base) or spec["base"]
        try:
            parsed = urllib.parse.urlsplit(base)
            valid = parsed.scheme in ("http", "https") and parsed.hostname and parsed.port != 0 and not re.search(r"\s", base)
        except ValueError:
            valid = False
        if not valid:
            raise LLMError("Nhập địa chỉ dịch vụ, ví dụ http://127.0.0.1:1234/v1")
        key = str(raw.get("key") or "").strip() or self.key(p, base)
        if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "::1") and key:
            raise LLMError("Địa chỉ ngoài máy bạn phải bắt đầu bằng https thì mới gửi khóa đi an toàn.")
        if spec["key"] and not key and p != "other":
            raise LLMError(f"Dán khóa API của {spec['name']} vào ô khóa.", "key")
        if re.search(r"[^\x21-\x7e]", key):
            raise LLMError("Khóa API có ký tự lạ. Chép lại cho đủ, không kèm khoảng trắng.", "key")
        return {"provider": p, "base": base, "key": key}

    def save(self, cfg):
        p, catalog = cfg["provider"], cfg["_catalog"]
        plan = {job: policy.pick(cfg, job) for job in policy.JOBS}
        c = {"provider": p, "base": cfg["base"], "model": plan["analyst"], "auto": plan}
        with self.db.lock:
            if cfg["key"]:
                self.db.put(f"ai.key.{p}", {"host": _host(c["base"]), "sealed": self.seal(cfg["key"], p, _host(c["base"]))})
            if p != "ollama":
                self.db.put("ai.ollama_share", None)
            self.db.put("ai", c)
            self.db.put("ai.conn", {**(self.db.get("ai.conn") or {}), p: c})
            self.catalogs[p, c["base"]] = catalog

    def critic(self, provider):
        """Không coi lựa chọn cũ là sự đồng ý gửi dữ liệu ra ngoài máy."""
        with self.db.lock:
            if provider == "dismiss-notice":
                self.db.put("ai.upgrade_notice", False)
            elif provider == "local-only":
                self.db.put("ai.ollama_share", None)
            elif isinstance(provider, str) and provider.startswith("allow:"):
                target = provider.removeprefix("allow:")
                if ((self.db.get("ai") or {}).get("provider") != "ollama" or target == "ollama"
                        or target not in self.providers or target not in (self.db.get("ai.conn") or {})):
                    raise LLMError("Hãy kết nối dịch vụ trước khi cho phép gửi dữ liệu phản biện.")
                self.db.put("ai.ollama_share", target)

    def forget(self, provider):
        with self.db.lock:
            self.db.run("DELETE FROM setting WHERE key=?", f"ai.key.{provider}")
            conn = self.db.get("ai.conn") or {}
            if provider in ("ollama", self.db.get("ai.ollama_share")):
                self.db.put("ai.ollama_share", None)
            old = conn.pop(provider, None)
            if old:
                self.catalogs.pop((provider, old["base"]), None)
            self.db.put("ai.conn", conn)
            if (self.db.get("ai") or {}).get("provider") == provider:
                self.db.put("ai", next((v for k, v in conn.items() if k in self.providers), None))

    def public(self):
        with self.db.lock:
            c, conn = self.db.get("ai"), self.db.get("ai.conn") or {}
            have = {r["key"][7:] for r in self.db.all("SELECT key FROM setting WHERE key LIKE 'ai.key.%'")}
        ready = bool(c and c.get("provider") in self.providers and (c["provider"] in ("ollama", "other") or c["provider"] in have))
        plan, summary, sharing = policy.describe(self, c, conn) if ready else ({}, "", "")
        return {"ready": ready, "provider": c and c.get("provider"), "model": plan.get("analyst"), "base": _base(c) if ready else None,
                "name": PROVIDERS[c["provider"]]["name"] if ready else None, "used": self.db.get("ai.used"),
                "summary": summary, "plan": plan, "sharing": sharing, "ollamaShare": self.db.get("ai.ollama_share"),
                "upgradeNotice": bool(ready and self.db.get("ai.upgrade_notice")),
                "conn": {k: v["model"] for k, v in conn.items() if k in self.providers},
                "providers": [{"id": k, "saved": k in have, **{x: v[x] for x in ("name", "key", "link", "note")}} for k, v in self.providers.items()]}

    def spend(self, usage, day):
        """Cộng dồn số token trong ngày để người dùng tự ước chi phí."""
        with self.db.lock:
            u = self.db.get("ai.used") or {}
            u = u if u.get("day") == day else {"day": day, "in": 0, "out": 0, "calls": 0}
            self.db.put("ai.used", {"day": day, "in": u["in"] + usage["in"], "out": u["out"] + usage["out"], "calls": u["calls"] + 1})


def _host(base):
    return urllib.parse.urlsplit(base or "").netloc.lower()


def connect(settings, raw):
    """Thử một câu ngắn trước khi lưu. Khóa mới có danh sách và hạn mức riêng."""
    at = time.monotonic()
    cfg = {**settings.draft(raw), "_catalog": policy.Catalog(), "auto": {}, "job": "bulk", "_spend": settings.spend}
    for _ in stream(cfg, "Bạn là phần kiểm tra kết nối.", [{"role": "user", "text": "Trả lời đúng hai chữ: sẵn sàng"}], ctx=2048):
        pass
    settings.save(cfg)
    return {"model": policy.pick(cfg, "analyst"), "seconds": round(time.monotonic() - at, 1),
            "tools": bool(policy.pick(cfg, "chat"))}


def detect():
    """Ollama có đang chạy sẵn trên máy không."""
    try:
        rows, best = models({"provider": "ollama", "base": PROVIDERS["ollama"]["base"]})
        return {"ok": True, "models": rows, "best": best[0]}
    except LLMError as e:
        return {"ok": False, "error": str(e), "kind": e.kind}
