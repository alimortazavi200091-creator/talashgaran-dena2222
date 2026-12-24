# ==========================================
# دنا - قدم ۲۳: رفع خطاهای احتمالی
# ==========================================
# اگر سیستم کار نکرد، اول این را بخوان.
# ==========================================

## 🔍 مرحله اول: اطلاعات را جمع کن

قبل از هر کاری، این ۳ دستور را اجرا کن و خروجی‌شان را ذخیره کن:

```bash
python dena_test_final.py > test_output.txt 2>&1
cat test_report.json
tail -100 log_account1.txt
sudo systemctl status dena
```

---

## 📋 خطاهای رایج و راه‌حل

### ❌ خطا ۱: `ModuleNotFoundError: No module named 'binance'`

**علت:** کتابخانه نصب نیست یا venv فعال نیست.

**راه‌حل:**
```bash
source venv/bin/activate
pip install -r requirements.txt
```

اگر venv نداری:
```bash
cd ~/dena
python3 -m venv venv
source venv/bin/activate
pip install python-binance flask scikit-learn numpy python-dotenv
```

---

### ❌ خطا ۲: `Invalid API-key, IP, or permissions`

**علت:** کلیدها اشتباه یا منقضی.

**راه‌حل:**
1. `cat .env` را بزن — ببین کلیدها درست هستند
2. برو به **testnet.binance.vision** → کلید جدید بگیر
3. `.env` را آپدیت کن:
   ```
   BINANCE_TESTNET_API_KEY=کلید_جدید
   BINANCE_TESTNET_API_SECRET=سکرت_جدید
   ```
4. `chmod 600 .env`
5. ریستارت: `sudo systemctl restart dena`

---

### ❌ خطا ۳: `ConnectionError: HTTPSConnectionPool`

**علت:** اینترنت سرور به Binance وصل نمی‌شود.

**راه‌حل:**
```bash
# تست اتصال
curl -I https://testnet.binance.vision

# اگر کار نکرد
sudo apt install -y ca-certificates
sudo update-ca-certificates

# تست DNS
nslookup testnet.binance.vision
```

اگر سرور ایران است → Binance مسدود است. باید از VPN استفاده کنی (پایین‌تر توضیح داده شده).

---

### ❌ خطا ۴: `ModuleNotFoundError: No module named 'sklearn'`

**علت:** scikit-learn نصب نیست.

**راه‌حل:**
```bash
source venv/bin/activate
pip install scikit-learn
```

---

### ❌ خطا ۵: `systemctl status dena` → `failed`

**علت:** سرویس کرش کرده.

**راه‌حل:**
```bash
# لاگ را ببین
cat /home/ubuntu/dena/systemd.log

# یا
journalctl -u dena -n 50
```

خطا را پیدا کن. معمولاً یکی از این‌هاست:
- کلید API غلط
- فایل `.env` نیست
- پایتون venv اشتباه

---

### ❌ خطا ۶: پنل روی `http://localhost:5000` باز نمی‌شود

**علت:** SSH Tunnel برقرار نیست یا سرویس بالا نیست.

**راه‌حل:**
1. بررسی سرویس:
   ```bash
   sudo systemctl status dena
   ```
2. SSH Tunnel را دوباره باز کن:
   ```bash
   ssh -i ~/Downloads/ssh-key-*.key -L 5000:localhost:5000 ubuntu@140.238.x.x -N
   ```
3. مطمئن شو `-N` در آخر دستور است (یعنی فقط تونل، بدون اجرای دستور)
4. در مرورگر: **http://localhost:5000** (نه IP سرور)

---

### ❌ خطا ۷: `dena_model.pkl not found`

**علت:** مدل ML آموزش داده نشده.

**راه‌حل:**
```bash
cd ~/dena
source venv/bin/activate
python dena_train_ml.py
```

اگر خطا داد، احتمالاً داده کافی نیست. `DAYS_BACK = 180` را زیاد کن.

---

### ❌ خطا ۸: معامله‌ای باز نمی‌شود

**علت‌های احتمالی:**

**الف) سرمایه کم است:**
```bash
# در پنل ببین "سرمایه" چقدر است
# اگر < 15 USDT → خیلی کم است
```

**راه‌حل:** سرمایه Testnet را زیاد کن (از Binance Testnet پورتال).

**ب) سیگنال تولید نمی‌شود:**
```bash
# لاگ تحلیل‌گر را ببین
tail -30 log_account1.txt | grep "امتیاز"
```
اگر هیچ سیگنالی نیست → بازار آرام است. صبر کن.

**ج) امتیاز سیگنال‌ها کم است:**
```bash
cat signals_account1.json
```
اگر امتیاز < 60 → `MIN_SCORE` را در کد کم کن (مثلاً 50).

---

### ❌ خطا ۹: `SSL: CERTIFICATE_VERIFY_FAILED`

**علت:** مشکل گواهی SSL.

**راه‌حل:**
```bash
sudo apt install -y ca-certificates
sudo update-ca-certificates
pip install --upgrade certifi
```

---

### ❌ خطا ۱۰: معامله باز می‌شود ولی SL/TP ثبت نمی‌شود

**علت:** `create_oco_order` در Testnet گاهی خطا می‌دهد.

**راه‌حل:** این مشکل رایج است. سیستم به‌صورت نرم‌افزاری SL/TP را پایش می‌کند (fallback). در لاگ می‌بینی:
```
⚠️ OCO ثبت نشد — پایش نرم‌افزاری
```

نگران نباش، `manage()` همچنان SL/TP را چک می‌کند.

---

### ❌ خطا ۱۱: سرور قطع می‌شود / ریستارت می‌شود

**علت:** Oracle Cloud Free Tier بعد از مدتی بی‌کاری می‌خوابد (Idle).

**راه‌حل:**

1. **Instance را روشن نگه دار:**
   - Oracle Console → Instance → **More Actions** → **Start**

2. **جلوگیری از خواب:**
   ```bash
   # هر ۵ دقیقه یک درخواست HTTP بزن
   crontab -e
   ```
   این خط را اضافه کن:
   ```
   */5 * * * * curl -s http://localhost:5000/api/s > /dev/null
   ```

3. **یا** در تنظیمات Oracle → **Always Free** → Instance → **Automatic reboot** را فعال کن.

---

### ❌ خطا ۱۲: VPN برای Binance (اگر سرور ایران است)

**علت:** Binance ایران را مسدود کرده.

**راه‌حل ۱ — بهترین گزینه:** سرور را از منطقه‌ای بگیر که Binance مسدود نیست (Frankfurt، Amsterdam، Singapore).

**راه‌حل ۲ — اگر سرور ایران است:**
```bash
# نصب WireGuard یا OpenVPN
# یا استفاده از یک SOCKS5 proxy
export HTTPS_PROXY=socks5://user:pass@proxy-ip:port
```

⚠️ **توصیه:** بهتر است سرور در آلمان/هلند/سنگاپور باشد تا این مشکل پیش نیاید.

---

## 🧪 تست‌های مرحله‌ای

اگر خطا رفع نشد، این‌ها را به ترتیب اجرا کن:

### تست ۱: اتصال به Binance
```bash
python -c "
from binance.client import Client
c = Client('KEY', 'SECRET', testnet=True)
print(c.get_system_status())
"
```

### تست ۲: دریافت قیمت
```bash
python -c "
from binance.client import Client
c = Client('KEY', 'SECRET', testnet=True)
print(c.get_symbol_ticker(symbol='BTCUSDT'))
"
```

### تست ۳: خواندن سیگنال‌ها
```bash
python -c "
import json
d = json.load(open('signals_account1.json'))
print('تعداد سیگنال:', len(d.get('signals', [])))
print(d['signals'][-1] if d.get('signals') else 'خالی')
"
```

### تست ۴: بررسی state
```bash
python -c "
import json
d = json.load(open('state_account1.json'))
print('باز:', len(d.get('trades', [])))
print('تاریخچه:', len(d.get('history', [])))
print('P&L:', sum(d.get('daily_pnl', {}).values()))
"
```

---

## 🔄 ریستارت کامل سیستم

اگر همه چیز خراب شد:

```bash
# ۱) توقف سرویس‌ها
sudo systemctl stop dena dena-backup

# ۲) پاک کردن فایل‌های state (⚠️ همه معاملات پاک می‌شوند!)
rm -f state_account1.json signals_account1.json

# ۳) پاک کردن STOP اگر بود
rm -f STOP

# ۴) شروع مجدد
sudo systemctl start dena dena-backup

# ۵) مشاهده لاگ
tail -f log_account1.txt
```

---

## 📊 بررسی سلامت سیستم

هر روز این‌ها را چک کن:

```bash
# ۱) سرویس‌ها فعال؟
sudo systemctl status dena dena-backup

# ۲) لاگ خطا دارد؟
grep "❌\|⚠️" log_account1.txt | tail -20

# ۳) state معتبر است؟
python -c "import json; json.load(open('state_account1.json')); print('OK')"

# ۴) بکاپ گرفته شده؟
python dena_backup.py list

# ۵) به‌روزرسانی خودکار؟
curl http://localhost:5000/api/s 2>/dev/null || echo "پنل فعال نیست"
```

---

## 📁 ساختار فایل‌های مهم

```
~/dena/
├── dena_final_v4.py         # سیستم اصلی
├── dena_train_ml.py         # آموزش ML
├── dena_backup.py           # بکاپ
├── dena_model.pkl           # مدل آموزش‌دیده
├── .env                     # کلیدها (محافظت شده)
├── state_account1.json      # وضعیت معاملات
├── signals_account1.json    # سیگنال‌های فعال
├── log_account1.txt         # لاگ اصلی
├── backup_log.txt           # لاگ بکاپ
├── systemd.log              # لاگ سرویس
├── backups/                 # پوشه بکاپ‌ها
│   └── 20261224_143000/    # هر بکاپ
└── venv/                    # محیط پایتون
```

---

## 🆘 اگر هیچ‌کدام کار نکرد

این اطلاعات را جمع کن و برایم بفرست:

```bash
# ۱) خروجی تست کامل
python dena_test_final.py

# ۲) ۵۰ خط آخر لاگ
tail -50 log_account1.txt

# ۳) وضعیت سرویس
sudo systemctl status dena

# ۴) خطاهای systemd
journalctl -u dena -n 30 --no-pager

# ۵) نسخه پایتون
python --version

# ۶) لیست فایل‌ها
ls -la ~/dena/
```

---

## ✅ پیشنهاد پیشگیرانه

برای جلوگیری از مشکلات:

1. **روزانه چک کن:**
   ```bash
   crontab -e
   ```
   اضافه کن:
   ```
   0 9 * * * cd ~/dena && source venv/bin/activate && python dena_test_final.py > test_$(date +\%Y\%m\%d).txt 2>&1
   ```

2. **هشدار تلگرام برای خطاها** (اختیاری — قدم ۲۴)

3. **بکاپ منظم** — هر ۶ ساعت (خودکار فعال است)

4. **مانیتور کردن لاگ** — روزی یک بار نگاه کن

---

## ⚠️ نکته مهم درباره Testnet

Binance Testnet گاهی خودش قطع می‌شود یا ریست می‌شود. اگر یک روز دیدی:

- API خطا می‌دهد
- قیمت‌ها عجیب است
- معاملات ثبت نمی‌شود

احتمالاً خود Testnet مشکل دارد. صبر کن ۱ ساعت، دوباره امتحان کن.

**اگر روی Testnet کار می‌کرد ولی روی Real کار نکرد، مشکل در کد نیست — مشکل در API Real است (KYC، محدودیت، کلیدها).**

---

✅ **پایان راهنمای رفع خطا**

اگر خطای خاصی داشتی، دقیقاً متن خطا را بفرست تا کمکت کنم.
