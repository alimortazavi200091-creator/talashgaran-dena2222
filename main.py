# ==========================================
# دنا - قدم ۱: تست اتصال به Binance Testnet
# ==========================================

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT"]


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ کتابخانه نصب نیست. اجرا کن: pip install python-binance")
        return

    if "کلید_واقعی" in API_KEY:
        print("❌ اول API_KEY و API_SECRET را از testnet.binance.vision بگیر و جایگزین کن")
        return

    print("🔌 اتصال به Binance Testnet...")
    client = Client(API_KEY, API_SECRET, testnet=True)

    try:
        print("✅ وضعیت سرور:", client.get_system_status())

        print("\n📊 قیمت لحظه‌ای:")
        for s in WATCH_SYMBOLS:
            t = client.get_symbol_ticker(symbol=s)
            print(f"   {s}: {t['price']}")

        print("\n💰 موجودی:")
        for b in client.get_account()["balances"]:
            if float(b["free"]) > 0:
                print(f"   {b['asset']}: {b['free']}")

        print("\n🎉 موفق! اتصال برقرار شد.")
    except Exception as e:
        print("❌ خطا:", e)


if __name__ == "__main__":
    main()
