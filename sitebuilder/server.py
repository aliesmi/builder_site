# -*- coding: utf-8 -*-
"""
بک‌اند «سایت‌ساز هوشمند»
=========================
کارها:
  ۱) سرو کردن فایل فرم (index.html)
  ۲) /api/generate  → پرامپت را به سرویس هوش مصنوعی می‌فرستد و HTML کامل برمی‌گرداند
  ۳) /api/refine    → سایت ساخته‌شده را بر اساس درخواست کاربر اصلاح می‌کند
  ۴) /api/test      → کلید و اتصال را بدون ساخت سایت تست می‌کند
  ۵) /api/health    → وضعیت سرور و کلیدهای تنظیم‌شده روی سرور

سرویس‌های پشتیبانی‌شده (provider):
  anthropic          → api.anthropic.com        (Claude)
  openai             → api.openai.com           (GPT)
  google             → generativelanguage...    (Gemini)
  compatible         → هر سرویس سازگار با OpenAI: OpenRouter, Groq, DeepSeek,
                       avalai, gapgpt, Ollama, LM Studio و ...

کلید API را می‌توانید از داخل خود سایت (تنظیمات) وارد کنید — در آن صورت
فقط در مرورگر خودتان ذخیره می‌شود و با هر درخواست به این سرور می‌آید و
هیچ‌جا نوشته/لاگ نمی‌شود. یا می‌توانید روی سرور در متغیرهای محیطی بگذارید:

    export ANTHROPIC_API_KEY="sk-ant-..."
    export OPENAI_API_KEY="sk-..."
    export GEMINI_API_KEY="..."
    python3 server.py

بدون کلید هم اجرا می‌شود و خروجی دمو می‌سازد.
"""
import json
import os
import re
import time
import traceback
from datetime import datetime
from pathlib import Path

import requests
from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).parent
GEN_DIR = BASE_DIR / "generated"
GEN_DIR.mkdir(exist_ok=True)

# ╔══════════════════════════════════════════════════════════════════════╗
# ║   ✳️  تنها جایی که باید تغییر بدهید — کلید API خود را اینجا بگذارید   ║
# ╚══════════════════════════════════════════════════════════════════════╝
API_KEY = ""                     # ← کلید API را داخل این دو کوتیشن بگذارید، مثل: "sk-ant-xxxx"
PROVIDER = "anthropic"           # "anthropic" | "openai" | "google" | "compatible"
MODEL = ""                       # خالی بگذارید تا مدل پیش‌فرض همان سرویس استفاده شود
BASE_URL = ""                    # فقط برای PROVIDER="compatible" لازم است
MAX_TOKENS = 12000               # حداکثر طول خروجی (سقف مدل را رعایت کنید)

# اگر ترجیح می‌دهید کلید را در متغیر محیطی بگذارید (امن‌تر برای سرور):
#   export AI_API_KEY="sk-..."
# این خط، متغیر محیطی را بر مقدار بالاتر اولویت می‌دهد و لازم نیست چیزی را در کد بنویسید.
API_KEY = os.environ.get("AI_API_KEY", "") or API_KEY
PROVIDER = os.environ.get("AI_PROVIDER", "") or PROVIDER
MODEL = os.environ.get("AI_MODEL", "") or MODEL
BASE_URL = os.environ.get("AI_BASE_URL", "") or BASE_URL
MAX_TOKENS = int(os.environ.get("AI_MAX_TOKENS", "") or MAX_TOKENS)

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-5",
    "openai": "gpt-4o",
    "google": "gemini-2.5-pro",
    "compatible": "anthropic/claude-sonnet-4.5",
}
DEFAULT_BASE = {
    "openai": "https://api.openai.com/v1",
    "compatible": "https://openrouter.ai/api/v1",
}
# نمونهٔ آدرس پایه برای سرویس‌های دیگر:
#   OpenRouter → https://openrouter.ai/api/v1
#   avalai     → https://api.avalai.ir/v1
#   DeepSeek   → https://api.deepseek.com/v1
#   Groq       → https://api.groq.com/openai/v1
#   Ollama     → http://localhost:11434/v1


def active_model():
    """مدل نهایی که استفاده می‌شود."""
    return MODEL or DEFAULT_MODELS.get(PROVIDER, "")


def active_base():
    return (BASE_URL or DEFAULT_BASE.get(PROVIDER, "")).rstrip("/")


SYSTEM_PROMPT = (
    "You are an elite front-end designer and Persian (Farsi) copywriter. "
    "Your ENTIRE response must be ONE complete, self-contained .html document "
    "(inline <style> and <script> only, no markdown fences, no explanations) — it will be "
    "saved and delivered to the user as a downloadable .html file. "
    "The document must be <html lang=\"fa\" dir=\"rtl\"> unless the brief asks otherwise. "
    "RESPONSIVE DESIGN IS MANDATORY: mobile-first, breakpoints at max-width 480px and 768px, "
    "fluid clamp() typography, a working hamburger menu on mobile, and no horizontal scrolling. "
    "CONTENT ENRICHMENT: if the brief is sparse, infer the brand's mission from its name and "
    "tagline and write rich, warm, persuasive Persian copy so the site never looks dry or empty; "
    "but never invent fake phone numbers, addresses, prices or false claims. "
    "LAYOUT FOR MULTI-ITEM SECTIONS: show items as cards side by side; when a section has 3 or "
    "more items, render them as a horizontal scroll-snap slider with prev/next buttons, inside "
    "that section's own block. Use no external JS libraries and no external CSS frameworks."
)

app = Flask(__name__)


# ---------------------------------------------------------------- بی‌کش بودن
@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/files/<path:name>")
def files(name):
    return send_from_directory(GEN_DIR, name)


# ---------------------------------------------------------------- کمک‌ها
class AIError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def _friendly_http_error(provider, status, body):
    """ترجمهٔ خطای سرویس به پیام فارسی قابل‌فهم."""
    snippet = re.sub(r"\s+", " ", (body or ""))[:300]
    low = snippet.lower()
    if status in (401, 403):
        return f"کلید API پذیرفته نشد (کد {status}). کلید را دوباره کپی کنید؛ گاهی فاصلهٔ اضافی یا کلیدِ سرویس دیگر باعث این خطا می‌شود. {snippet}"
    if status == 404:
        return f"مدل یا آدرس پیدا نشد (کد 404). نام مدل و آدرس پایه را بررسی کنید. {snippet}"
    if status == 429:
        if "credit" in low or "quota" in low or "balance" in low:
            return f"اعتبار حساب سرویس‌دهنده تمام شده است (کد 429). {snippet}"
        return f"محدودیت تعداد درخواست (کد 429). چند لحظه صبر کنید و دوباره بزنید. {snippet}"
    if status == 400:
        return f"درخواست نامعتبر (کد 400) — معمولاً نام مدل اشتباه است یا طول متن بیش از حد مجاز. {snippet}"
    if status in (500, 502, 503, 504, 529):
        return f"سرویس {provider} موقتاً پاسخگو نیست (کد {status}). دوباره تلاش کنید. {snippet}"
    return f"خطای سرویس {provider} (کد {status}): {snippet}"


def _post(url, headers, payload, provider, timeout=240):
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.exceptions.SSLError as e:
        raise AIError(f"خطای امنیتی SSL در تماس با {provider}: {e}", 502)
    except requests.exceptions.ConnectTimeout:
        raise AIError(f"زمان اتصال به {provider} تمام شد؛ شبکه/فیلترینگ یا آدرس پایه را بررسی کنید.", 504)
    except requests.exceptions.ReadTimeout:
        raise AIError(f"{provider} بیش از حد طول کشید و پاسخ نداد. دوباره تلاش کنید یا مدل سریع‌تری انتخاب کنید.", 504)
    except requests.exceptions.ConnectionError as e:
        raise AIError(f"اتصال به {provider} برقرار نشد (شبکه یا DNS). جزئیات: {e}", 502)
    if r.status_code >= 400:
        raise AIError(_friendly_http_error(provider, r.status_code, r.text), 502)
    try:
        return r.json()
    except ValueError:
        raise AIError(f"پاسخ {provider} قابل خواندن نبود (JSON نامعتبر).", 502)


def _cfg(data=None):
    """کلید و مدل فقط از تنظیمات همین فایل (بالای کد) خوانده می‌شود — نه از مرورگر."""
    provider = (PROVIDER or "anthropic").strip().lower()
    if not API_KEY:
        provider = "demo"
    return provider, API_KEY, active_model(), active_base()


# ---------------------------------------------------------------- سرویس‌دهنده‌ها
def call_anthropic(system, messages, key, model, max_tokens):
    payload = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
    data = _post("https://api.anthropic.com/v1/messages",
                 {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                 payload, "Anthropic")
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    text = "".join(parts)
    if data.get("stop_reason") == "max_tokens":
        text += "\n<!--TRUNCATED-->"
    return text, data.get("usage", {})


def call_openai_compat(system, messages, key, model, max_tokens, base):
    msgs = [{"role": "system", "content": system}] + messages
    payload = {"model": model, "messages": msgs, "temperature": 0.4, "max_tokens": max_tokens}
    data = _post(f"{base}/chat/completions", {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                 payload, "OpenAI/سازگار")
    choice = (data.get("choices") or [{}])[0]
    text = (choice.get("message") or {}).get("content") or ""
    if choice.get("finish_reason") == "length":
        text += "\n<!--TRUNCATED-->"
    return text, data.get("usage", {})


def call_google(system, messages, key, model, max_tokens):
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
                for m in messages]
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    data = _post(url, {"Content-Type": "application/json"}, payload, "Google Gemini")
    cand = (data.get("candidates") or [{}])[0]
    parts = ((cand.get("content") or {}).get("parts") or [])
    text = "".join(p.get("text", "") for p in parts)
    if cand.get("finishReason") == "MAX_TOKENS":
        text += "\n<!--TRUNCATED-->"
    return text, data.get("usageMetadata", {})


def call_model(system, messages, provider, key, model, base, max_tokens=12000):
    if provider == "demo":
        raise AIError("کلید API تنظیم نشده است؛ از دکمهٔ «ساخت دمو» استفاده کنید یا در تنظیمات کلید را وارد کنید.", 400)
    if not key:
        raise AIError("کلید API خالی است. در بخش «تنظیمات هوش مصنوعی» کلید را وارد کنید.", 400)
    if provider == "anthropic":
        return call_anthropic(system, messages, key, model, max_tokens)
    if provider == "google":
        return call_google(system, messages, key, model, max_tokens)
    if provider in ("openai", "compatible"):
        return call_openai_compat(system, messages, key, model, max_tokens, base)
    raise AIError(f"سرویس‌دهندهٔ ناشناخته: {provider}", 400)


# ---------------------------------------------------------------- استخراج HTML
def extract_html(text: str) -> str:
    """HTML خالص را از پاسخ مدل بیرون می‌کشد (حذف بلوک کد و توضیحات)."""
    text = text.replace("<!--TRUNCATED-->", "").strip()
    m = re.search(r"```(?:html|HTML)?\s*(.*?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    i = text.lower().find("<!doctype")
    if i == -1:
        i = text.lower().find("<html")
    if i > 0:
        text = text[i:]
    j = text.lower().rfind("</html>")
    if j != -1:
        text = text[: j + 7]
    return text.strip()


def html_ok(html: str) -> bool:
    low = html.lower()
    return "<html" in low and "</html>" in low and len(html) > 400


def repair_html(html, provider, key, model, base, max_tokens):
    """اگر خروجی نیمه‌کاره بود، از مدل می‌خواهیم فقط کاملش کند."""
    msgs = [{"role": "user", "content":
             "This HTML document was cut off before it finished. Continue it and return ONLY the "
             "complete final HTML document from <!DOCTYPE html> to </html>, keeping everything "
             "already written, finishing all remaining sections and closing all tags.\n\n" + html}]
    text, _ = call_model(SYSTEM_PROMPT, msgs, provider, key, model, base, max_tokens)
    return extract_html(text)


# ---------------------------------------------------------------- demo
def demo_html(prompt: str) -> str:
    safe = prompt[:400] + ("..." if len(prompt) > 400 else "")
    safe = safe.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="UTF-8"><title>خروجی دمو</title>
<style>body{{font-family:Tahoma;background:#f4f5fb;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}}
.box{{background:#fff;border-radius:16px;box-shadow:0 10px 30px #0001;padding:36px;max-width:640px;text-align:center}}
h1{{color:#4646b8}}pre{{direction:ltr;text-align:left;background:#11142b;color:#d7dcff;padding:14px;border-radius:10px;font-size:11px;white-space:pre-wrap}}</style></head>
<body><div class="box"><h1>⚡ خروجی دمو</h1>
<p>این صفحه فقط نشان می‌دهد که پاسخ سرور درست به فرم برمی‌گردد.<br>
برای ساخت سایت واقعی، در «تنظیمات هوش مصنوعی» کلید API را وارد کنید.</p>
<pre>{safe}</pre></div></body></html>"""


def save_site(html: str, name: str = "site") -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF\-]", "", (name or "site").replace(" ", "-")) or "site"
    fname = f"{slug}-{stamp}.html"
    i = 2
    while (GEN_DIR / fname).exists():       # جلوگیری از بازنویسی نسخهٔ قبلی
        fname = f"{slug}-{stamp}-{i}.html"
        i += 1
    (GEN_DIR / fname).write_text(html, encoding="utf-8")
    return fname


# ---------------------------------------------------------------- مسیرها
@app.route("/api/health")
def health():
    return jsonify({
        "ok": True,
        "configured": bool(API_KEY),
        "provider": PROVIDER,
        "model": active_model(),
        "base": active_base(),
        "models": DEFAULT_MODELS,
        "any_server_key": bool(API_KEY),
    })


@app.route("/api/test", methods=["POST"])
def test_key():
    data = request.get_json(silent=True) or {}
    provider, key, model, base = _cfg(data)
    if provider == "demo":
        return jsonify({"ok": False, "error": "کلیدی تنظیم نشده است."}), 400
    t0 = time.time()
    try:
        text, _ = call_model("You are a test. Reply with the single word: OK",
                             [{"role": "user", "content": "Reply with: OK"}],
                             provider, key, model, base, max_tokens=64)
        return jsonify({"ok": True, "model": model, "reply": text.strip()[:60],
                        "seconds": round(time.time() - t0, 1)})
    except AIError as e:
        return jsonify({"ok": False, "error": str(e)}), e.status
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"خطای غیرمنتظره: {e}"}), 500


@app.route("/api/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"ok": False, "error": "پرامپت خالی است."}), 400
    provider, key, model, base = _cfg(data)
    max_tokens = MAX_TOKENS
    site_name = (data.get("siteName") or "site").strip()
    t0 = time.time()
    try:
        if provider == "demo":
            return jsonify({"ok": True, "html": demo_html(prompt), "model": "demo",
                            "seconds": round(time.time() - t0, 1)})
        text, usage = call_model(SYSTEM_PROMPT, [{"role": "user", "content": prompt}],
                                 provider, key, model, base, max_tokens)
        html = extract_html(text)
        repaired = False
        if not html_ok(html):
            html = repair_html(html or text, provider, key, model, base, max_tokens)
            repaired = True
        if not html_ok(html):
            return jsonify({"ok": False, "error": "مدل خروجی HTML کاملی برنگرداند. یک بار دیگر تلاش کنید یا مدل قوی‌تری انتخاب کنید."}), 502
        fname = save_site(html, site_name)
        return jsonify({"ok": True, "html": html, "model": f"{provider}:{model}", "usage": usage,
                        "file": fname, "repaired": repaired, "seconds": round(time.time() - t0, 1)})
    except AIError as e:
        return jsonify({"ok": False, "error": str(e)}), e.status
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        return jsonify({"ok": False, "error": f"خطای داخلی سرور: {e}"}), 500


@app.route("/api/refine", methods=["POST"])
def refine():
    data = request.get_json(silent=True) or {}
    html = (data.get("html") or "").strip()
    instruction = (data.get("instruction") or "").strip()
    if not html or not instruction:
        return jsonify({"ok": False, "error": "فایل فعلی و متن تغییر خواسته‌شده لازم است."}), 400
    provider, key, model, base = _cfg(data)
    max_tokens = MAX_TOKENS
    t0 = time.time()
    try:
        if provider == "demo":
            return jsonify({"ok": False, "error": "برای اصلاح سایت باید کلید API وارد کرده باشید."}), 400
        msgs = [{"role": "user", "content":
                 "Here is the current website HTML:\n\n" + html +
                 "\n\nApply this change requested by the site owner and return ONLY the complete "
                 "updated HTML document (from <!DOCTYPE html> to </html>), keeping everything else "
                 "intact:\n\n" + instruction}]
        text, usage = call_model(SYSTEM_PROMPT, msgs, provider, key, model, base, max_tokens)
        new_html = extract_html(text)
        if not html_ok(new_html):
            new_html = repair_html(new_html or text, provider, key, model, base, max_tokens)
        if not html_ok(new_html):
            return jsonify({"ok": False, "error": "خروجی اصلاح‌شده کامل نبود؛ دوباره تلاش کنید."}), 502
        fname = save_site(new_html, data.get("siteName") or "site")
        return jsonify({"ok": True, "html": new_html, "model": f"{provider}:{model}", "usage": usage,
                        "file": fname, "seconds": round(time.time() - t0, 1)})
    except AIError as e:
        return jsonify({"ok": False, "error": str(e)}), e.status
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        return jsonify({"ok": False, "error": f"خطای داخلی سرور: {e}"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"✅ سایت‌ساز هوشمند: http://localhost:{port}")
    if API_KEY:
        print(f"   سرویس: {PROVIDER} | مدل: {active_model()}")
    else:
        print("   ⚠ کلید API تنظیم نشده — برنامه در حالت دمو اجرا می‌شود.")
        print("     کلید را در server.py داخل API_KEY (بالای فایل) قرار دهید.")
    app.run(host="0.0.0.0", port=port, threaded=True)
