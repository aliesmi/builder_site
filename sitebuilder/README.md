# 🌐 سایت‌ساز هوشمند — راهنمای راه‌اندازی

دو فایل اجرایی داریم:
- `server.py` ← **کلید API اینجا گذاشته می‌شود** (تنها جای کلید)
- `index.html` ← فرم ویزارد (هیچ کلیدی داخلش نیست)

---

## ۱) گذاشتن کلید API — خط مشخص در `server.py`

فایل `server.py` را باز کنید. در **بالای فایل، خط‌های ۴۸ تا ۵۲** این بلوک هست:

```python
# خط ۴۸  ← کلید را اینجا بگذارید
API_KEY = ""                     # مثال: API_KEY = "sk-ant-api03-xxxxxxxx"

# خط ۴۹  ← سرویس‌دهنده
PROVIDER = "anthropic"           # "anthropic" | "openai" | "google" | "compatible"

# خط ۵۰  ← نام مدل (خالی = مدل پیش‌فرض)
MODEL = ""                       # مثال: "claude-sonnet-4-5" یا "gpt-4o"

# خط ۵۱  ← آدرس پایه (فقط برای PROVIDER="compatible")
BASE_URL = ""                    # مثال: "https://openrouter.ai/api/v1"

# خط ۵۲  ← حداکثر طول خروجی
MAX_TOKENS = 12000
```

### نمونه‌های آماده (فقط یکی را انتخاب کنید)

**کلود (Anthropic):**
```python
API_KEY = "sk-ant-api03-...."
PROVIDER = "anthropic"
MODEL = "claude-sonnet-4-5"
```

**OpenAI:**
```python
API_KEY = "sk-proj-...."
PROVIDER = "openai"
MODEL = "gpt-4o"
```

**جمینای (Google):**
```python
API_KEY = "AIza...."
PROVIDER = "google"
MODEL = "gemini-2.5-pro"
```

**آوال‌ای / گپ‌جی‌پی‌تی / OpenRouter / DeepSeek / Groq (سازگار با OpenAI):**
```python
API_KEY = "..."
PROVIDER = "compatible"
MODEL = "gpt-4o"                      # نام مدل همان سرویس
BASE_URL = "https://api.avalai.ir/v1" # یا آدرس سرویس خودتان
```
آدرس‌های پایه:
`https://api.avalai.ir/v1` · `https://api.gapgpt.app/v1` ·
`https://openrouter.ai/api/v1` · `https://api.deepseek.com/v1` ·
`https://api.groq.com/openai/v1` · `http://localhost:11434/v1`

> نکته: کلید فقط داخل `server.py` است و **هرگز به مرورگر فرستاده نمی‌شود**؛ یعنی بازدیدکنندهٔ سایت
> شما نمی‌تواند کلیدتان را ببیند یا مصرف کند.
>
> راه جایگزین (برای سرور امن‌تر): به‌جای نوشتن در کد، در متغیر محیطی بگذارید:
> `export AI_API_KEY="sk-..."` — این مقدار بر خط ۴۸ اولویت دارد.

## ۲) اجرای محلی (تست روی کامپیوتر خودتان)

```bash
cd sitebuilder
pip install -r requirements.txt
python3 server.py
```
سپس در مرورگر: **http://localhost:8000**

در مرحلهٔ ۵، یک نوار وضعیت می‌بینید:
- سبز: «✓ سرور آماده است — سرویس: … مدل: …» → همه‌چیز درست است
- قرمز: «کلید API روی سرور تنظیم نشده» → خط ۴۸ را پر نکرده‌اید یا سرور را دوباره اجرا نکرده‌اید

## ۳) قرار دادن روی هاست (که از هر جایی در دسترس باشد)

فقط **سه فایل** لازم است: `index.html`، `server.py`، `requirements.txt`

### گزینهٔ الف — Render (ساده‌ترین، پلن رایگان)
1. فایل‌ها را در یک ریپازیتوری GitHub بگذارید
2. در render.com → **New → Web Service** → ریپو را وصل کنید
3. تنظیمات:
   - Runtime: **Python 3**
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn -w 2 -k gthread --timeout 300 -b 0.0.0.0:$PORT server:app`
4. در بخش **Environment** یک متغیر بسازید: `AI_API_KEY` = کلید شما
   (این روش امن‌تر از نوشتن کلید در فایل است)
5. Deploy → همان آدرس `https://your-app.onrender.com` سایت شماست

### گزینهٔ ب — Railway / Fly.io / Koyeb
همان سه فایل + همان Start Command بالا. متغیر محیطی `AI_API_KEY` را در پنل تعریف کنید.

### گزینهٔ ج — سرور شخصی (VPS)
```bash
sudo apt install python3-pip -y
pip install -r requirements.txt
export AI_API_KEY="sk-..."
gunicorn -w 2 -k gthread --timeout 300 -b 0.0.0.0:8000 server:app
```
برای دامنه و HTTPS، nginx را جلوی آن بگذارید (نمونهٔ کانفیگ در پایین).

```nginx
server {
    listen 80;
    server_name example.com;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_read_timeout 300s;
        proxy_set_header Host $host;
    }
}
```

### ⚠️ چه بستری مناسب **نیست**
- **Vercel / Netlify Functions** برای این کار مناسب نیست: ساخت یک سایت ۳۰ تا ۹۰ ثانیه طول می‌کشد
  و این سرویس‌ها درخواست طولانی را قطع می‌کنند (سقف ۱۰ تا ۶۰ ثانیه).
- **هاست داخل ایران**: سرور باید به `api.anthropic.com` / `api.openai.com` دسترسی داشته باشد.
  اگر سرور داخل ایران است، یا از سرویس واسط ایرانی (avalai/gapgpt با `PROVIDER="compatible"`)
  استفاده کنید یا سرور را خارج از ایران بگذارید. در حالت دوم، کاربر ایرانی فقط با سایت خودِ شما
  کار می‌کند و فیلترینگ مزاحمش نمی‌شود.

## ۴) چک‌لیست بعد از استقرار

| تست | انتظار |
|---|---|
| باز کردن آدرس سایت | فرم ۵ مرحله‌ای بیاید |
| مرحلهٔ ۵ | نوار سبز «سرور آماده است» |
| زدن «🚀 ساخت سایت با هوش مصنوعی» | پیش‌نمایش سایت + دکمهٔ دانلود `.html` |
| پنل «چیزی را تغییر بدهم؟» | سایت با تغییر برمی‌گردد |

## ۵) عیب‌یابی سریع

| پیام | راه‌حل |
|---|---|
| «کلید API پذیرفته نشد (۴۰۱)» | کلید ناقص است یا مال سرویس دیگری؛ `PROVIDER` را با نوع کلید هماهنگ کنید |
| «اعتبار حساب تمام شده (۴۲۹)» | شارژ حساب سرویس‌دهنده |
| «مدل یا آدرس پیدا نشد (۴۰۴)» | `MODEL` یا `BASE_URL` غلط است |
| «اتصال برقرار نشد» | سرور به اینترنت/API دسترسی ندارد (فیلترینگ، DNS، فایروال) |
| «خروجی HTML کاملی برنگرداند» | مدل ضعیف است؛ `MODEL` قوی‌تر یا `MAX_TOKENS` بیشتر |
| صفحه باز می‌شود ولی دکمه‌ها کاری نمی‌کنند | فایل را مستقیم باز کرده‌اید؛ باید از آدرس سرور باز شود |

## ۶) ساختار پروژه

```
sitebuilder/
├── server.py          ← کلید API در خط ۴۸ + سرور Flask
├── index.html         ← فرم ویزارد، پیش‌نمایش، پنل اصلاح
├── requirements.txt   ← flask, requests, gunicorn
├── generated/         ← هر سایت ساخته‌شده خودکار اینجا ذخیره می‌شود
└── README.md
```
