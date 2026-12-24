# ==========================================
# دنا - قدم ۱۳: ربات معامله‌گر حرفه‌ای
# ==========================================
# 📘 این ربات signals.json را می‌خواند و بر اساس آن معامله می‌کند.
#    - قانون قطعی ۱٪ ریسک
#    - SL/TP خودکار (OCO سمت صرافی)
#    - مدیریت معاملات باز
#    - سقف زیان روزانه
#    - جلوگیری از سفارش تکراری
#    - فقط سیگنال‌های تازه (کمتر از ۲ دقیقه) را می‌پذیرد
# ==========================================

import json, os, time
from datetime import datetime, date, timedelta

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

RISK_PER_TRADE = 0.01
DAILY_LOSS_LIMIT = 0.03
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04
MIN_SCORE = 60
MAX_SIGNAL_AGE_SEC = 120     # سیگنال قدیمی‌تر از ۲ دقیقه را رد کن
CYCLE_SECONDS = 15

SIGNALS_FILE = "signals.json"
STATE_FILE   = "trader_state.json"
TRADER_LOG   = "trader_log.txt"


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(TRADER_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def load_json(path, default):
    if os.path.exists(path):
        try: return json.load(open(path))
        except: pass
    return default

def save_json(path, data):
    tmp = path + ".tmp"
    json.dump(data, open(tmp, "w"), ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)

def add_pnl(state, amt):
    k = str(date.today())
    state["daily_pnl"][k] = state["daily_pnl"].get(k, 0.0) + amt

def calc_qty(capital, entry, sl):
    risk_amount = capital * RISK_PER_TRADE
    per_unit = abs(entry - sl)
    if per_unit <= 0: return 0
    return round(risk_amount / per_unit, 6)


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
                    client.create_order(symbol=t["symbol"], side=opp,
                                        type="MARKET", quantity=qty)
                except Exception as e:
                    log(f"⚠️ بستن {t['symbol']}: {e}")
                pnl = (price - entry) * qty if side == "BUY" else (entry - price) * qty
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": reason, "pnl": round(pnl, 4)})
                state["history"].append(t)
                log(f"✅ {t['symbol']} ({reason}) | PnL={pnl:.4f}")
            else:
                still_open.append(t)
        except Exception as e:
            log(f"❌ {t['symbol']}: {e}"); still_open.append(t)
    state["trades"] = still_open


def open_trade(client, sig, capital):
    symbol = sig["symbol"]
    side = sig["side"]
    entry = float(sig["price"])

    if side == "BUY":
        sl = round(entry * (1 - STOP_LOSS_PCT), 2)
        tp = round(entry * (1 + TAKE_PROFIT_PCT), 2)
    else:
        sl = round(entry * (1 + STOP_LOSS_PCT), 2)
        tp = round(entry * (1 - TAKE_PROFIT_PCT), 2)

    qty = calc_qty(capital, entry, sl)
    if qty <= 0:
        log(f"⚠️ {symbol}: حجم صفر"); return None

    order = client.create_order(symbol=symbol, side=side,
                                type="MARKET", quantity=qty)
    fill = float(order.get("fills", [{}])[0].get("price", entry))

    opp = "SELL" if side == "BUY" else "BUY"
    try:
        client.create_oco_order(
            symbol=symbol, side=opp, quantity=qty,
            price=str(tp), stopPrice=str(sl),
            stopLimitPrice=str(sl), stopLimitTimeInForce="GTC")
        log(f"✅ OCO | {symbol} SL={sl} TP={tp}")
    except Exception as e:
        log(f"⚠️ OCO: {e} — پایش نرم‌افزاری")

    return {
        "symbol": symbol, "side": side, "qty": qty, "entry": fill,
        "sl": sl, "tp": tp, "score": sig["score"],
        "reasons": sig["reasons"],
        "opened_at": str(datetime.now()), "order_id": order["orderId"]
    }


def consume_signals(client, state, capital):
    data = load_json(SIGNALS_FILE, {"signals": []})
    now = datetime.now()
    used_ids = set(state.get("used_signal_ids", []))

    for sig in data.get("signals", []):
        try:
            # فیلتر ۱: امتیاز کافی
            if sig["score"] < MIN_SCORE:
                continue
            # فیلتر ۲: تازگی
            age = (now - datetime.fromisoformat(sig["timestamp"])).total_seconds()
            if age > MAX_SIGNAL_AGE_SEC:
                continue
            # فیلتر ۳: تکراری نباشد
            sid = f"{sig['symbol']}_{sig['timestamp']}"
            if sid in used_ids:
                continue
            # فیلتر ۴: روی این نماد معامله باز نباشد
            if any(t["symbol"] == sig["symbol"] for t in state["trades"]):
                continue

            trade = open_trade(client, sig, capital)
            if trade:
                state["trades"].append(trade)
                used_ids.add(sid)
                log(f"🎯 {sig['side']} | {sig['symbol']} | امتیاز={sig['score']}")
        except Exception as e:
            log(f"❌ پردازش سیگنال: {e}")

    state["used_signal_ids"] = list(used_ids)[-200:]


def run_cycle(client):
    state = load_json(STATE_FILE,
        {"trades": [], "history": [], "daily_pnl": {}, "used_signal_ids": []})

    # ۱) مدیریت معاملات باز
    if state["trades"]:
        manage_open_trades(client, state)

    # ۲) سرمایه
    try:
        capital = float([b for b in client.get_account()["balances"]
                         if b["asset"] == "USDT"][0]["free"])
    except Exception:
        capital = 0

    # ۳) سقف زیان
    if today_pnl(state) <= -capital * DAILY_LOSS_LIMIT:
        log("🛑 سقف زیان روزانه — معامله جدید نه")
        save_json(STATE_FILE, state); return

    # ۴) مصرف سیگنال‌های تازه
    consume_signals(client, state, capital)

    save_json(STATE_FILE, state)
    log(f"📊 P&L امروز={today_pnl(state):.4f} | باز={len(state['trades'])} "
        f"| تاریخچه={len(state['history'])} | سرمایه={capital:.2f}")


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 ربات معامله‌گر دنا شروع شد")
    log(f"📊 حداقل امتیاز={MIN_SCORE} | ریسک={RISK_PER_TRADE*100}% | "
        f"چرخه={CYCLE_SECONDS}s")

    while True:
        if os.path.exists("STOP"):
            log("🛑 STOP file — توقف معامله‌گر")
            break
        try:
            run_cycle(client)
        except Exception as e:
            log(f"❌ چرخه: {e}")
        for _ in range(CYCLE_SECONDS):
            if os.path.exists("STOP"): break
            time.sleep(1)


if __name__ == "__main__":
    main()
