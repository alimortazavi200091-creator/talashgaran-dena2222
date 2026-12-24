# ==========================================
# دنا - قدم ۹: استقرار ۲۴ ساعته روی VPS رایگان
# ==========================================

# 📘 توضیحات تکمیلی (قابل کپی همراه کد)
# ==========================================
#
# 🎯 هدف:
#     اجرای ۲۴ ساعته سیستم دنا روی سرور ابری رایگان،
#     بدون نیاز به روشن ماندن کامپیوتر یا گوشی تو.
#
# 🔑 چرا VPS؟
#     - Codespaces بعد از ۳۰ دقیقه بی‌کاری خاموش می‌شود
#     - کامپیوتر شخصی همیشه روشن نیست
#     - VPS رایگان Oracle Cloud همیشه روشن است
#
# ⚙️ چه چیزی می‌سازیم:
#     1) سرور Ubuntu رایگان (Oracle Cloud Free Tier)
#     2) systemd service → سیستم خودکار با ریستارت سرور بالا می‌آید
#     3) امنیت: پنل فقط از طریق SSH Tunnel قابل دسترسی است
#     4) بکاپ خودکار از state
#
# ⚠️ هشدارها:
#     - هرگز پورت 5000 را مستقیم روی اینترنت باز نکن
#     - فقط با SSH Tunnel به پنل وصل شو (پایین‌تر توضیح داده شده)
#     - کلیدهای API را در متغیر محیطی بگذار، نه در کد
#
# 🔗 ارتباط با قدم بعدی:
#     قدم ۱۰ = بک‌تست پیشرفته + بهینه‌سازی پارامترها
# ==========================================


## مرحله ۱: گرفتن سرور رایگان Oracle Cloud

1. برو به: https://www.oracle.com/cloud/free/
2. Sign Up → با ایمیل ثبت‌نام کن (کارت اعتباری برای تأیید هویت می‌خواهد، ولی شارژ نمی‌شود)
3. بعد از ورود → Menu → Compute → Instances → **Create Instance**
4. تنظیمات:
   - Name: `dena-server`
   - Image: **Ubuntu 22.04**
   - Shape: **VM.Standard.A1.Flex** (ARM، رایگان) → 1 OCPU, 6 GB RAM
     یا اگر نبود: **VM.Standard.E2.1.Micro** (AMD، رایگان)
   - SSH Keys: **Generate a key pair** → دانلود کلید خصوصی
   - Create
5. ۲ دقیقه صبر کن → IP عمومی سرور را یادداشت کن (مثلاً `140.238.x.x`)


## مرحله ۲: اتصال به سرور از ترمینال

در Codespaces یا ترمینال کامپیوترت:

```bash
# مجوز فایل کلید
chmod 600 ~/Downloads/ssh-key-*.key

# اتصال (IP خودت را جایگزین کن)
ssh -i ~/Downloads/ssh-key-*.key ubuntu@140.238.x.x
```

بعد از ورود، این را اجرا کن:

```bash
# آپدیت سیستم
sudo apt update && sudo apt upgrade -y

# نصب پایتون و ابزارها
sudo apt install -y python3-pip python3-venv git

# ساخت پوشه پروژه
mkdir ~/dena && cd ~/dena
```


## مرحله ۳: آپلود کد به سرور

دو راه داری:

### راه A: از گیت‌هاب (توصیه می‌شود)

```bash
# روی سرور
cd ~/dena
git clone https://github.com/USERNAME/dena-trader.git .
# USERNAME = نام کاربری گیت‌هاب خودت
```

### راه B: از کامپیوتر خودت با scp

```bash
# روی کامپیوتر خودت (نه سرور)
scp -i ~/Downloads/ssh-key-*.key dena_step8_vps.py ubuntu@140.238.x.x:~/dena/
```


## مرحله ۴: نصب کتابخانه‌ها

```bash
# روی سرور
cd ~/dena
python3 -m venv venv
source venv/bin/activate
pip install python-binance flask
```


## مرحله ۵: تنظیم کلیدها به‌صورت امن (فایل .env)

```bash
# روی سرور
nano ~/dena/.env
```

این را داخلش بگذار (کلیدهای خودت):

```
BINANCE_TESTNET_API_KEY=کلید_خودت
BINANCE_TESTNET_API_SECRET=سکرت_خودت
TELEGRAM_TOKEN=
TELEGRAM_CHAT_ID=
```

ذخیره: `Ctrl+O` → `Enter` → `Ctrl+X`

محافظت:

```bash
chmod 600 ~/dena/.env
```


## مرحله ۶: اصلاح کد برای خواندن از .env

فایل `dena_step8_vps.py` را روی سرور باز کن:

```bash
nano ~/dena/dena_step8_vps.py
```

خط‌های ۱۲-۱۳ را تغییر بده. به‌جای:

```python
API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"
```

این را بگذار:

```python
from dotenv import load_dotenv
load_dotenv()
API_KEY = os.getenv("BINANCE_TESTNET_API_KEY", "")
API_SECRET = os.getenv("BINANCE_TESTNET_API_SECRET", "")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
```

و نصب کن:

```bash
pip install python-dotenv
```


## مرحله ۷: تست اولیه

```bash
cd ~/dena
source venv/bin/activate
python dena_step8_vps.py
```

باید ببینی:
```
🌐 پنل: http://IP-سرور:5000
```

با `Ctrl+C` متوقفش کن. اگر کار کرد → برو مرحله ۸.


## مرحله ۸: ساخت systemd service (اجرای خودکار)

فایل سرویس بساز:

```bash
sudo nano /etc/systemd/system/dena.service
```

این را داخلش بگذار:

```ini
[Unit]
Description=Dena Trading Bot
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/dena
Environment="PATH=/home/ubuntu/dena/venv/bin"
ExecStart=/home/ubuntu/dena/venv/bin/python /home/ubuntu/dena/dena_step8_vps.py
Restart=always
RestartSec=10
StandardOutput=append:/home/ubuntu/dena/systemd.log
StandardError=append:/home/ubuntu/dena/systemd.log

[Install]
WantedBy=multi-user.target
```

ذخیره: `Ctrl+O` → `Enter` → `Ctrl+X`

فعال‌سازی:

```bash
sudo systemctl daemon-reload
sudo systemctl enable dena
sudo systemctl start dena

# بررسی وضعیت
sudo systemctl status dena
```

باید ببینی: `● dena.service - Dena Trading Bot` و `active (running)`

دستورهای مدیریت:

```bash
sudo systemctl stop dena       # توقف
sudo systemctl start dena      # شروع
sudo systemctl restart dena    # ریستارت
sudo systemctl status dena     # وضعیت
```

مشاهده لاگ زنده:

```bash
tail -f ~/dena/dena_log.txt
```


## مرحله ۹: دسترسی امن به پنل از گوشی (SSH Tunnel)

⚠️ پورت 5000 را روی اینترنت باز نکن! به‌جای آن، از تونل SSH استفاده کن.

### از کامپیوتر:

```bash
ssh -i ~/Downloads/ssh-key-*.key -L 5000:localhost:5000 ubuntu@140.238.x.x -N
```

سپس در مرورگر کامپیوتر برو به:

```
http://localhost:5000
```

### از گوشی (اندروید/iOS):

1. یک اپ SSH Tunnel نصب کن (مثلاً **Termius** رایگان)
2. کلید SSH را import کن
3. Connection جدید:
   - Host: `140.238.x.x`
   - Port: `22`
   - User: `ubuntu`
   - Local Port Forwarding: `5000 → localhost:5000`
4. Connect
5. در مرورگر گوشی برو به: `http://localhost:5000`


## مرحله ۱۰: بکاپ خودکار روزانه از state

Crontab باز کن:

```bash
crontab -e
```

این خط را اضافه کن:

```bash
0 3 * * * cp /home/ubuntu/dena/dena_state.json /home/ubuntu/dena/backup_$(date +\%Y\%m\%d).json
```

هر روز ساعت ۳ بامداد یک کپی از state می‌گیرد.


## مرحله ۱۱: چک‌لیست نهایی

- [ ] سرور Oracle Cloud ساخته شد
- [ ] SSH وصل شد
- [ ] پایتون و کتابخانه‌ها نصب شد
- [ ] .env ساخته و محافظت شد (`chmod 600`)
- [ ] کد با `python` تست شد
- [ ] systemd service فعال شد (`active (running)`)
- [ ] پنل از طریق SSH Tunnel باز می‌شود
- [ ] لاگ‌ها در `dena_log.txt` نوشته می‌شوند
- [ ] بکاپ روزانه از state فعال است


## 🛠 رفع خطاهای رایج

| خطا | راه‌حل |
|-----|--------|
| `Connection refused` روی SSH | IP یا کلید اشتباه؛ Security Group اوراکل را چک کن (پورت 22 باز باشد) |
| `systemctl status` → `failed` | `cat ~/dena/systemd.log` را ببین |
| پنل باز نمی‌شود | SSH Tunnel را چک کن، مطمئن شو `-L 5000:localhost:5000` درست است |
| `ModuleNotFoundError` | `source venv/bin/activate` را فراموش کردی |
| کلیدها کار نمی‌کنند | فایل `.env` را چک کن، `cat .env` |

---

✅ **بعد از کامل شدن این چک‌لیست، سیستم ۲۴ ساعته روی سرور اجرا می‌شود.**

🔗 **قدم بعدی (۱۰):** بهینه‌سازی استراتژی با بک‌تست پیشرفته — پارامترها را
روی داده واقعی تنظیم می‌کنیم تا وین‌ریت بالا برود.
