# ==========================================
# دنا - قدم ۲۱: راهنمای نهایی استقرار
# ==========================================

# 📘 چک‌لیست کامل راه‌اندازی روی VPS
# این راهنما را مرحله به مرحله انجام بده.

---

## 📦 فایل‌های نهایی پروژه

این فایل‌ها را کنار هم در یک پوشه بگذار:

```
dena-project/
├── dena_final_v4.py        # سیستم اصلی (تحلیل‌گر + معامله‌گر + پنل)
├── dena_train_ml.py        # آموزش مدل ML
├── dena_backup.py          # بکاپ خودکار
├── dena_model.pkl          # (بعد از آموزش ساخته می‌شود)
├── requirements.txt
└── .env
```

---

## 📝 فایل requirements.txt

```
python-binance==1.0.19
flask==3.0.0
scikit-learn==1.3.2
numpy==1.26.2
python-dotenv==1.0.0
```

---

## 📝 فایل .env (کلیدها اینجا)

```
BINANCE_TESTNET_API_KEY=کلید_خودت
BINANCE_TESTNET_API_SECRET=سکرت_خودت
```

---

## 🔧 قدم ۱: آماده‌سازی کد برای خواندن از .env

در فایل `dena_final_v4.py` این خطوط را پیدا کن:

```python
ACCOUNTS = {
    "account1": {
        "api_key": "کلید_حساب_اول",
        "api_secret": "سکرت_حساب_اول",
```

و به این تغییر بده:

```python
import os
from dotenv import load_dotenv
load_dotenv()

ACCOUNTS = {
    "account1": {
        "api_key": os.getenv("BINANCE_TESTNET_API_KEY", ""),
        "api_secret": os.getenv("BINANCE_TESTNET_API_SECRET", ""),
```

و در `dena_train_ml.py` همین کار را برای `API_KEY` و `API_SECRET` انجام بده.

---

## 🖥️ قدم ۲: گرفتن سرور Oracle Cloud (رایگان)

1. برو به: **https://www.oracle.com/cloud/free/**
2. Sign Up (کارت اعتباری برای تأیید، ولی شارژ نمی‌شود)
3. Menu → Compute → Instances → **Create Instance**
4. تنظیمات:
   - **Name**: `dena-server`
   - **Image**: Ubuntu 22.04
   - **Shape**: `VM.Standard.A1.Flex` (ARM رایگان) → 1 OCPU, 6GB RAM
   - **SSH Keys**: Generate → کلید خصوصی را دانلود کن
   - **Create**
5. IP سرور را یادداشت کن (مثل `140.238.x.x`)

---

## 🔌 قدم ۳: اتصال به سرور

```bash
chmod 600 ~/Downloads/ssh-key-*.key
ssh -i ~/Downloads/ssh-key-*.key ubuntu@140.238.x.x
```

---

## 🐍 قدم ۴: نصب پایتون و کتابخانه‌ها

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip python3-venv git

mkdir ~/dena && cd ~/dena
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
```

---

## 📤 قدم ۵: آپلود کد

از کامپیوتر خودت:

```bash
scp -i ~/Downloads/ssh-key-*.key -r dena-project/* ubuntu@140.238.x.x:~/dena/
```

یا از گیت‌هاب روی سرور:

```bash
cd ~/dena
git clone https://github.com/USERNAME/dena-trader.git .
```

---

## 📥 قدم ۶: نصب کتابخانه‌ها

روی سرور:

```bash
cd ~/dena
source venv/bin/activate
pip install -r requirements.txt
```

---

## 🧠 قدم ۷: آموزش مدل ML

```bash
python dena_train_ml.py
```

باید ببینی:
```
📊 دقت روی داده تست: ۵۶.۳۴%
💾 مدل در dena_model.pkl ذخیره شد
```

فایل `dena_model.pkl` ساخته می‌شود.

---

## 🚀 قدم ۸: تست اولیه

```bash
python dena_final_v4.py
```

باید ببینی:
```
🌐 http://localhost:5000
💵 نرخ: 1 USDT = 60000 تومان
💰 سرمایه اولیه: 1,000,000 تومان (≈ 16.6667 USDT)
```

با `Ctrl+C` متوقفش کن.

---

## ⚙️ قدم ۹: ساخت systemd service (اجرای خودکار)

### سرویس اصلی:

```bash
sudo nano /etc/systemd/system/dena.service
```

```ini
[Unit]
Description=Dena Trading System
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/dena
Environment="PATH=/home/ubuntu/dena/venv/bin"
ExecStart=/home/ubuntu/dena/venv/bin/python /home/ubuntu/dena/dena_final_v4.py
Restart=always
RestartSec=10
StandardOutput=append:/home/ubuntu/dena/systemd.log
StandardError=append:/home/ubuntu/dena/systemd.log

[Install]
WantedBy=multi-user.target
```

### سرویس بکاپ:

```bash
sudo nano /etc/systemd/system/dena-backup.service
```

```ini
[Unit]
Description=Dena Backup Service
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/dena
Environment="PATH=/home/ubuntu/dena/venv/bin"
ExecStart=/home/ubuntu/dena/venv/bin/python /home/ubuntu/dena/dena_backup.py
Restart=always
RestartSec=30
StandardOutput=append:/home/ubuntu/dena/backup_systemd.log
StandardError=append:/home/ubuntu/dena/backup_systemd.log

[Install]
WantedBy=multi-user.target
```

### فعال‌سازی:

```bash
sudo systemctl daemon-reload
sudo systemctl enable dena dena-backup
sudo systemctl start dena dena-backup

# بررسی
sudo systemctl status dena
sudo systemctl status dena-backup
```

باید هر دو `active (running)` باشند.

---

## 🔒 قدم ۱۰: دسترسی امن به پنل (SSH Tunnel)

⚠️ **پورت 5000 را روی اینترنت باز نکن!**

### از کامپیوتر:

```bash
ssh -i ~/Downloads/ssh-key-*.key -L 5000:localhost:5000 ubuntu@140.238.x.x -N
```

سپس در مرورگر: **http://localhost:5000**

### از گوشی (اندروید/iOS):

1. اپ **Termius** نصب کن (رایگان)
2. کلید SSH را import کن
3. Connection جدید:
   - Host: `140.238.x.x`
   - User: `ubuntu`
   - Port: `22`
   - Local Port Forwarding: `5000 → localhost:5000`
4. Connect → در مرورگر گوشی: `http://localhost:5000`

---

## 📊 قدم ۱۱: کارهای روزمره

### مشاهده لاگ زنده:
```bash
tail -f ~/dena/log_account1.txt
```

### مشاهده لاگ سیستم:
```bash
tail -f ~/dena/systemd.log
```

### ریستارت سیستم:
```bash
sudo systemctl restart dena
```

### توقف اضطراری:
```bash
touch ~/dena/STOP
```

### ادامه بعد از توقف:
```bash
rm ~/dena/STOP
```

### لیست بکاپ‌ها:
```bash
cd ~/dena && source venv/bin/activate
python dena_backup.py list
```

### بازیابی بکاپ:
```bash
python dena_backup.py restore 20261224_143000
```

---

## 🛠 رفع خطاهای رایج

| خطا | راه‌حل |
|-----|--------|
| `ModuleNotFoundError` | `source venv/bin/activate` |
| `systemctl status` → failed | `cat ~/dena/systemd.log` |
| پنل باز نمی‌شود | SSH Tunnel را چک کن |
| کلید کار نمی‌کند | `cat ~/dena/.env` را چک کن |
| ML پیش‌بینی نمی‌کند | `ls -la dena_model.pkl` (فایل باید باشد) |
| `Connection refused` | Security Group اوراکل → پورت 22 باز باشد |
| نرخ تومان اشتباه | در `dena_final_v4.py` متغیر `TOMAN_PER_USDT` را عوض کن |

---

## ✅ چک‌لیست نهایی قبل از شروع

- [ ] سرور Oracle Cloud ساخته شد
- [ ] SSH وصل می‌شود
- [ ] پایتون + venv نصب شد
- [ ] `requirements.txt` نصب شد
- [ ] `.env` ساخته و `chmod 600` شد
- [ ] `dena_model.pkl` آموزش داده شد
- [ ] `python dena_final_v4.py` بدون خطا اجرا شد
- [ ] systemd سرویس‌ها فعال و running هستند
- [ ] پنل از طریق SSH Tunnel باز می‌شود
- [ ] بکاپ هر ۶ ساعت اجرا می‌شود
- [ ] توقف اضطراری با `touch STOP` تست شد

---

## 🎯 گام بعدی: تست روی Testnet

بعد از اینکه همه چیز بالا آمد:

1. **۳-۷ روز روی Testnet** بگذار کار کند
2. هر روز لاگ‌ها را چک کن
3. ببین معاملات چه عملکردی دارند
4. اگر سودده بود → **برو روی حساب واقعی با سرمایه کم**

---

## ⚠️ هشدارهای مهم

1. **هرگز کلیدها را در گیت‌هاب آپلود نکن**
2. **پورت 5000 را روی اینترنت باز نکن** (از SSH Tunnel استفاده کن)
3. **قبل از پول واقعی، حداقل ۱ هفته روی Testnet تست کن**
4. **با سرمایه کم شروع کن** — نه ۱۰۰٪ سرمایه‌ات
5. **قانون ۱٪ ریسک را تغییر نده** — این خط قرمز است
6. **هرگز بدون backup وارد حساب واقعی نشو**
7. **اگر زیان‌ده شد، سیستم را متوقف کن و استراتژی را بازبینی کن**

---

## 📞 در صورت مشکل

اگر جایی گیر کردی:
1. لاگ‌ها را چک کن (`log_account1.txt` و `systemd.log`)
2. `sudo systemctl status dena` را بزن
3. متن خطا را بفرست تا کمکت کنم

---

✅ **پایان راهنما**

حالا یک سیستم کامل داری:
- تحلیل‌گر با ۱۵+ اندیکاتور
- معامله‌گر با قانون ۱٪ و ۵ ساعت
- هوش مصنوعی ML
- مدیریت چند حساب
- بکاپ خودکار
- پنل گرافیکی
- استقرار روی سرور ۲۴ ساعته

موفق باشی 🚀
