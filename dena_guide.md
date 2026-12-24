# 🤖 دنا - سیستم معاملاتی خودکار

## 📋 فهرست فایل‌ها

| فایل | کار |
|------|-----|
| `dena_trader_ai.py` | **ربات اصلی** (تحلیل‌گر + معامله‌گر + پنل) |
| `dena_train_ml.py` | آموزش مدل هوش مصنوعی |
| `dena_backup.py` | بکاپ خودکار هر ۶ ساعت |
| `dena_telegram.py` | هشدار تلگرام (اختیاری) |
| `dena_launcher.py` | اجرای همه با یک دستور |
| `dena_status.py` | مشاهده وضعیت در خط فرمان |
| `dena_report.py` | گزارش روزانه عملکرد |
| `dena_install.py` | نصب و راه‌اندازی خودکار |
| `dena_test_final.py` | تست کامل قبل از شروع |
| `requirements.txt` | لیست کتابخانه‌ها |
| `.env` | کلیدهای API (مخفی) |

---

## 🚀 راه‌اندازی سریع (۵ قدم)

### قدم ۱: نصب کتابخانه‌ها
```bash
pip install -r requirements.txt
```

### قدم ۲: گرفتن کلید API از Testnet
برو به **testnet.binance.vision**
- Login with GitHub
- **Generate HMAC_SHA256 Key**
- کلید و سکرت را کپی کن

### قدم ۳: گذاشتن کلیدها
در `dena_trader_ai.py` خطوط `api_key` و `api_secret` را جایگزین کن.

### قدم ۴: آموزش مدل ML
```bash
python dena_train_ml.py
```

### قدم ۵: اجرا
```bash
python dena_trader_ai.py
```

→ مرورگر: **http://localhost:5000** → دکمه **▶️ شروع**

---

## 🎯 امکانات سیستم

### تحلیل‌گر
- ۱۵+ اندیکاتور (RSI، MACD، MA، Bollinger، ATR، Stochastic)
- ۴ الگوی کندلی
- امتیازدهی ۰-۱۰۰
- هوش مصنوعی ML (RandomForest)

### معامله‌گر
- قانون قطعی **۱٪ ریسک**
- SL و TP خودکار
- **قانون ۵ ساعت** (بستن خودکار)
- سقف زیان روزانه (۳٪)
- جلوگیری از سفارش تکراری
- چند حساب مستقل همزمان

### پنل وب
- شروع/توقف/اضطراری با دکمه
- سرمایه و P&L به **تومان**
- سرمایه اولیه: **۱ میلیون تومان**
- نمایش زنده معاملات باز

### مدیریت
- بکاپ خودکار هر ۶ ساعت
- Kill Switch (دکمه + فایل STOP)
- هشدار تلگرام
- گزارش روزانه

---

## 📂 فایل‌های تولیدی

بعد از اجرا این فایل‌ها ساخته می‌شوند:

| فایل | محتوا |
|------|-------|
| `state_account1.json` | معاملات باز و تاریخچه |
| `signals_account1.json` | سیگنال‌های فعال |
| `log_account1.txt` | لاگ کامل فعالیت |
| `dena_model.pkl` | مدل ML آموزش‌دیده |
| `backups/` | بکاپ‌ها |
| `report_YYYYMMDD.txt` | گزارش‌های روزانه |

---

## 🎮 دستورهای مفید

```bash
# اجرای کامل سیستم
python dena_launcher.py

# اجرای ربات اصلی تنها
python dena_trader_ai.py

# مشاهده وضعیت لحظه‌ای
python dena_status.py

# گزارش روزانه
python dena_report.py

# بکاپ فوری
python dena_backup.py now

# لیست بکاپ‌ها
python dena_backup.py list

# بازیابی بکاپ
python dena_backup.py restore 20261224_143000

# توقف اضطراری
touch STOP

# ادامه بعد از توقف
rm STOP

# تست کامل
python dena_test_final.py
```

---

## ⚙️ تنظیمات مهم (در `dena_trader_ai.py`)

| متغیر | پیش‌فرض | توضیح |
|-------|---------|-------|
| `TIMEFRAME` | `"15m"` | تایم‌فریم تحلیل |
| `MIN_SCORE` | `60` | حداقل امتیاز سیگنال |
| `SL_PCT` | `0.02` | حد ضرر ۲٪ |
| `TP_PCT` | `0.04` | حد سود ۴٪ |
| `MAX_TRADE_HOURS` | `5` | سقف عمر معامله |
| `TOMAN_PER_USDT` | `60000` | نرخ تبدیل |
| `INITIAL_CAPITAL_TOMAN` | `1000000` | سرمایه اولیه |
| `risk_per_trade` | `0.01` | ریسک هر معامله |

---

## ⚠️ هشدارهای مهم

1. **اول Testnet، بعد Real** — حداقل ۱ هفته روی تست
2. **با سرمایه کم شروع کن** — نه کل پول
3. **هرگز کلید API را در گیت‌هاب نگه ندار**
4. **در Binance Real: Withdrawal را خاموش کن**
5. **قانون ۱٪ ریسک را تغییر نده** — خط قرمز
6. **هر روز لاگ‌ها را چک کن**
7. **بکاپ را جدی بگیر**
8. **اگر زیان‌ده شد، متوقف کن و بازبینی کن**

---

## 🆘 رفع خطا

اگر مشکلی پیش آمد:

```bash
# ۱) تست کامل
python dena_test_final.py

# ۲) لاگ خطاها
grep "❌\|⚠️" log_account1.txt | tail -20

# ۳) وضعیت
python dena_status.py
```

جزئیات بیشتر در فایل `dena_troubleshoot.md`

---

## 📞 پشتیبانی

اگر جایی گیر کردی، این‌ها را جمع کن و بفرست:

```bash
python dena_test_final.py > test.txt 2>&1
tail -50 log_account1.txt > log.txt
```

---

## 📜 مجوز

این پروژه برای استفاده شخصی ساخته شده.
مسئولیت هر معامله با کاربر است.

---

**موفق باشی! 🚀**
