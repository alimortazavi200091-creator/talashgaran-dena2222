# ==========================================
# دنا - قدم ۲۴: هشدار تلگرام
# ==========================================
# نصب: pip install requests
# اجرا: python dena_telegram.py
# این فایل جدا اجرا می‌شود و لاگ‌ها را می‌خواند و به تلگرام می‌فرستد
# ==========================================

import os, time, json
from datetime import datetime
import urllib.request

# ===== تنظیمات تلگرام =====
BOT_TOKEN = "توکن_ربات_خودت_را_اینجا_بگذار"
CHAT_ID = "چت_آیدی_خودت_را_اینجا_بگذار"

# ===== فایل‌های پایش =====
WATCH_FILES = [
    "log_account1.txt",
    "backup_log.txt",
    "systemd.log",
]
CHECK_INTERVAL = 30          # هر ۳۰ ثانیه چک کن
STATE_FILE = "telegram_state.json"


def send_telegram(msg):
    """ارسال پیام به تلگرام"""
    if "توکن_ربات" in BOT_TOKEN or "چت_آیدی" in CHAT_ID:
        print("❌ اول BOT_TOKEN و CHAT_ID را جایگزین کن")
        return False
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        data = json.dumps({
            "chat_id": CHAT_ID,
            "text": msg,
            "parse_mode": "HTML"
        }).encode()
        req = urllib.request.Request(url, data=data,
                                      headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception as e:
        print(f"❌ تلگرام: {e}")
        return False


def load_state():
    if os.path.exists(STATE_FILE):
        try: return json.load(open(STATE_FILE))
        except: pass
    return {"file_positions": {}}


def save_state(st):
    json.dump(st, open(STATE_FILE, "w"), indent=2)


def read_new_lines(path, last_pos):
    """خطوط جدید از آخرین موقعیت"""
    if not os.path.exists(path):
        return [], last_pos
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            f.seek(last_pos)
            lines = f.readlines()
            new_pos = f.tell()
        return lines, new_pos
    except Exception:
        return [], last_pos


def classify_line(line):
    """تشخیص نوع خط برای ایموجی"""
    if "🎯" in line or "BUY" in line or "SELL" in line:
        return "🎯"
    if "✅" in line and "بسته" in line:
        return "✅"
    if "🛑" in line or "اضطراری" in line:
        return "🛑"
    if "❌" in line or "خطا" in line:
        return "❌"
    if "⚠️" in line:
        return "⚠️"
    if "🚀" in line or "شروع" in line:
        return "🚀"
    if "💰" in line or "PnL" in line:
        return "💰"
    return None


def main():
    if "توکن_ربات" in BOT_TOKEN or "چت_آیدی" in CHAT_ID:
        print("❌ اول BOT_TOKEN و CHAT_ID را جایگزین کن")
        print("   از @BotFather توکن بگیر")
        print("   از @userinfobot چت آیدی بگیر")
        return

    print("🚀 ربات هشدار تلگرام دنا شروع شد")
    print(f"📁 فایل‌ها: {WATCH_FILES}")
    print(f"⏰ هر {CHECK_INTERVAL} ثانیه چک می‌شود")

    # تست اولیه
    if send_telegram("🚀 <b>سیستم هشدار دنا شروع شد</b>\nفایل‌ها در حال پایش..."):
        print("✅ پیام تست ارسال شد")

    state = load_state()

    while True:
        if os.path.exists("STOP"):
            send_telegram("🛑 <b>سیستم هشدار متوقف شد</b>")
            print("🛑 STOP file")
            break

        for path in WATCH_FILES:
            if not os.path.exists(path):
                continue
            last_pos = state["file_positions"].get(path, 0)
            lines, new_pos = read_new_lines(path, last_pos)

            for line in lines:
                line = line.strip()
                if not line:
                    continue
                emoji = classify_line(line)
                if emoji:
                    # حذف timestamp اضافی برای خوانایی
                    short = line[:400]
                    send_telegram(f"{emoji} <code>{short}</code>")

            state["file_positions"][path] = new_pos

        save_state(state)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
