# ==========================================
# دنا - اجراکننده همه سیستم با یک دستور
# ==========================================
# این فایل همه بخش‌ها را با هم اجرا می‌کند:
#   - ربات اصلی (تحلیل‌گر + معامله‌گر)
#   - بکاپ خودکار
#   - هشدار تلگرام (اختیاری)
# ==========================================
# اجرا: python dena_launcher.py
# ==========================================

import subprocess, sys, os, time, signal
from datetime import datetime

FILES = [
    ("dena_trader_ai.py", "ربات اصلی"),
    ("dena_backup.py",    "بکاپ خودکار"),
    ("dena_telegram.py",  "هشدار تلگرام"),
]

processes = []


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def check_requirements():
    """بررسی فایل‌های ضروری"""
    missing = []
    for f, desc in FILES:
        if not os.path.exists(f):
            missing.append(f"{f} ({desc})")
    if missing:
        print("❌ این فایل‌ها پیدا نشدند:")
        for m in missing:
            print(f"   - {m}")
        sys.exit(1)

    # بررسی کتابخانه‌ها
    libs = ["binance", "flask", "numpy", "sklearn"]
    missing_libs = []
    for lib in libs:
        try:
            __import__(lib)
        except ImportError:
            missing_libs.append(lib)

    if missing_libs:
        print(f"❌ کتابخانه‌های نصب‌نشده: {', '.join(missing_libs)}")
        print(f"   اجرا کن: pip install -r requirements.txt")
        sys.exit(1)


def start_process(file, desc):
    """اجرای یک فایل در پروسه جدا"""
    try:
        p = subprocess.Popen(
            [sys.executable, file],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            universal_newlines=True
        )
        processes.append((file, desc, p))
        log(f"▶️ {desc} ({file}) شروع شد — PID={p.pid}")
        return p
    except Exception as e:
        log(f"❌ خطا در شروع {file}: {e}")
        return None


def stop_all():
    """توقف همه پروسه‌ها"""
    log("🛑 توقف همه بخش‌ها...")
    for file, desc, p in processes:
        if p and p.poll() is None:
            try:
                p.terminate()
                log(f"   ⏸️ {desc} متوقف شد")
            except Exception as e:
                log(f"   ⚠️ {file}: {e}")
    time.sleep(2)
    for file, desc, p in processes:
        if p and p.poll() is None:
            p.kill()
    log("✅ همه متوقف شدند")


def signal_handler(sig, frame):
    log("🛑 سیگنال توقف دریافت شد")
    stop_all()
    sys.exit(0)


def main():
    print("═" * 50)
    print("  🤖 دنا - اجرای کامل سیستم")
    print(f"  📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 50)

    check_requirements()
    log("✅ همه فایل‌ها و کتابخانه‌ها موجود هستند")

    # ثبت سیگنال‌های توقف
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # شروع همه بخش‌ها
    print("─" * 50)
    for file, desc in FILES:
        start_process(file, desc)
        time.sleep(1)   # فاصله بین شروع‌ها
    print("─" * 50)

    log("🌐 پنل: http://localhost:5000")
    log("🛑 توقف: Ctrl+C")
    log("⏱️ پایش زنده پروسه‌ها...")

    # پایش مداوم
    try:
        while True:
            time.sleep(10)

            # بررسی اینکه پروسه‌ها زنده هستند
            for i, (file, desc, p) in enumerate(processes):
                if p.poll() is not None:
                    log(f"⚠️ {desc} متوقف شد — راه‌اندازی مجدد...")
                    new_p = start_process(file, desc)
                    if new_p:
                        processes[i] = (file, desc, new_p)

            # بررسی STOP
            if os.path.exists("STOP"):
                log("🛑 فایل STOP پیدا شد — توقف کامل")
                break

    except KeyboardInterrupt:
        pass

    stop_all()
    log("✅ پایان")


if __name__ == "__main__":
    main()
