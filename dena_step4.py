# ==========================================
# دنا - قدم ۴: مدیریت معاملات باز + بستن خودکار
# ==========================================

import json, os
from datetime import datetime, date

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TIMEFRAME = "15m"
LIMIT = 100

RISK_PER_TRADE = 0.01
DAILY_LOSS_LIMIT = 0.03
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04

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


# ---------- state ----------

def load_state():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE))
    return {"trades": [], "history": [], "daily_pnl": {}}

def save_state(st):
    json.dump(st, open(STATE_FILE, "w"), ensure_ascii=False, indent=2)

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)

def add_pnl(state, amount):
    k = str(date.today())
    state["daily_pnl"][k] = state["daily_pnl"].get(k, 0.0) + amount


# ---------- محاسبه حجم ----------

def calc_qty(capital, entry, sl):
    risk_amount = capital * RISK_PER_TRADE
    per_unit_risk = abs(entry - sl)
    if per_unit_risk <= 0: return 0
    return round(risk_amount / per_unit_risk, 6)


# ---------- مدیریت معاملات باز ----------

def manage_open_trades(client, state):
    """هر معامله باز را با قیمت لحظه‌ای چک کن و در صورت لزوم ببند."""
    still_open = []

    for t in state["trades"]:
        try:
            price = float(client.get_symbol_ticker(symbol=t["symbol"])["price"])
            side = t["side"]; entry = t["entry"]; sl = t["sl"]; tp = t["tp"]
            qty = t["qty"]

            hit_sl = (price <= sl) if side == "BUY" else (price >= sl)
            hit_tp = (price >= tp) if side == "BUY" else (price <= tp)

            if hit_sl or hit_tp:
                reason = "SL" if hit_sl else "TP"
                opp = "SELL" if side == "BUY" else "BUY"

                # بستن بازار
                try:
                    client.create_order(
                        symbol=t["symbol"], side=opp, type="MARKET", quantity=qty
                    )
                except Exception as e:
                    print(f"   ⚠️ بستن {t['symbol']} خطا: {e}")

                # محاسبه سود/زیان
                pnl = (price - entry) * qty if side == "BUY" else (entry - price) * qty
                add_pnl(state, pnl)

                t["closed_at"] = str(datetime.now())
                t["close_price"] = price
                t["reason"] = reason
                t["pnl"] = round(pnl, 4)

                state["history"].append(t)
                print(f"   ✅ {t['symbol']} بسته شد ({reason}) | PnL={pnl:.4f}")
            else:
                # معامله باز می‌ماند
                pnl_now = (price - entry) * qty if side == "BUY" else (entry - price) * qty
                print(f"   ⏳ {t['symbol']} باز | price={price} | PnL={pnl_now:.4f}")
                still_open.append(t)

        except Exception as e:
            print(f"   ❌ خطا در مدیریت {t['symbol']}: {e}")
            still_open.append(t)

    state["trades"] = still_open


# ---------- باز کردن معامله ----------

def open_trade(client, symbol, side, entry, capital):
    if side == "BUY":
        sl = round(entry * (1 - STOP_LOSS_PCT), 2)
        tp = round(entry * (1 + TAKE_PROFIT_PCT), 2)
    else:
        sl = round(entry * (1 + STOP_LOSS_PCT), 2)
        tp = round(entry * (1 - TAKE_PROFIT_PCT), 2)

    qty = calc_qty(capital, entry, sl)
    if qty <= 0:
        print("   ⚠️ حجم صفر — رد شد"); return None

    order = client.create_order(symbol=symbol, side=side, type="MARKET", quantity=qty)
    fill_price = float(order.get("fills", [{}])[0].get("price", entry))

    opp = "SELL" if side == "BUY" else "BUY"
    try:
        client.create_oco_order(
            symbol=symbol, side=opp, quantity=qty,
            price=str(tp), stopPrice=str(sl),
            stopLimitPrice=str(sl), stopLimitTimeInForce="GTC"
        )
        print(f"   ✅ OCO سمت صرافی ثبت شد | SL={sl} TP={tp}")
    except Exception as e:
        print(f"   ⚠️ OCO ثبت نشد ({e}) — پایش نرم‌افزاری")

    return {
        "symbol": symbol, "side": side, "qty": qty,
        "entry": fill_price, "sl": sl, "tp": tp,
        "opened_at": str(datetime.now()), "order_id": order["orderId"]
    }


# ---------- حلقه اصلی ----------

def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ اجرا کن: pip install python-binance"); return

    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    state = load_state()

    print("🔁 === شروع چرخه مدیریت ===\n")

    # ۱) مدیریت معاملات باز
    if state["trades"]:
        print(f"📂 مدیریت {len(state['trades'])} معامله باز:")
        manage_open_trades(client, state)
    else:
        print("📂 معامله بازی وجود ندارد.")

    # ۲) چک سقف زیان روزانه
    capital = float([b for b in client.get_account()["balances"]
                     if b["asset"] == "USDT"][0]["free"])
    daily = today_pnl(state)
    if daily <= -capital * DAILY_LOSS_LIMIT:
        print(f"\n🛑 سقف زیان روزانه رسید — امروز معامله جدید باز نمی‌شود")
        save_state(state); return

    # ۳) بررسی سیگنال‌های جدید
    print("\n🔍 بررسی سیگنال‌های جدید:")
    for symbol in WATCH_SYMBOLS:
        try:
            if any(t["symbol"] == symbol for t in state["trades"]):
                print(f"   ⚠️ {symbol}: معامله باز دارد — رد شد"); continue

            a = analyze(symbol, client)
            print(f"   {symbol}: {a['price']} | روند: {a['trend']} | سیگنال: {a['signal']}")
            if a["signal"] == "صبر": continue

            side = "BUY" if a["signal"] == "خرید" else "SELL"
            trade = open_trade(client, symbol, side, a["price"], capital)
            if trade:
                state["trades"].append(trade)
                print(f"   🎯 {side} باز شد | qty={trade['qty']} | entry={trade['entry']}")
        except Exception as e:
            print(f"   ❌ خطا در {symbol}: {e}")

    save_state(state)
    print(f"\n💰 P&L امروز: {today_pnl(state):.4f}")
    print(f"📂 معاملات باز: {len(state['trades'])} | 📜 تاریخچه: {len(state['history'])}")
    print("\n✅ پایان قدم ۴.")


if __name__ == "__main__":
    main()
