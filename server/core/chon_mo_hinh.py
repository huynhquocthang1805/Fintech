"""Chính sách dùng chung. Không có khóa, model mặc định hay danh sách tài khoản toàn cục."""
import math
import re
import threading
import time
from urllib.parse import urlsplit

CHECKED = "2027-01-01"
SOURCES = {
    "gemini": ("https://aistudio.google.com/docs/models", "https://aistudio.google.com/docs/openai",
               "https://aistudio.google.com/docs/pricing"),
    "claude": ("https://platform.claude.com/docs/en/models/overview",
               "https://platform.claude.com/docs/en/build-with-claude/effort",
               "https://platform.claude.com/docs/en/api/models/list"),
    "openai": ("https://developers.openai.com/api/docs/models", "https://developers.openai.com/api/docs/pricing",
               "https://developers.openai.com/api/docs/guides/deployment-checklist"),
    "openrouter": ("https://openrouter.ai/docs/api_reference/models",
                   "https://openrouter.ai/docs/guides/best-practices/reasoning-tokens",
                   "https://openrouter.ai/openai/gpt-6.3-astra/"),
    "ollama": ("https://ollama.com/library", "https://docs.ollama.com/api/tags",
               "https://docs.ollama.com/capabilities/thinking", "https://ollama.com/pricing"),
}

# Từng việc trỏ vào một cột bên dưới. Tên dòng, không phải mã cứng gửi lên máy chủ.
JOBS = {
    "analyst": ("deep", "high", "Đối chiếu dữ liệu và rủi ro theo từng góc nhìn"),
    "chair": ("deep", "high", "Cân nhắc ý kiến trái chiều trước khi kết luận"),
    "critic": ("deep", "high", "Tìm điểm yếu, ưu tiên hãng khác"),
    "chat": ("tools", "medium", "Tra số liệu qua nhiều lượt gọi công cụ"),
    "brief": ("write", "medium", "Tóm tắt dữ liệu đã tính cho bản tin ngày và thị trường"),
    "bulk": ("cheap", "low", "Câu ngắn lặp lại nhiều, tiết kiệm chi phí"),
}
# Chất lượng, dùng công cụ, tổng hợp, hàng loạt.
ORDER = {
    "gemini": ("carbon neon helium hydrogen pro flash lite", "neon carbon helium hydrogen pro flash lite",
               "helium neon hydrogen carbon flash pro lite", "lite hydrogen helium flash neon pro carbon"),
    "claude": ("fable opus sonnet haiku", "opus fable sonnet haiku", "sonnet opus haiku fable", "haiku sonnet opus fable"),
    "openai": ("astra sol terra full mini luna nano", "sol astra terra full mini luna nano",
               "terra sol mini full luna astra nano", "luna nano mini terra sol full astra"),
    "openrouter": ("astra fable carbon opus sol neon full sonnet pro helium flash",
                   "sol opus neon astra fable carbon sonnet full pro helium flash",
                   "terra sonnet helium sol neon mini flash", "luna haiku lite nano hydrogen mini flash"),
    "ollama": ("qwen gemma oss llama", "qwen oss gemma llama", "gemma qwen llama oss", "gemma qwen llama oss"),
    "other": ("", "", "", ""),  # Dịch vụ tương thích tự đặt tên.
}
ORDER = {p: dict(zip(("deep", "tools", "write", "cheap"), (s.split() for s in lines))) for p, lines in ORDER.items()}

_SKIP = re.compile(r"embed|image|banana|imagen|veo|tts|audio|live|realtime|transcri|whisper|dall|moderation|robotics|computer|aqa|guard|sora|lyria|native|search|instruct-only|codex|speech|rerank|cyber|bert|safety|video|deep-research")
_PREVIEW = re.compile(r"preview|experimental|[-.:]exp\b|beta|alpha|latest$|rc\d+$")


def vendor(provider, model):
    if "/" in model:
        return model.split("/", 1)[0]
    for prefix, name in (("gpt-oss", "openai"), ("gpt-", "openai"), ("gemini", "google"), ("gemma", "google"),
                         ("claude", "anthropic"), ("qwen", "qwen"), ("llama", "meta")):
        if model.startswith(prefix):
            return name
    return {"gemini": "google", "claude": "anthropic"}.get(provider, provider)


def _line(model):
    name = model.split("/")[-1].split(":")[0]
    if name.startswith("gemini-"):
        return next((line for line in ("carbon", "neon", "helium", "hydrogen", "lite", "flash", "pro") if line in name), "")
    if name.startswith("claude-"):
        return next((line for line in ("fable", "opus", "sonnet", "haiku") if line in name), "")
    if name.startswith("gpt-oss"):
        return "oss"
    if name.startswith("gpt-"):
        for line in ("astra", "sol", "terra", "luna", "nano", "mini"):
            if line in name:
                return line
        # Bản Pro của GPT-5 cần Responses.
        if re.fullmatch(r"gpt-\d+(?:\.\d+)?o?(?:-(?:preview|latest|\d{4}-\d\d-\d\d))?", name):
            return "full"
    if re.fullmatch(r"o[134](-mini)?", name):
        return "mini" if "mini" in name else "full"
    return next((x for x in ("qwen", "gemma", "llama") if name.startswith(x)), "")


def usable(provider, row):
    name = row["id"].lower()
    if not name or _SKIP.search(name) or row.get("cloud") or row["caps"].get("text") is False:
        return False
    if provider == "openrouter" and (":batch" in name or name.split(":")[0].endswith("-pro") or not row["caps"].get("chat", True)):
        return False
    if provider in ("openai", "gemini", "claude"):
        return bool(_line(name)) and vendor(provider, name) == vendor(provider, "")
    return name not in ("openrouter/auto", "openrouter/free") and not name.endswith(":online")


def ranked(provider, rows, job, avoid=""):
    column = JOBS[job][0]
    order = ORDER[provider][column]

    def priority(row):
        name = row["id"].lower()
        line = _line(name)
        # Tách ngày phát hành khỏi số phiên bản (gpt-5-2025-08-07 < gpt-5.2).
        base = re.sub(r"-(?:20\d\d-?\d\d-?\d\d)$", "", name.split(":")[0])
        version = tuple(-int(x) for x in re.findall(r"\d{1,8}", base)[:4])
        size = row.get("size", 0)
        # Trên máy cá nhân ưu tiên bản vừa bộ nhớ. Việc ngắn lấy bản nhỏ trước.
        local = provider == "ollama"
        created = row.get("created")
        created = created if isinstance(created, (float, int)) else 0
        return (bool(avoid and vendor(provider, name) == avoid),
                bool(_PREVIEW.search(name) and not (local and name.endswith(":latest"))),
                local and size > 12, size if local and job == "bulk" else 0,
                order.index(line) if line in order else len(order),
                row.get("cost", float("inf")) if job == "bulk" else 0,
                version + (0,) * (4 - len(version)), -size, -created, name)

    result = sorted((r for r in rows if job != "chat" or r["caps"].get("tools") is not False), key=priority)
    if provider == "openrouter":
        # Trong cùng mức ổn định và độc lập, thử một model mỗi hãng trước.
        seen = set()
        def diversify(row):
            name = row["id"].lower()
            company = vendor(provider, name)
            group = (company == avoid, bool(_PREVIEW.search(name)))
            repeated = (group, company) in seen
            seen.add((group, company))
            return group, repeated
        result.sort(key=diversify)
    return result


def options(cfg, effort):
    """Chỉ dùng tham số mà giao thức và model hỗ trợ."""
    p, name, caps = cfg["provider"], cfg["model"], cfg.get("caps") or {}
    if p == "claude" and caps.get("effort"):
        return {"output_config": {"effort": effort}}
    if p == "openrouter" and caps.get("effort"):
        return {"reasoning": {"effort": effort}}
    if p == "gemini" and re.match(r"gemini-(?:2\.5|[34]|helium)", name) or p == "openai" and re.match(r"gpt-[56]|o[134]", name):
        return {"reasoning_effort": effort}
    if p == "ollama" and caps.get("thinking"):
        values = caps.get("levels") or []
        if effort in values or name.startswith("gpt-oss") and not values:
            return {"think": effort}
        return {"think": effort == "high"}
    return {}


class Catalog:
    """Một tài khoản, một dịch vụ. Đọc lại danh sách sau 15 phút, không giữ khóa."""
    def __init__(self):
        self.lock = threading.RLock()
        self.rows, self.until, self.cooling = [], 0, {}
        self.disabled_until, self.last_failure = 0, None
        self.reason = None
        self.refreshing, self.orders = False, {}
        self.refreshed = threading.Condition(self.lock)

    def _refresh(self, fetch):
        # Chỉ một lượt lấy danh sách. Khi đã có bản cũ, các ghế khác dùng ngay.
        with self.refreshed:
            if self.refreshing and not self.rows:
                self.refreshed.wait_for(lambda: not self.refreshing)
            if self.refreshing or time.monotonic() < max(self.until, self.disabled_until):
                return
            self.refreshing = True
        result = reason = None
        try:
            result = fetch()
        except Exception as error:
            if not self.rows or getattr(error, "kind", None) not in ("net", "busy"):
                if hasattr(error, "kind"):
                    reason = (error.kind, str(error))
                if getattr(error, "kind", None) in ("key", "quota", "model"):
                    result = []
                raise
        finally:
            with self.refreshed:
                if result is not None:
                    self.rows = result
                    self.orders.clear()
                self.until = time.monotonic() + (900 if result else 60)
                if reason and not self.rows:
                    self.disabled_until, self.reason = self.until, reason
                self.refreshing = False
                self.refreshed.notify_all()

    def choices(self, provider, job, fetch=None, avoid=""):
        if fetch:
            self._refresh(fetch)
        with self.lock:
            now = time.monotonic()
            if self.disabled_until > now:
                return []
            key = (provider, job, avoid)
            if key not in self.orders:
                self.orders[key] = ranked(provider, self.rows, job, avoid)
            return [r for r in self.orders[key] if self._pause(r["id"], job)[0] <= now]

    def _pause(self, model, job):
        return max(self.cooling.get(model, (0,)), self.cooling.get((model, job), (0,)))

    def paused(self, provider, job, avoid=""):
        """Chỉ giữ lý do đã ẩn khóa, không giữ ngoại lệ và yêu cầu gốc."""
        with self.lock:
            now = time.monotonic()
            if self.disabled_until > now:
                until, (kind, reason) = self.disabled_until, self.reason
            else:
                rows = self.orders.get((provider, job, avoid), ())
                first = min((self._pause(r["id"], job) for r in rows), default=(0,))
                if first[0] <= now:
                    return None
                until, kind, reason = first
            minutes, seconds = divmod(math.ceil(until - now), 60)
            delay = " ".join(x for x in (f"{minutes} phút" if minutes else "", f"{seconds} giây" if seconds else "") if x)
            return kind, f"{reason} Có thể thử lại sau {delay}."

    def available(self, model=None, job=None):
        with self.lock:
            return max(self.disabled_until, self._pause(model, job)[0]) <= time.monotonic()

    def success(self):
        with self.lock:
            self.last_failure = None

    def pause(self, model, error):
        with self.lock:
            now = time.monotonic()
            seconds = {"busy": 60, "quota": 900}.get(error.kind, 300)
            until = now + max(seconds, min(error.wait or 0, 86400))
            # Không biết gọi công cụ vẫn có thể viết bản tin hay tham gia hội đồng.
            key = (model, "chat") if error.kind == "tools" else model
            # Bốn ghế có thể đang cùng chờ một model. Chỉ tính lỗi đó một lần.
            if self.cooling.get(key, (0,))[0] > now and not (error.account or error.kind == "key"):
                return
            self.cooling[key] = (until, error.kind, str(error))
            if not (error.account or error.possible_account or error.kind in ("key", "busy")):
                return
            if error.account or error.kind == "key" or (self.last_failure is not None and now - self.last_failure < 60):
                self.disabled_until = max(self.disabled_until, until)
                self.reason = (error.kind, str(error))
                self.last_failure = None
            else:
                self.last_failure = now


def pick(c, job):
    """Dự báo để hiện trên giao diện. Khi gọi thật luôn phải có danh sách còn hạn."""
    catalog, p = c["_catalog"], c["provider"]
    rows = catalog.choices(p, job, avoid=c.get("_avoid", ""))
    if rows:
        return rows[0]["id"]
    if catalog.rows or not catalog.available():
        return ""
    return c.get("auto", {}).get(job, "")


def routes(settings, job, main, conn):
    """Dịch vụ đã kết nối cho một việc, kể cả phương án dự phòng cho phản biện."""
    if not main or main.get("provider") not in settings.providers:
        return []
    main = settings.attach(main, job)
    if job != "critic":
        return [main]
    if main["provider"] == "ollama":
        allowed = settings.db.get("ai.ollama_share")
        conn = {p: c for p, c in conn.items() if p == allowed}
    others = [settings.attach(c, job) for p, c in conn.items()
              if p != main["provider"] and p in settings.providers]
    if not others:
        return [main]
    avoid = vendor(main["provider"], pick(main, "analyst"))
    # Nếu dịch vụ chính là cổng đa hãng và dịch vụ phụ trùng hãng,
    # ưu tiên mô hình độc lập có sẵn qua cổng. Khi ngang nhau ưu tiên dịch vụ phụ.
    candidates = others + [main]
    for c in candidates:
        c["_avoid"] = avoid
    candidates.sort(key=lambda c: vendor(c["provider"], pick(c, job)) == avoid)
    return [candidates[0], main] if candidates[0] is not main else [main]


def recipient(settings, route):
    p = route["provider"]
    if p == "other":
        return urlsplit(route["base"]).hostname or settings.providers[p]["name"]
    return {"gemini": "Google (Gemini)", "claude": "Anthropic (Claude)",
            "openrouter": "OpenRouter và hãng cung cấp mô hình"}.get(p, settings.providers[p]["name"])


def describe(settings, main, conn):
    plan, parts = {}, []
    for job, label in (("analyst", "Hội đồng"), ("critic", "phản biện"), ("chat", "trợ lý"),
                       ("brief", "bản tin")):
        route = routes(settings, job, main, conn)[0]
        name = plan[job] = pick(route, job)
        if job == "analyst":
            plan["chair"] = pick(route, "chair")
            paused = route["_catalog"].paused(route["provider"], job)
        if job == "critic":
            critic = route
        if name:
            parts.append(label + " dùng " + name)
        elif job == "chat" and route["provider"] == "ollama" and route["_catalog"].rows:
            parts.append("trợ lý chỉ dùng dữ liệu có sẵn")
    if main["provider"] == "ollama":
        sharing = "Ollama xử lý câu hỏi và danh mục trên máy."
    else:
        sharing = recipient(settings, main) + " nhận câu hỏi và dữ liệu danh mục."
    if critic["provider"] != main["provider"]:
        sharing += " " + recipient(settings, critic) + " nhận vị thế của mã và ý kiến hội đồng để phản biện."
    elif main["provider"] == "ollama":
        sharing += " Phản biện cũng ở trên máy."
    else:
        sharing += " Phản biện dùng cùng dịch vụ."
    summary = paused[1].rstrip(".") if paused else ", ".join(parts) or "Mô hình sẽ được chọn ở lần gọi đầu tiên"
    return plan, sharing + " " + summary, sharing
