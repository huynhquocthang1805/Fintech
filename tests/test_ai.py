"""Thử ba giao thức trên loopback, cơ sở dữ liệu chỉ ở RAM."""
import json
from concurrent.futures import ThreadPoolExecutor
import threading
import time
from types import SimpleNamespace
from pathlib import Path
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from server.core import bots, llm
from server.core.db import DB

PROMPT = [{"role": "user", "text": "test"}]
TOOLS = [{"name": "quote", "description": "price", "schema": {"type": "object"}}]


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, obj, retry=None):
        self.send_response(status)
        if retry is not None:
            self.send_header("Retry-After", str(retry))
        self.end_headers()
        self.wfile.write((obj if isinstance(obj, str) else json.dumps(obj)).encode())

    def do_GET(self):
        p, path = self.path[1:].split("/", 1)
        self.server.gets.append(path)
        if self.server.on_get:
            return self.send(*self.server.on_get(path))
        data = self.server.rows[p]
        if path == "api/tags":
            return self.send(200, {"models": data})
        if path == "models?limit=100" and len(data) > 1:
            return self.send(200, {"data": data[:1], "has_more": True, "last_id": "first"})
        if "after_id=" in path:
            data = data[1:]
        self.send(200, {"data": data})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = body["model"]
        p, path = self.path[1:].split("/", 1)
        if path == "api/show":
            caps = ["completion", "thinking"]
            if name.startswith("qwen"):
                caps.append("tools")
            return self.send(200, {"capabilities": caps})
        self.server.posts.append((p, path, body))
        mode = self.server.respond(name) if self.server.respond else None
        if isinstance(mode, tuple):
            return self.send(mode[0], {"error": {"message": mode[1]}}, *mode[2:])
        if mode == "disconnect":
            return
        code = self.server.errors.get(name)
        if code:
            return self.send(code, {"error": {"message": "insufficient_quota" if code == 429 else "denied"}})
        if path == "api/chat":
            return self.send(200, {"message": {"content": "yes"}, "done": True})
        if path == "messages":
            thinking = mode in ("empty", "think_error")
            events = [{"type": "message_start", "message": {"model": name, "usage": {"input_tokens": 3000}}},
                      {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking" if thinking else "text"}},
                      {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "..."}
                       if thinking else {"type": "text_delta", "text": "yes"}}]
            if mode in ("think_error", "text_error"):
                events.append({"type": "error", "error": {"type": "overloaded_error"}})
            else:
                events.append({"type": "message_delta", "usage": {"output_tokens": 16000 if thinking else 600},
                               "delta": {"stop_reason": "max_tokens" if thinking else "end_turn"}})
        elif path == "responses":
            if body["input"][-1].get("type") == "function_call_output":
                events = [{"type": "response.output_text.delta", "delta": "yes"},
                          {"type": "response.completed", "response": {"model": name}}]
            else:
                call = {"type": "function_call", "call_id": "c1", "name": "quote", "arguments": "{}"}
                events = [{"type": "response.completed", "response": {"output": [call]}}]
        else:
            events = [{"choices": [{"delta": {"content": "yes"}, "finish_reason": "stop"}],
                       "model": self.server.alias or name}]
        self.send(200, "".join("data: " + json.dumps(e) + "\n\n" for e in events))


class Auto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        for p, spec in llm.PROVIDERS.items():
            cls.enterClassContext(patch.dict(spec, base=f"http://127.0.0.1:{server.server_port}/{p}"))

    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.con.close)
        self.settings = llm.Settings(self.db)
        self.server.rows, self.server.errors = {}, {}
        self.server.respond = self.server.on_get = None
        self.server.gets, self.server.posts, self.server.alias = [], [], None

    def connect(self, p, names):
        self.server.rows[p] = [{"id": n, "capabilities": {"effort": {"supported": True}}}
                               if isinstance(n, str) else n for n in names]
        llm.connect(self.settings, {"provider": p, "model": "ignored", "key": "" if p == "ollama" else "local-test"})

    def ask(self, job, messages=PROMPT):
        cfg = self.settings.load(job)
        result = list(llm.stream(cfg, "test", messages, tools=TOOLS if job == "chat" else ()))[-1][1]
        self.assertEqual(cfg["model"], result["model"])
        return result

    def test_gemini(self):
        self.connect("gemini", ["models/gemini-3.1-flash-lite", "gemini-4-carbon-preview", "gemini-4-neon",
                                "gemini-4-carbon", "gemini-4-live", "gemini-helium", "gemini-4-carbon-image"])
        for job, suffix, effort in [("chair", "4-carbon", "high"), ("analyst", "4-carbon", "high"),
                                    ("chat", "4-neon", "medium"), ("brief", "helium", "medium"),
                                    ("bulk", "3.1-flash-lite", "low")]:
            self.assertEqual(self.ask(job)["model"], "gemini-" + suffix)
            self.assertEqual(self.server.posts[-1][2]["reasoning_effort"], effort)
        self.assertEqual(self.server.gets, ["models"])
        self.server.alias = "snapshot-1"
        self.assertEqual(self.ask("analyst")["model"], "snapshot-1")

    def test_claude_pagination_and_critic(self):
        self.connect("claude", ["claude-haiku-5-5", "claude-fable-5-1", "claude-fable-5-2", "claude-opus-5-6",
                                "claude-sonnet-5-6", "claude-fable-6-preview"])
        self.assertIn("models?limit=100&after_id=first", self.server.gets)
        self.assertEqual(self.ask("brief")["model"], "claude-sonnet-5-6")
        self.assertEqual(self.ask("chat")["model"], "claude-opus-5-6")
        self.connect("openai", ["gpt-5-mini"])
        self.assertEqual(self.ask("critic")["model"], "claude-fable-5-2")
        self.assertEqual(self.server.posts[-1][2]["output_config"], {"effort": "high"})
        self.settings.forget("claude")
        self.assertEqual(self.ask("critic")["model"], "gpt-5-mini")

    def test_free_gemini_keeps_helium_after_two_refusals(self):
        names = ["gemini-4-carbon", "gemini-4-neon", "gemini-helium"]
        for refused in [(403, "forbidden"), (404, "not found"), (429, "insufficient_quota"),
                        (403, "Your API key does not have access to this model."),
                        (400, "No permission to access the requested model."),
                        (429, "You exceeded your current quota, please check your plan and billing details."),
                        (429, "Quota exceeded. Check your billing details. Please retry in 20s."),
                        (429, "Quota exceeded for free_tier_requests_per_minute, limit: 0, model: paid. Retry in 15s")]:
            with self.subTest(refused=refused):
                self.server.respond = None
                self.connect("gemini", names)
                self.server.posts.clear()
                self.server.respond = lambda model: refused if model != names[2] else None
                with patch.object(llm.Stop, "wait") as wait:
                    self.assertEqual(self.ask("analyst")["model"], names[2])
                    self.assertEqual(self.ask("chat")["model"], names[2])
                    self.assertEqual(self.ask("brief")["model"], names[2])
                    wait.assert_not_called()
                self.assertEqual([r[2]["model"] for r in self.server.posts], names + names[2:]*2)
                self.assertTrue(self.settings.load()["_catalog"].available())
                self.assertTrue(self.council())
                self.assertEqual(len(self.server.posts), 13)

    def test_other_tool_errors_only_exclude_chat(self):
        self.connect("other", ["m3", "m2", "m1"])
        self.server.posts.clear()
        self.server.respond = lambda model: (400, "Model does not support tools") if model != "m1" else None
        self.assertEqual(self.ask("chat")["model"], "m1")
        self.assertEqual(self.ask("chat")["model"], "m1")
        self.server.respond = None
        self.assertEqual(self.ask("analyst")["model"], "m3")
        self.assertEqual([r[2]["model"] for r in self.server.posts], ["m3", "m2", "m1", "m1", "m3"])

    def test_chat_responses_round_trip(self):
        self.connect("openai", ["gpt-6.3-astra", "gpt-6-luna", "gpt-6.2-sol", "gpt-6.1-terra"])
        self.assertEqual(self.ask("brief")["model"], "gpt-6.1-terra")
        self.assertEqual(self.ask("chair")["model"], "gpt-6.3-astra")
        end = self.ask("chat")
        self.assertEqual(end["calls"][0]["id"], "c1")
        answer = self.ask("chat", PROMPT + [dict(end, role="assistant"), {"role": "tool", "id": "c1", "text": "42"}])
        self.assertEqual(answer["text"], "yes")
        _, path, body = self.server.posts[-1]
        self.assertEqual(path, "responses")
        self.assertFalse(body["store"])
        self.assertEqual(body["input"][-2]["type"], "function_call")
        self.assertEqual(body["model"], "gpt-6.2-sol")

    def test_quota_denial_and_recovery(self):
        self.connect("openai", ["gpt-5.2", "gpt-5.4", "gpt-5.3", "gpt-5-mini", "gpt-5.5-preview", "gpt-image-1"])
        self.server.errors["gpt-5.4"] = 429
        self.assertEqual(self.ask("analyst")["model"], "gpt-5.3")
        self.assertEqual([r[2]["model"] for r in self.server.posts[1:]], ["gpt-5.4", "gpt-5.3"])
        self.server.errors.clear()
        self.assertEqual(self.ask("chair")["model"], "gpt-5.3")
        self.assertEqual(self.settings.public()["model"], "gpt-5.3")
        self.settings.load()["_catalog"].cooling.clear()
        self.assertEqual(self.ask("chair")["model"], "gpt-5.4")

    def council(self, events=None):
        b = bots.Bots.__new__(bots.Bots)
        b.db, b.conf = self.db, self.settings
        b.view = SimpleNamespace(lines=lambda m: (["macro"], {}))
        b.gather = lambda *args: {"a": {"symbol": "ABC", "name": "ABC", "price": 100, "signal": None},
                                  "news": [{"at": "2026-01-01", "source": "fake", "title": "test", "text": "", "url": ""}],
                                  "basic": ["b"], "tech": ["t"], "ml": ["m"], "market": ["k"],
                                  "flow": ["f"], "risk": ["r"], "held": "", "events": []}
        b.vote = lambda *args: {"lines": ["vote"], "score": 0, "bots": {}}
        if events is None:
            events = []
        try:
            b.council(None, "vn", "ABC", events.append, llm.Stop())
        except llm.LLMError:
            return False
        return events[-1]["k"] == "done"

    def test_council_call_counts(self):
        top = "claude-fable-5-2"
        names = [top] + [f"claude-opus-5-{i}" for i in range(9)]
        quota = (429, "insufficient_quota")
        for mode, low, high in [(None, 8, 8), ("only_top", 9, 12), (quota, 2, 8),
                                ((402, "account quota exceeded"), 1, 4), ((403, "account blocked"), 1, 4),
                                ((429, "rate limit"), 3, 12), ((500, "busy"), 2, 8), ((401, "revoked"), 1, 4),
                                ("empty", 6, 6), ("think_error", 6, 6), ("text_error", 6, 6), ("disconnect", 6, 6)]:
            with self.subTest(mode=mode):
                self.server.respond = None
                self.connect("claude", names)
                self.server.posts.clear()
                self.db.put("ai.used", None)

                def answer(model):
                    time.sleep(.04)
                    if mode == "only_top":
                        return quota if model == top else None
                    return mode

                self.server.respond = answer
                with patch.object(llm.Stop, "wait"):
                    done = self.council()
                n = len(self.server.posts)
                self.assertEqual(done, mode in (None, "only_top"))
                self.assertTrue(low <= n <= high, (mode, n))
                if mode in (None, "empty", "think_error", "text_error", "only_top"):
                    used = self.db.get("ai.used")
                    paid = 8 if done else 6
                    output = 600 if done else 16000 if mode == "empty" else 0
                    self.assertEqual((used["calls"], used["in"], used["out"]), (paid, paid*3000, paid*output))

    def test_counts_answers_without_token_usage_once(self):
        self.connect("gemini", ["gemini-4-carbon", "gemini-helium"])
        self.assertEqual(self.settings.public()["used"]["calls"], 1)
        self.server.posts.clear()
        self.db.put("ai.used", None)
        self.assertTrue(self.council())
        self.assertEqual(len(self.server.posts), 8)
        used = self.settings.public()["used"]
        self.assertEqual((used["calls"], used["in"], used["out"]), (8, 0, 0))
        # Bỏ qua lượt bị từ chối trước phản hồi, tính một lần cho câu trả lời thay thế.
        self.server.errors["gemini-4-carbon"] = 404
        self.ask("chair")
        self.assertEqual(len(self.server.posts), 10)
        self.assertEqual(self.settings.public()["used"]["calls"], 9)
        self.connect("openai", ["gpt-6.2-sol"])
        self.assertEqual(self.ask("chat")["calls"][0]["name"], "quote")
        self.assertEqual(self.settings.public()["used"]["calls"], 11)

    def test_per_request_budget_and_one_short_wait(self):
        self.connect("openai", ["gpt-5.4", "gpt-5.3", "gpt-5.2", "gpt-5-mini"])
        self.server.posts.clear()
        self.server.respond = lambda name: (429, "Retry in 2s")
        with patch.object(llm.Stop, "wait") as wait, self.assertRaises(llm.LLMError):
            self.ask("analyst")
        wait.assert_called_once_with(2.5)
        self.assertEqual([r[2]["model"] for r in self.server.posts], ["gpt-5.4", "gpt-5.4", "gpt-5.3"])
        with self.assertRaises(llm.LLMError):
            self.ask("chair")
        self.assertEqual(len(self.server.posts), 3)

    def test_council_waits_for_rate_window(self):
        for response, seconds in [((429, "Retry in 20s"), 20), ((429, "rate limited", 20), 20),
                                  ((429, "Quota exceeded per minute"), 60)]:
            with self.subTest(response=response):
                self.server.respond = None
                self.connect("claude", ["claude-opus-5-6"])
                self.server.posts.clear()
                events, calls = [], iter(range(1, 10))
                unlocked = threading.Event()

                def limit(model):
                    if next(calls) > 5 and not unlocked.is_set():
                        return response

                self.server.respond = limit
                with patch.object(llm.Stop, "wait", side_effect=lambda delay: unlocked.set()) as wait:
                    self.assertTrue(self.council(events))
                wait.assert_called_once_with(seconds + .5)
                self.assertEqual([e["s"] for e in events if e["k"] == "wait"], [seconds])
                self.assertEqual(len(self.server.posts), 9)
                self.assertEqual(len(events[-1]["bots"]), 7)

    def test_router_avoids_same_vendor_and_requires_tools(self):
        self.connect("openrouter", [{"id": "openai/gpt-6.3-astra", "supported_parameters": ["reasoning"]},
                                    {"id": "anthropic/claude-fable-5.2", "supported_parameters": ["tools", "reasoning"]}])
        self.assertIn("models/user", self.server.gets)
        self.assertEqual(self.ask("chat")["model"], "anthropic/claude-fable-5.2")
        self.assertEqual(self.server.posts[-1][2]["reasoning"], {"effort": "medium"})
        self.connect("openai", ["gpt-5"])
        self.assertEqual(self.ask("critic")["model"], "anthropic/claude-fable-5.2")

    def test_local_only(self):
        self.connect("ollama", [{"name": "qwen4:cloud"}, {"name": "qwen5", "remote_host": "remote"},
                               {"name": "gemma4", "size": 2e9}, {"name": "qwen3:8b", "size": 5e9}])
        self.assertEqual(self.server.posts[0][2]["model"], "gemma4")
        self.assertEqual(self.ask("chat")["model"], "qwen3:8b")
        self.assertIn("tools", self.server.posts[-1][2])
        self.ask("chair")
        self.assertTrue(self.server.posts[-1][2]["think"])

    def test_migrate_preserves_sealed_key(self):
        self.connect("openai", ["gpt-5-mini"])
        before = self.db.get("ai.key.openai")
        old = dict(self.db.get("ai"), model="old", caps={"tools": True})
        old.pop("auto")
        self.db.put("ai", old)
        self.db.put("ai.conn", {"openai": old})
        self.db.put("ai.critic", "openai")
        self.settings = llm.Settings(self.db)
        self.assertEqual(self.db.get("ai.key.openai"), before)
        self.assertIsNone(self.db.get("ai.critic"))
        self.assertNotIn("old", json.dumps(self.db.get("ai.conn")))
        self.assertNotIn("local-test", json.dumps(self.settings.public()))
        self.assertEqual(self.settings.load()["key"], "local-test")
        self.assertEqual(self.ask("chair")["model"], "gpt-5-mini")

    def test_bad_key_does_not_replace_working_connection(self):
        self.connect("openai", ["gpt-5"])
        self.server.errors["gemini-4-neon"] = 401
        with self.assertRaises(llm.LLMError):
            self.connect("gemini", ["gemini-4-neon"])
        self.assertEqual(self.settings.public()["provider"], "openai")

    def test_pause_explains_cause_and_retry_time(self):
        for response, cause, minutes, calls in [
                ((401, "revoked"), "Khóa API", 5, 1),
                ((402, "no credit"), "hết hạn mức", 15, 1),
                ((403, "Account is blocked for every model"), "Tài khoản Claude", 5, 1),
                ((500, "busy"), "lỗi 500", 1, 2),
                ((403, "forbidden"), "quyền truy cập", 5, 2)]:
            with self.subTest(response=response):
                self.server.respond = None
                self.connect("claude", ["claude-fable-5-2", "claude-opus-5-6"])
                self.server.posts.clear()
                self.server.respond = lambda model: response
                now = time.monotonic()
                with patch.object(llm.policy.time, "monotonic", return_value=now) as clock:
                    for offset, left in [(0, f"{minutes} phút"), (60*minutes - 10, "10 giây")]:
                        clock.return_value = now + offset
                        with self.assertRaises(llm.LLMError) as error:
                            self.ask("chair")
                        for msg in (str(error.exception), self.settings.public()["summary"]):
                            self.assertIn(cause, msg)
                            self.assertIn("thử lại sau " + left, msg)
                            self.assertNotIn("claude-opus", msg)
                    self.assertEqual(len(self.server.posts), calls)
                    self.server.respond = None
                    clock.return_value = now + 60*minutes + 1
                    self.assertEqual(self.ask("chair")["model"], "claude-fable-5-2")
                    self.assertEqual(len(self.server.posts), calls + 1)

    def test_cold_catalog_remembers_wrong_key(self):
        self.connect("gemini", ["gemini-helium"])
        self.settings = llm.Settings(self.db)
        self.server.on_get = lambda path: (401, {"error": {"message": "revoked"}})
        self.server.gets.clear()
        self.server.posts.clear()
        for _ in range(2):
            with self.assertRaisesRegex(llm.LLMError, "Khóa API.*thử lại sau 1 phút"):
                self.ask("chair")
        self.assertEqual(len(self.server.gets), 1)
        self.assertEqual(self.server.posts, [])

    def test_web_service_restrictions_apply_to_old_critic(self):
        self.connect("ollama", [{"name": "qwen3:8b"}])
        self.connect("gemini", ["gemini-4-carbon"])
        self.settings.providers = {"gemini": llm.PROVIDERS["gemini"]}
        self.assertEqual(list(self.settings.public()["conn"]), ["gemini"])
        self.assertEqual(self.ask("critic")["model"], "gemini-4-carbon")
        with self.assertRaises(llm.LLMError):
            self.settings.draft({"provider": "ollama"})

    def test_settings_use_storage_hooks(self):
        with patch.object(self.settings, "seal", return_value="sealed-test") as write:
            self.connect("openai", ["gpt-5.1"])
        host = self.db.get("ai.key.openai")["host"]
        write.assert_called_once_with("local-test", "openai", host)
        with patch.object(self.settings, "unseal", return_value="unsealed-test") as read:
            self.assertEqual(self.settings.load()["key"], "unsealed-test")
            read.assert_called_once_with("sealed-test", "openai", host)

    def test_no_second_answer_after_partial_stream(self):
        self.connect("openai", ["gpt-5.4", "gpt-5-mini"])

        def partial(*args):
            yield "text", "first"
            raise llm.LLMError("overloaded", "busy")

        with patch.object(llm, "_stream_one", side_effect=partial) as calls:
            with self.assertRaises(llm.LLMError):
                self.ask("analyst")
            self.assertEqual(calls.call_count, 1)

    def test_catalog_scoped_to_connection(self):
        self.connect("gemini", ["gemini-4-carbon", "gemini-4-neon"])
        self.server.errors["gemini-4-carbon"] = 429
        self.assertEqual(self.ask("chair")["model"], "gemini-4-neon")
        del self.server.errors["gemini-4-carbon"]
        self.connect("gemini", ["gemini-4-carbon", "gemini-4-neon"])
        self.assertEqual(self.ask("chair")["model"], "gemini-4-carbon")

    def test_critic_prioritizes_independent_vendor_when_gateway_is_primary(self):
        self.connect("openai", ["gpt-5"])
        self.connect("openrouter", ["openai/gpt-6.3-astra", "anthropic/claude-fable-5.2"])
        self.assertEqual(self.ask("chair")["model"], "openai/gpt-6.3-astra")
        self.assertEqual(self.ask("critic")["model"], "anthropic/claude-fable-5.2")
        self.assertEqual(self.settings.public()["plan"]["critic"], "anthropic/claude-fable-5.2")

    def test_router_public_sample(self):
        # Trích danh sách công khai 01/01/2027, thêm một dòng giả không hỗ trợ chat.
        rows = json.loads(Path(__file__).with_name("openrouter_sample.json").read_text(encoding="utf8"))
        rows.append({"id": "openai/gpt-9-astra", "endpoints": ["/api/v1/responses"]})
        self.connect("openrouter", rows)
        self.assertEqual([body["model"] for _, _, body in self.server.posts], ["openai/gpt-6-luna"])
        self.assertEqual(self.ask("chat")["model"], "openai/gpt-6.2-sol")
        self.assertEqual(self.ask("brief")["model"], "openai/gpt-6.1-terra")
        self.assertEqual(self.ask("analyst")["model"], "openai/gpt-6.3-astra")
        self.server.errors["openai/gpt-6.3-astra"] = 404
        self.assertEqual(self.ask("chair")["model"], "anthropic/claude-fable-5.2")
        self.assertEqual(len(self.server.posts), 6)
        self.assertFalse(any(":batch" in r["id"] or "-pro" in r["id"] for r in self.settings.load()["_catalog"].rows))

    def test_upgrade_keeps_ollama_local_until_explicitly_shared(self):
        self.connect("gemini", ["gemini-4-carbon"])
        self.connect("ollama", [{"name": "qwen3:8b"}])
        conn = self.db.get("ai.conn")
        for row in conn.values():
            row.pop("auto")
        self.db.put("ai.conn", conn)
        self.db.put("ai", conn["ollama"])
        self.db.put("ai.critic", "gemini")
        self.settings = llm.Settings(self.db)
        self.assertTrue(self.settings.public()["upgradeNotice"])
        self.assertIn("Mô hình sẽ được chọn ở lần gọi đầu tiên", self.settings.public()["summary"])
        self.assertNotIn("tự chọn khi gọi", self.settings.public()["summary"])
        self.assertIn("trên máy", self.settings.public()["sharing"])
        self.server.posts.clear()
        self.server.gets.clear()
        self.settings.critic("gemini")  # yêu cầu từ trang cũ không phải sự đồng ý
        self.ask("critic")
        self.assertEqual(self.server.gets, ["api/tags"])
        self.settings.critic("dismiss-notice")
        self.settings = llm.Settings(self.db)
        self.assertFalse(self.settings.public()["upgradeNotice"])
        self.settings.critic("allow:gemini")
        self.assertIn("Google", self.settings.public()["sharing"])
        self.ask("critic")
        self.settings.critic("local-only")
        self.ask("critic")
        self.assertEqual([p for p, _, _ in self.server.posts], ["ollama", "gemini", "ollama"])
        self.settings.critic("allow:gemini")
        self.settings.forget("gemini")
        self.assertIsNone(self.settings.public()["ollamaShare"])

    def test_remote_sharing_is_named(self):
        self.connect("gemini", ["gemini-4-carbon"])
        self.connect("claude", ["claude-fable-5-2"])
        public = self.settings.public()
        self.assertFalse(public["upgradeNotice"])
        self.assertIn("Anthropic", public["summary"])
        self.assertIn("Google", public["summary"])
        self.server.posts.clear()
        self.ask("analyst")
        self.ask("critic")
        self.assertEqual([p for p, _, _ in self.server.posts], ["claude", "gemini"])

    def test_list_refresh_does_not_block_readers(self):
        self.connect("openai", ["gpt-5"])
        self.settings.load()["_catalog"].until = 0
        started, release = threading.Event(), threading.Event()

        def slow(path):
            started.set()
            release.wait(3)
            return 500, {"error": {"message": "overloaded"}}

        self.server.on_get = slow
        self.server.posts.clear()
        self.server.gets.clear()
        with ThreadPoolExecutor(4) as pool:
            refreshing = pool.submit(self.ask, "analyst")
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(pool.submit(self.settings.public).result(timeout=1)["model"], "gpt-5")
                self.assertEqual(pool.submit(self.ask, "chair").result(timeout=1)["model"], "gpt-5")
            finally:
                release.set()
            self.assertEqual(refreshing.result()["model"], "gpt-5")
        self.ask("chat")
        self.assertEqual(len(self.server.gets), 1)
        self.assertEqual(len(self.server.posts), 3)

    def test_list_limits(self):
        self.server.on_get = lambda path: (200, {"data": [{"id": "claude-opus-5-6"}], "has_more": True,
                                                 "last_id": str(len(self.server.gets))})
        self.connect("claude", [])
        self.assertEqual(len(self.server.gets), llm.MAX_LIST_PAGES)
        self.assertEqual(len(self.server.posts), 1)
        self.server.on_get = lambda path: (200, {"data": [{"id": "gpt-5"}] * 20000})
        self.connect("openai", [])
        self.assertEqual(len(self.settings.load()["_catalog"].rows), llm.MAX_MODELS)
        with patch.object(llm, "MAX_LIST_BYTES", 64):
            self.server.on_get = lambda path: (200, {"data": [{"id": "gpt-5", "name": "x" * 200}]})
            with self.assertRaises(llm.LLMError):
                self.connect("openai", [])
        self.assertEqual(len(self.server.posts), 2)
        self.assertEqual(len(self.server.gets), llm.MAX_LIST_PAGES + 2)

    def test_named_service_ignores_saved_address(self):
        self.connect("gemini", ["gemini-4-carbon"])
        base = llm.PROVIDERS["gemini"]["base"]
        forged = llm.PROVIDERS["claude"]["base"]
        self.server.rows["claude"] = ["wrong"]
        self.db.put("ai", dict(self.db.get("ai"), base=forged))
        self.settings = llm.Settings(self.db)
        self.assertEqual(self.settings.public()["base"], base)
        self.assertEqual(self.settings.load()["base"], base)
        self.assertEqual(self.settings.draft({"provider": "ollama", "base": forged})["base"], llm.PROVIDERS["ollama"]["base"])
        self.server.posts.clear()
        self.ask("analyst")
        self.assertEqual([p for p, _, _ in self.server.posts], ["gemini"])

    def test_unreachable_critic_tries_main_only_before_start(self):
        self.connect("claude", ["claude-opus-5-6", "claude-sonnet-5-6"])
        self.connect("openai", ["gpt-5.4"])
        self.server.posts.clear()
        self.server.respond = lambda name: "disconnect" if "claude" in name else None
        self.assertEqual(self.ask("critic")["model"], "gpt-5.4")
        self.assertEqual([p for p, _, _ in self.server.posts], ["claude", "openai"])
        self.server.posts.clear()
        self.server.respond = lambda name: "think_error"
        with self.assertRaises(llm.LLMError):
            self.ask("critic")
        self.assertEqual([p for p, _, _ in self.server.posts], ["claude"])

    def test_critic_keeps_last_try_for_main(self):
        for error in [(429, "Retry in 2s"), (404, "not found")]:
            with self.subTest(error=error):
                self.server.respond = None
                self.connect("claude", ["claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6"])
                self.connect("gemini", ["gemini-helium"])
                self.server.posts.clear()
                self.server.respond = lambda name: error if name.startswith("claude") else None
                with patch.object(llm.Stop, "wait") as wait:
                    self.assertEqual(self.ask("critic")["model"], "gemini-helium")
                self.assertEqual(wait.call_count, int(error[0] == 429))
                self.assertEqual([p for p, _, _ in self.server.posts], ["claude", "claude", "gemini"])

    def test_latest_version_and_bulk_display(self):
        self.connect("gemini", ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"])
        self.assertEqual([r[2]["model"] for r in self.server.posts], ["gemini-3.5-flash-lite"])
        self.assertNotIn("việc ngắn", self.settings.public()["summary"])
        self.connect("openai", ["gpt-5-2025-08-07", "gpt-5.2"])
        self.assertEqual(self.ask("chair")["model"], "gpt-5.2")
        self.assertEqual(len(self.server.posts), 3)

    def test_bad_url_and_key_echo(self):
        for base in ["http://[bad", "http://localhost:wrong", "http://:8000"]:
            with self.assertRaises(llm.LLMError):
                llm.connect(self.settings, {"provider": "other", "base": base})
        self.assertEqual(self.server.gets, [])
        self.assertEqual(self.server.posts, [])
        self.server.respond = lambda name: (400, "failed for local-test.")
        with self.assertRaises(llm.LLMError) as error:
            self.connect("openai", ["gpt-5", "gpt-5-mini"])
        self.assertNotIn("local-test", str(error.exception))
        self.assertIn("[đã ẩn]", str(error.exception))
        self.assertEqual(len(self.server.posts), 1)

    def test_hanging_council_does_not_buy_a_second_attempt(self):
        self.connect("claude", [f"claude-opus-5-{i}" for i in range(10)])
        self.server.posts.clear()
        self.server.respond = lambda name: time.sleep(.35) or "disconnect"
        request = llm._open
        with patch.object(llm, "_open", side_effect=lambda url, headers, body, timeout:
                          request(url, headers, body, .15)):
            self.assertFalse(self.council())
        self.assertEqual(len(self.server.posts), 6)
