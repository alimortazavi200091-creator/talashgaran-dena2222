# ==========================================
# دنا - قدم ۵: حلقه خودکار + Kill Switch + اجرای مداوم
# ==========================================

import json, os, time, signal, sys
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

CYCLE_SECONDS = 30          # فاصله بین هر چرخه
STATE_FILE = "dena_state.json"
KILL_FILE  = "STOP"         # اگر این فایل ساخته شود → توقف اضطراری
LOG_FILE   = "dena_log.txt"


# ---------- ابزار ----------

def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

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


# ---------- حجم ----------

def calc_qty(capital, entry, sl):
    risk_amount = capital * RISK_PER_TRADE
    per_unit_risk = abs(entry - sl)
    if per_unit_risk <= 0: return 0
    return round(risk_amount / per_unit_risk, 6)


# ---------- مدیریت معاملات باز ----------

def manage_open_trades(client, state):
    still_open = []
    for t in state["trades"]:
        try:
            price = float(client.get_symbol_ticker(symbol=t["symbol"])["price"])
            side, entry, sl, tp, qty = t["side"], t["entry"], t["sl"], t["tp"], t["qty"]

            hit_sl = (price <= sl) if side == "BUY" else (price >= sl)
            hit_tp = (price >= tp) if side == "BUY" else (price <= tp)

            if hit_sl or hit_tp:
                reason = "SL" if hit_sl else "TP"
                opp = "SELL" if side == "BUY" else "BUY"
                try:
                    client.create_order(
                        symbol=t["symbol"], side=opp, type="MARKET", quantity=qty)
                except Exception as e:
                    log(f"⚠️ بستن {t['symbol']} خطا: {e}")

                pnl = (price - entry) * qty if side == "BUY" else (entry - price) * qty
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": reason, "pnl": round(pnl, 4)})
                state["history"].append(t)
                log(f"✅ {t['symbol']} بسته شد ({reason}) | PnL={pnl:.4f}")
            else:
                still_open.append(t)
        except Exception as e:
            log(f"❌ خطا در مدیریت {t['symbol']}: {e}")
            still_open.append(t)
    state["trades"] = still_open


# ---------- باز کردن ----------

def open_trade(client, symbol, side, entry, capital):
    if side == "BUY":
        sl = round(entry * (1 - STOP_LOSS_PCT), 2)
        tp = round(entry * (1 + TAKE_PROFIT_PCT), 2)
    else:
        sl = round(entry * (1 + STOP_LOSS_PCT), 2)
        tp = round(entry * (1 - TAKE_PROFIT_PCT), 2)

    qty = calc_qty(capital, entry, sl)
    if qty <= 0:
        log(f"⚠️ {symbol}: حجم صفر — رد شد"); return None

    order = client.create_order(symbol=symbol, side=side, type="MARKET", quantity=qty)
    fill_price = float(order.get("fills", [{}])[0].get("price", entry))

    opp = "SELL" if side == "BUY" else "BUY"
    try:
        client.create_oco_order(
            symbol=symbol, side=opp, quantity=qty,
            price=str(tp), stopPrice=str(sl),
            stopLimitPrice=str(sl), stopLimitTimeInForce="GTC")
        log(f"✅ OCO ثبت شد | {symbol} SL={sl} TP={tp}")
    except Exception as e:
        log(f"⚠️ OCO ثبت نشد ({e}) — پایش نرم‌افزاری")

    return {"symbol": symbol, "side": side, "qty": qty, "entry": fill_price,
            "sl": sl, "tp": tp, "opened_at": str(datetime.now()),
            "order_id": order["orderId"]}


# ---------- چرخه ----------

def run_cycle(client):
    state = load_state()

    if state["trades"]:
        manage_open_trades(client, state)

    capital = float([b for b in client.get_account()["balances"]
                     if b["asset"] == "USDT"][0]["free"])
    daily = today_pnl(state)

    if daily <= -capital * DAILY_LOSS_LIMIT:
        log(f"🛑 سقف زیان روزانه رسید — توقف موقت")
        save_state(state); return

    for symbol in WATCH_SYMBOLS:
        try:
            if any(t["symbol"] == symbol for t in state["trades"]):
                continue
            a = analyze(symbol, client)
            if a["signal"] == "صبر": continue
            side = "BUY" if a["signal"] == "خرید" else "SELL"
            trade = open_trade(client, symbol, side, a["price"], capital)
            if trade:
                state["trades"].append(trade)
                log(f"🎯 {side} باز شد | {symbol} qty={trade['qty']} entry={trade['entry']}")
        except Exception as e:
            log(f"❌ خطا در {symbol}: {e}")

    save_state(state)
    log(f"📊 P&L امروز={today_pnl(state):.4f} | باز={len(state['trades'])} | تاریخچه={len(state['history'])}")


# ---------- Kill Switch ----------

def stop_handler(signum, frame):
    log("🛑 Kill Switch فعال شد — خروج")
    sys.exit(0)

signal.signal(signal.SIGINT, stop_handler)
signal.signal(signal.SIGTERM, stop_handler)


# ---------- main ----------

def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ اجرا کن: pip install python-binance"); return

    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 سیستم دنا شروع شد")

    while True:
        if os.path.exists(KILL_FILE):
            log("🛑 فایل STOP دیده شد — توقف اضطراری")
            break
        try:
            run_cycle(client)
        except Exception as e:
            log(f"❌ خطای چرخه: {e}")
        log(f"⏳ انتظار {CYCLE_SECONDS} ثانیه...\n")
        time.sleep(CYCLE_SECONDS)

    log("✅ سیستم متوقف شد")


if __name__ == "__main__":
    main()
