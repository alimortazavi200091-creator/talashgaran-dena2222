# ==========================================
# دنا - قدم ۲۲: تست نهایی قبل از پول واقعی
# ==========================================
# این اسکریپت همه اجزای سیستم را قبل از شروع با پول واقعی چک می‌کند.
# اجرا کن: python dena_test_final.py
# ==========================================

import os, sys, json, time
from datetime import datetime

RESULTS = []


def check(name, ok, msg=""):
    status = "✅" if ok else "❌"
    RESULTS.append({"name": name, "ok": ok, "msg": msg})
    print(f"{status} {name}" + (f" → {msg}" if msg else ""))
    return ok


def section(title):
    print(f"\n{'═'*50}")
    print(f"  {title}")
    print(f"{'═'*50}")


# ===== ۱) فایل‌های ضروری =====

def test_files():
    section("۱) فایل‌های ضروری")

    files = {
        "dena_final_v4.py": "سیستم اصلی",
        "dena_train_ml.py": "آموزش ML",
        "dena_backup.py": "بکاپ",
        ".env": "کلیدهای API",
    }
    for f, desc in files.items():
        check(f"فایل {f} ({desc})", os.path.exists(f))

    # فایل‌های اختیاری
    if os.path.exists("dena_model.pkl"):
        size = os.path.getsize("dena_model.pkl") / 1024
        check(f"مدل ML (dena_model.pkl) - {size:.0f}KB", True)
    else:
        check("مدل ML (dena_model.pkl)", False, "اول dena_train_ml.py را اجرا کن")


# ===== ۲) کتابخانه‌ها =====

def test_libs():
    section("۲) کتابخانه‌های پایتون")

    libs = ["binance", "flask", "sklearn", "numpy", "dotenv", "pickle"]
    for lib in libs:
        try:
            __import__(lib)
            check(f"کتابخانه {lib}", True)
        except ImportError:
            check(f"کتابخانه {lib}", False, f"pip install {lib}")


# ===== ۳) متغیرهای محیطی =====

def test_env():
    section("۳) کلیدهای API در .env")

    if not os.path.exists(".env"):
        check(".env موجود", False)
        return

    with open(".env") as f:
        content = f.read()

    check("BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_KEY" in content)
    check("BINANCE_TESTNET_API_SECRET", "BINANCE_TESTNET_API_SECRET" in content)

    # بررسی اینکه مقدار placeholder نباشد
    if "کلید_واقعی" in content or "your_key_here" in content:
        check("کلیدها واقعی هستند", False, "هنوز placeholder هستند!")


# ===== ۴) اتصال به Binance =====

def test_connection():
    section("۴) اتصال به Binance Testnet")

    try:
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("BINANCE_TESTNET_API_KEY", "")
        api_secret = os.getenv("BINANCE_TESTNET_API_SECRET", "")

        if not api_key or not api_secret:
            check("اتصال به Binance", False, "کلیدها پیدا نشد")
            return

        from binance.client import Client
        client = Client(api_key, api_secret, testnet=True)

        status = client.get_system_status()
        check("وضعیت سرور Binance", status.get("status") == 0, str(status))

        # قیمت BTCUSDT
        ticker = client.get_symbol_ticker(symbol="BTCUSDT")
        price = float(ticker["price"])
        check(f"قیمت BTCUSDT: ${price:,.2f}", price > 0)

        # موجودی
        acc = client.get_account()
        usdt = float([b for b in acc["balances"] if b["asset"] == "USDT"][0]["free"])
        check(f"موجودی USDT: {usdt:.4f}", True)

        # تست سفارش (بدون ارسال واقعی)
        try:
            client.get_order_book(symbol="BTCUSDT", limit=5)
            check("دسترسی به order book", True)
        except Exception as e:
            check("دسترسی به order book", False, str(e))

    except Exception as e:
        check("اتصال به Binance", False, str(e))


# ===== ۵) تست ML =====

def test_ml():
    section("۵) تست مدل ML")

    if not os.path.exists("dena_model.pkl"):
        check("مدل ML", False, "اول dena_train_ml.py را اجرا کن")
        return

    try:
        import pickle
        with open("dena_model.pkl", "rb") as f:
            model = pickle.load(f)
        check("بارگذاری مدل", True, f"نوع: {type(model).__name__}")

        # تست پیش‌بینی با داده فرضی
        import numpy as np
        fake_features = np.random.rand(1, 21)
        try:
            proba = model.predict_proba(fake_features)
            check("پیش‌بینی مدل", True, f"خروجی: {proba[0]}")
        except Exception as e:
            check("پیش‌بینی مدل", False, str(e))

    except Exception as e:
        check("بارگذاری مدل", False, str(e))


# ===== ۶) تست پنل =====

def test_panel():
    section("۶) تست پنل وب")

    try:
        import urllib.request
        # بررسی اینکه پورت 5000 جواب می‌دهد یا نه
        try:
            resp = urllib.request.urlopen("http://localhost:5000/api/s", timeout=2)
            data = json.loads(resp.read())
            check("پنل روی پورت 5000 فعال است", True)
            if "accounts" in data:
                check(f"حساب‌ها: {list(data['accounts'].keys())}", True)
        except urllib.error.URLError:
            check("پنل فعال است", False,
                  "dena_final_v4.py را در ترمینال دیگری اجرا کن")
        except Exception as e:
            check("پنل", False, str(e))
    except Exception as e:
        check("تست پنل", False, str(e))


# ===== ۷) قانون ۵ ساعت =====

def test_5hour_rule():
    section("۷) قانون ۵ ساعت")

    try:
        with open("dena_final_v4.py") as f:
            content = f.read()

        check("MAX_TRADE_HOURS تعریف شده", "MAX_TRADE_HOURS" in content)
        check("مقدار ۵ ساعت", "MAX_TRADE_HOURS = 5" in content or
              "MAX_TRADE_HOURS=5" in content)
        check("تابع trade_age_hours", "trade_age_hours" in content)
        check("بستن TIMEOUT", "TIMEOUT" in content)

    except Exception as e:
        check("بررسی قانون ۵ ساعت", False, str(e))


# ===== ۸) قانون ۱٪ ریسک =====

def test_risk_rule():
    section("۸) قانون ۱٪ ریسک")

    try:
        with open("dena_final_v4.py") as f:
            content = f.read()

        check("risk_per_trade تعریف شده", "risk_per_trade" in content)
        check("مقدار 0.01", '"risk_per_trade": 0.01' in content)
        check("daily_loss_limit", "daily_loss_limit" in content)
        check("محاسبه qty", "def qty(" in content)

    except Exception as e:
        check("بررسی قانون ریسک", False, str(e))


# ===== ۹) بکاپ =====

def test_backup():
    section("۹) سیستم بکاپ")

    check("فایل dena_backup.py", os.path.exists("dena_backup.py"))

    if os.path.exists("backups"):
        backups = [d for d in os.listdir("backups")
                   if os.path.isdir(os.path.join("backups", d))]
        check(f"بکاپ‌های موجود: {len(backups)}", len(backups) > 0,
              "اولین بکاپ را با `python dena_backup.py now` بساز")
    else:
        check("پوشه backups", False, "python dena_backup.py now را اجرا کن")


# ===== ۱۰) تست محاسبات =====

def test_math():
    section("۱۰) تست محاسبات ریسک")

    # تست قانون ۱٪
    capital = 16.67  # ≈ 1 میلیون تومان
    risk_pct = 0.01
    entry = 43000.0
    sl = entry * 0.98  # 2% زیر

    risk_amount = capital * risk_pct
    per_unit = abs(entry - sl)
    qty = risk_amount / per_unit

    check(f"سرمایه: {capital} USDT", capital > 0)
    check(f"ریسک هر معامله: {risk_amount:.4f} USDT", True)
    check(f"حجم محاسبه‌شده: {qty:.6f}", qty > 0)
    check(f"زیان احتمالی: {qty * per_unit:.4f} USDT (باید = {risk_amount:.4f})",
          abs(qty * per_unit - risk_amount) < 0.0001)


# ===== ۱۱) تست قانون توقف =====

def test_stop():
    section("۱۱) تست Kill Switch")

    if os.path.exists("STOP"):
        check("فایل STOP موجود است", False,
              "این فایل باعث توقف می‌شود — حذفش کن")
    else:
        check("فایل STOP وجود ندارد (خوب)", True)


# ===== ۱۲) بررسی state =====

def test_state():
    section("۱۲) بررسی فایل‌های state")

    state_files = ["state_account1.json", "signals_account1.json"]
    for f in state_files:
        if os.path.exists(f):
            try:
                with open(f) as fp:
                    data = json.load(fp)
                check(f"{f}", True, f"معتبر ({len(str(data))} بایت)")
            except Exception as e:
                check(f"{f}", False, f"خراب: {e}")
        else:
            check(f"{f}", True, "هنوز ساخته نشده (طبیعی)")

    # اگر state موجود، تعداد معاملات را نشان بده
    if os.path.exists("state_account1.json"):
        try:
            with open("state_account1.json") as fp:
                st = json.load(fp)
            check(f"معاملات باز: {len(st.get('trades', []))}", True)
            check(f"تاریخچه: {len(st.get('history', []))}", True)
        except: pass


# ===== خلاصه نهایی =====

def summary():
    section("📊 خلاصه نتایج")

    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r["ok"])
    failed = total - passed
    pct = (passed / total * 100) if total else 0

    print(f"\n  ✅ موفق:    {passed}/{total} ({pct:.1f}%)")
    print(f"  ❌ ناموفق:  {failed}/{total}")

    if failed > 0:
        print("\n  🔴 خطاهای باقی‌مانده:")
        for r in RESULTS:
            if not r["ok"]:
                print(f"     ❌ {r['name']} → {r['msg']}")

    print("\n" + "═" * 50)

    if failed == 0:
        print("🎉 همه تست‌ها موفق! آماده شروع روی Testnet هستی.")
        print("\n⚠️  یادآوری: حداقل ۱ هفته روی Testnet بگذار کار کند")
        print("   قبل از پول واقعی!")
        return 0
    elif failed <= 3:
        print("⚠️  چند مورد کوچک مانده. رفعشان کن و دوباره اجرا کن.")
        return 1
    else:
        print("❌ چندین مورد مانده. به ترتیب برطرف کن:")
        return 2


# ===== main =====

def main():
    print("═" * 50)
    print("  🤖 تست نهایی سیستم دنا")
    print(f"  📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 50)

    test_files()
    test_libs()
    test_env()
    test_connection()
    test_ml()
    test_panel()
    test_5hour_rule()
    test_risk_rule()
    test_backup()
    test_math()
    test_stop()
    test_state()

    code = summary()

    # ذخیره گزارش
    report = {
        "time": datetime.now().isoformat(),
        "total": len(RESULTS),
        "passed": sum(1 for r in RESULTS if r["ok"]),
        "failed": sum(1 for r in RESULTS if not r["ok"]),
        "results": RESULTS
    }
    with open("test_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n📁 گزارش ذخیره شد: test_report.json")

    sys.exit(code)


if __name__ == "__main__":
    main()
