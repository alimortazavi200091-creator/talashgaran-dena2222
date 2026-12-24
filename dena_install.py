# ==========================================
# دنا - نصب و راه‌اندازی خودکار
# ==========================================
# اجرا: python dena_install.py
# این فایل همه چیز را خودکار راه‌اندازی می‌کند
# ==========================================

import os, sys, subprocess
from datetime import datetime


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def run(cmd, desc):
    log(f"⏳ {desc}...")
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300)
        if r.returncode == 0:
            log(f"✅ {desc}")
            return True
        else:
            log(f"❌ {desc}: {r.stderr[:200]}")
            return False
    except Exception as e:
        log(f"❌ {desc}: {e}")
        return False


def create_requirements():
    """ساخت فایل requirements.txt اگر نیست"""
    req_file = "requirements.txt"
    content = """python-binance==1.0.19
flask==3.0.0
scikit-learn==1.3.2
numpy==1.26.2
python-dotenv==1.0.0
requests==2.31.0
"""
    if not os.path.exists(req_file):
        with open(req_file, "w") as f:
            f.write(content)
        log(f"✅ {req_file} ساخته شد")
    else:
        log(f"ℹ️ {req_file} از قبل موجود است")


def create_env():
    """ساخت فایل .env نمونه اگر نیست"""
    env_file = ".env"
    content = """BINANCE_TESTNET_API_KEY=کلید_تست_اینجا
BINANCE_TESTNET_API_SECRET=سکرت_تست_اینجا
"""
    if not os.path.exists(env_file):
        with open(env_file, "w", encoding="utf-8") as f:
            f.write(content)
        log(f"✅ {env_file} ساخته شد — کلیدها را جایگزین کن")
    else:
        log(f"ℹ️ {env_file} از قبل موجود است")


def check_files():
    """بررسی فایل‌های ضروری"""
    required = [
        "dena_trader_ai.py",
        "dena_backup.py",
    ]
    optional = [
        "dena_telegram.py",
        "dena_launcher.py",
        "dena_status.py",
        "dena_report.py",
        "dena_train_ml.py",
    ]

    missing = []
    for f in required:
        if not os.path.exists(f):
            missing.append(f)

    if missing:
        log("❌ این فایل‌ها ضروری هستند ولی نیستند:")
        for m in missing:
            log(f"   - {m}")
        return False

    log("✅ فایل‌های ضروری موجود هستند")
    for f in optional:
        if os.path.exists(f):
            log(f"   ✅ {f}")
        else:
            log(f"   ⚠️ {f} (اختیاری - نیست)")
    return True


def install_requirements():
    """نصب کتابخانه‌ها"""
    log("📦 نصب کتابخانه‌ها...")
    if not run(f"{sys.executable} -m pip install -r requirements.txt",
               "نصب کتابخانه‌ها"):
        log("⚠️ نصب کامل نشد — دستی امتحان کن: pip install -r requirements.txt")
        return False
    return True


def check_env():
    """بررسی اینکه کلیدها جایگزین شده‌اند"""
    if not os.path.exists(".env"):
        return False
    with open(".env", encoding="utf-8") as f:
        content = f.read()

    if "کلید_تست_اینجا" in content or "سکرت_تست_اینجا" in content:
        log("⚠️ کلیدها هنوز جایگزین نشده‌اند")
        log("   به testnet.binance.vision برو و کلید بگیر")
        log("   بعد در فایل .env جایگزین کن")
        return False

    log("✅ کلیدهای API در .env موجود هستند")
    return True


def test_connection():
    """تست اتصال به Binance"""
    log("🔌 تست اتصال به Binance...")
    try:
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("BINANCE_TESTNET_API_KEY", "")
        api_secret = os.getenv("BINANCE_TESTNET_API_SECRET", "")

        if not api_key or "کلید" in api_key:
            log("⚠️ کلیدها معتبر نیستند — تست اتصال رد شد")
            return False

        from binance.client import Client
        c = Client(api_key, api_secret, testnet=True)
        status = c.get_system_status()
        if status.get("status") == 0:
            log("✅ اتصال به Binance Testnet موفق")

            # قیمت
            price = float(c.get_symbol_ticker(symbol="BTCUSDT")["price"])
            log(f"   💰 قیمت BTCUSDT: ${price:,.2f}")

            # موجودی
            acc = c.get_account()
            usdt = float([b for b in acc["balances"] if b["asset"] == "USDT"][0]["free"])
            log(f"   💵 موجودی: {usdt:.4f} USDT")
            return True
        else:
            log(f"⚠️ سرور Binance مشکل دارد: {status}")
            return False
    except Exception as e:
        log(f"❌ خطا در اتصال: {e}")
        return False


def train_ml():
    """آموزش مدل ML"""
    if not os.path.exists("dena_train_ml.py"):
        log("⚠️ فایل dena_train_ml.py نیست — از آموزش ML صرف‌نظر شد")
        return False

    if os.path.exists("dena_model.pkl"):
        log("ℹ️ مدل ML از قبل موجود است — skip")
        return True

    log("🧠 آموزش مدل ML (چند دقیقه طول می‌کشد)...")
    return run(f"{sys.executable} dena_train_ml.py", "آموزش ML")


def make_dirs():
    """ساخت پوشه‌های لازم"""
    for d in ["backups", "logs"]:
        if not os.path.exists(d):
            os.makedirs(d)
            log(f"✅ پوشه {d}/ ساخته شد")


def print_summary(results):
    print("\n" + "═" * 55)
    print("  📊 خلاصه نصب")
    print("═" * 55)
    for name, ok in results.items():
        print(f"  {'✅' if ok else '❌'} {name}")

    passed = sum(1 for v in results.values() if v)
    total = len(results)
    print("─" * 55)
    print(f"  نتیجه: {passed}/{total}")

    if passed == total:
        print("\n🎉 همه چیز آماده است!")
        print("\n📌 مراحل بعدی:")
        print("  1) python dena_train_ml.py  (اگر مدل نیست)")
        print("  2) python dena_trader_ai.py  (اجرای اصلی)")
        print("  3) مرورگر: http://localhost:5000")
        print("  4) دکمه ▶️ شروع")
    else:
        print("\n⚠️ چند مورد ناموفق — بالا را ببین و رفع کن")


def main():
    print("═" * 55)
    print("  🚀 نصب خودکار دنا")
    print(f"  📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 55)

    results = {}

    # ۱) بررسی فایل‌ها
    results["فایل‌های ضروری"] = check_files()

    # ۲) ساخت پوشه‌ها
    make_dirs()
    results["پوشه‌ها"] = True

    # ۳) ساخت requirements
    create_requirements()
    results["requirements.txt"] = True

    # ۴) ساخت .env
    create_env()
    results[".env"] = True

    # ۵) نصب کتابخانه‌ها
    results["نصب کتابخانه‌ها"] = install_requirements()

    # ۶) بررسی کلیدها
    env_ok = check_env()
    results["کلیدهای API"] = env_ok

    # ۷) تست اتصال
    if env_ok:
        results["اتصال به Binance"] = test_connection()
    else:
        results["اتصال به Binance"] = False

    # ۸) آموزش ML
    if env_ok:
        results["آموزش ML"] = train_ml()
    else:
        results["آموزش ML"] = False

    print_summary(results)


if __name__ == "__main__":
    main()
