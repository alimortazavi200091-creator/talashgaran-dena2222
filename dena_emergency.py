# ==========================================
# دنا - بستن اضطراری همه معاملات
# ==========================================
# اجرا: python dena_emergency.py
# همه معاملات باز را فوراً می‌بندد و سیستم را متوقف می‌کند
# ==========================================

import json, os
from datetime import datetime

STATE_FILE = "state_account1.json"
TOMAN_PER_USDT = 60000

API_KEY = "کلید_حساب_اول"
API_SECRET = "سکرت_حساب_اول"
TESTNET = True


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open("emergency_log.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def to_toman(usdt):
    return round(usdt * TOMAN_PER_USDT, 0)


def fmt(n):
    return f"{n:,.0f}"


def load(p, d):
    if os.path.exists(p):
        try: return json.load(open(p))
        except: pass
    return d


def save(p, d):
    t = p + ".tmp"
    json.dump(d, open(t, "w"), ensure_ascii=False, indent=2)
    os.replace(t, p)


def main():
    print("═" * 55)
    print("  🛑 بستن اضطراری همه معاملات")
    print("═" * 55)

    # ۱) ساخت فایل STOP (توقف ربات‌ها)
    with open("STOP", "w") as f:
        f.write("EMERGENCY STOP\n")
    log("🛑 فایل STOP ساخته شد — ربات‌ها متوقف می‌شوند")

    # ۲) اتصال به Binance
    try:
        from binance.client import Client
        client = Client(API_KEY, API_SECRET, testnet=TESTNET)
        log("✅ اتصال به Binance برقرار شد")
    except Exception as e:
        log(f"❌ اتصال: {e}")
        return

    # ۳) خواندن state
    st = load(STATE_FILE, {"trades": [], "history": [], "daily_pnl": {}})
    trades = st.get("trades", [])

    if not trades:
        print("\nℹ️ هیچ معامله بازی وجود ندارد")
        log("هیچ معامله بازی نبود")
        return

    print(f"\n📋 {len(trades)} معامله باز پیدا شد\n")

    # ۴) بستن همه
    closed_count = 0
    total_pnl = 0.0

    for t in trades:
        try:
            sym = t["symbol"]
            side = t["side"]
            qty = t["qty"]
            entry = t["entry"]

            # قیمت لحظه‌ای
            price = float(client.get_symbol_ticker(symbol=sym)["price"])

            # سفارش معکوس
            opp = "SELL" if side == "BUY" else "BUY"
            order = client.create_order(
                symbol=sym, side=opp, type="MARKET", quantity=qty
            )

            # محاسبه P&L
            pnl = ((price - entry) * qty if side == "BUY"
                   else (entry - price) * qty)
            total_pnl += pnl

            # به‌روزرسانی state
            t["closed_at"] = str(datetime.now())
            t["close_price"] = price
            t["reason"] = "EMERGENCY"
            t["pnl"] = round(pnl, 4)
            st["history"].append(t)

            # ثبت در daily_pnl
            from datetime import date
            key = str(date.today())
            st["daily_pnl"][key] = st["daily_pnl"].get(key, 0.0) + pnl

            closed_count += 1
            log(f"✅ {sym} {side} بسته شد | PnL={pnl:.4f} "
                f"({fmt(to_toman(pnl))} تومان)")

        except Exception as e:
            log(f"❌ بستن {t['symbol']}: {e}")

    # ۵) پاک کردن لیست باز
    st["trades"] = []
    save(STATE_FILE, st)

    # ۶) خلاصه
    print("\n" + "═" * 55)
    print("  📊 خلاصه بستن اضطراری")
    print("═" * 55)
    print(f"  ✅ بسته شده:    {closed_count}/{len(trades)}")
    print(f"  💰 مجموع P&L:   {fmt(to_toman(total_pnl))} تومان")
    print(f"  🛑 فایل STOP:   ساخته شد")
    print("═" * 55)

    log(f"پایان: {closed_count} معامله بسته شد | "
        f"PnL کل={fmt(to_toman(total_pnl))} تومان")

    print("\n📌 برای شروع مجدد:")
    print("   rm STOP")
    print("   sudo systemctl restart dena")
    print("   یا در پنل: دکمه ▶️")


if __name__ == "__main__":
    main()
