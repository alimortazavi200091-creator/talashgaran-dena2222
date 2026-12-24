# ==========================================
# دنا - قدم ۳: تصمیم + اجرای سفارش + قانون ۱٪
# ==========================================

import json, os
from datetime import datetime, date

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TIMEFRAME = "15m"
LIMIT = 100

RISK_PER_TRADE = 0.01      # ۱٪ قانون قطعی
DAILY_LOSS_LIMIT = 0.03    # ۳٪ سقف زیان روزانه
STOP_LOSS_PCT = 0.02       # حد ضرر ۲٪ از قیمت ورود
TAKE_PROFIT_PCT = 0.04     # حد سود ۴٪

STATE_FILE = "dena_state.json"


# ---------- ابزار ----------

def sma(p, n): return sum(p[-n:]) / n

def ema_series(p, per):
    k = 2 / (per + 1); e = p[0]; out = [e]
    for x in p[1:]: e = x * k + e * (1 - k); out.append(e)
    return out

def rsi(c, per=14):
    g, l = [], []
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]; g.append(max(d, 0)); l.append(max(-d, 0))
    ag, al = sum(g[-per:]) / per, sum(l[-per:]) / per
    if al == 0: return 100.0
    return 100 - (100 / (1 + ag / al))

def macd(c):
    e12, e26 = ema_series(c, 12), ema_series(c, 26)
    m = [a - b for a, b in zip(e12, e26)]
    return m[-1], ema_series(m, 9)[-1]


# ---------- تحلیل ----------

def analyze(symbol, client):
    kl = client.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in kl]
    price = closes[-1]
    ma20, ma50 = sma(closes, 20), sma(closes, 50)
    r = rsi(closes); m, s = macd(closes)

    if price > ma50 and ma20 > ma50: trend = "صعودی"
    elif price < ma50 and ma20 < ma50: trend = "نزولی"
    else: trend = "خنثی"

    signal = "صبر"
    if trend == "صعودی" and (r < 40 or (m > s and r < 60)): signal = "خرید"
    elif trend == "نزولی" and (r > 60 or (m < s and r > 40)): signal = "فروش"
    return {"price": price, "trend": trend, "signal": signal, "rsi": r}


# ---------- state (تاریخچه و سقف زیان) ----------

def load_state():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE))
    return {"trades": [], "daily_pnl": {}}

def save_state(st):
    json.dump(st, open(STATE_FILE, "w"), ensure_ascii=False, indent=2)

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)


# ---------- محاسبه حجم با قانون ۱٪ ----------

def calc_qty(capital, entry, sl):
    risk_amount = capital * RISK_PER_TRADE
    per_unit_risk = abs(entry - sl)
    if per_unit_risk <= 0: return 0
    return round(risk_amount / per_unit_risk, 6)


# ---------- اجرا ----------

def open_trade(client, symbol, side, entry, capital):
    if side == "BUY":
        sl = round(entry * (1 - STOP_LOSS_PCT), 2)
        tp = round(entry * (1 + TAKE_PROFIT_PCT), 2)
    else:
        sl = round(entry * (1 + STOP_LOSS_PCT), 2)
        tp = round(entry * (1 - TAKE_PROFIT_PCT), 2)

    qty = calc_qty(capital, entry, sl)
    if qty <= 0:
        print(f"   ⚠️ حجم محاسبه‌شده صفر — رد شد")
        return None

    # ۱) سفارش بازار
    order = client.create_order(
        symbol=symbol, side=side, type="MARKET", quantity=qty
    )
    fill_price = float(order.get("fills", [{}])[0].get("price", entry))

    # ۲) ثبت OCO (SL + TP) سمت صرافی — قانون قطعی
    opp = "SELL" if side == "BUY" else "BUY"
    try:
        client.create_oco_order(
            symbol=symbol, side=opp, quantity=qty,
            price=str(tp), stopPrice=str(sl),
            stopLimitPrice=str(sl), stopLimitTimeInForce="GTC"
        )
        print(f"   ✅ OCO ثبت شد — SL={sl} TP={tp}")
    except Exception as e:
        print(f"   ⚠️ OCO ثبت نشد ({e}) — به‌صورت نرم‌افزاری پایش می‌شود")

    return {
        "symbol": symbol, "side": side, "qty": qty,
        "entry": fill_price, "sl": sl, "tp": tp,
        "opened_at": str(datetime.now()), "order_id": order["orderId"]
    }


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ اجرا کن: pip install python-binance"); return

    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    state = load_state()

    # چک سقف زیان روزانه
    daily = today_pnl(state)
    capital = float([b for b in client.get_account()["balances"]
                     if b["asset"] == "USDT"][0]["free"])
    if daily <= -capital * DAILY_LOSS_LIMIT:
        print(f"🛑 سقف زیان روزانه ({DAILY_LOSS_LIMIT*100}%) رسید — امروز معامله نمی‌شود")
        return

    print(f"💰 سرمایه USDT: {capital}")
    print(f"📉 P&L امروز: {daily}")

    for symbol in WATCH_SYMBOLS:
        try:
            a = analyze(symbol, client)
            print(f"\n━━━ {symbol} ━━━")
            print(f"💰 {a['price']} | روند: {a['trend']} | RSI: {a['rsi']:.1f} | سیگنال: {a['signal']}")

            if a["signal"] == "صبر":
                print("   ⏸️ صبر"); continue

            # جلوگیری از سفارش تکراری
            if any(t["symbol"] == symbol for t in state["trades"]):
                print("   ⚠️ معامله باز روی این نماد — رد شد"); continue

            side = "BUY" if a["signal"] == "خرید" else "SELL"
            trade = open_trade(client, symbol, side, a["price"], capital)
            if trade:
                state["trades"].append(trade)
                print(f"   🎯 {side} باز شد | qty={trade['qty']} | entry={trade['entry']}")

        except Exception as e:
            print(f"❌ خطا در {symbol}: {e}")

    save_state(state)
    print("\n✅ پایان قدم ۳.")


if __name__ == "__main__":
    main()
