# ==========================================
# دنا - قدم ۷: بک‌تست استراتژی روی داده گذشته
# ==========================================

from datetime import datetime

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

SYMBOL = "BTCUSDT"
TIMEFRAME = "15m"
DAYS_BACK = 30              # چند روز گذشته
RISK_PER_TRADE = 0.01       # ۱٪ قانون قطعی
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04
INITIAL_CAPITAL = 10000     # سرمایه فرضی


# ---------- اندیکاتورها ----------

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


# ---------- دریافت داده ----------

def fetch_klines(client, symbol, days):
    from datetime import timedelta
    start = (datetime.utcnow() - timedelta(days=days)).strftime("%d %b %Y")
    kl = client.get_historical_klines(symbol, TIMEFRAME, start)
    return [(int(k[0]), float(k[2]), float(k[3]), float(k[4])) for k in kl]
    # (time, high, low, close)


# ---------- شبیه‌سازی ----------

def signal_at(closes):
    if len(closes) < 60: return "صبر"
    ma20 = sma(closes, 20)
    ma50 = sma(closes, 50)
    r = rsi(closes)
    m, s = macd(closes)
    price = closes[-1]
    if price > ma50 and ma20 > ma50 and (r < 40 or (m > s and r < 60)):
        return "خرید"
    if price < ma50 and ma20 < ma50 and (r > 60 or (m < s and r > 40)):
        return "فروش"
    return "صبر"


def backtest(klines, capital):
    closes = []
    trades = []
    position = None   # dict

    for i, (t, hi, lo, close) in enumerate(klines):
        closes.append(close)
        if i < 60: continue

        # اگر پوزیشن باز است، چک کن TP/SL زده
        if position:
            entry = position["entry"]
            side = position["side"]
            qty = position["qty"]
            sl = position["sl"]
            tp = position["tp"]

            hit_sl = (lo <= sl) if side == "BUY" else (hi >= sl)
            hit_tp = (hi >= tp) if side == "BUY" else (lo <= tp)

            if hit_sl or hit_tp:
                reason = "SL" if hit_sl else "TP"
                exit_price = sl if hit_sl else tp
                pnl = (exit_price - entry) * qty if side == "BUY" else (entry - exit_price) * qty
                capital += pnl
                trades.append({"time": t, "side": side, "entry": entry,
                               "exit": exit_price, "pnl": pnl, "reason": reason})
                position = None

        # اگر پوزیشن نداریم، دنبال سیگنال
        if not position:
            sig = signal_at(closes)
            if sig in ("خرید", "فروش"):
                side = "BUY" if sig == "خرید" else "SELL"
                entry = close
                if side == "BUY":
                    sl = entry * (1 - STOP_LOSS_PCT)
                    tp = entry * (1 + TAKE_PROFIT_PCT)
                else:
                    sl = entry * (1 + STOP_LOSS_PCT)
                    tp = entry * (1 - TAKE_PROFIT_PCT)
                risk_amount = capital * RISK_PER_TRADE
                per_unit_risk = abs(entry - sl)
                qty = risk_amount / per_unit_risk if per_unit_risk else 0
                position = {"side": side, "entry": entry, "qty": qty,
                            "sl": sl, "tp": tp, "opened": t}

    # بستن پوزیشن باز در پایان با آخرین قیمت
    if position:
        last = closes[-1]
        pnl = (last - position["entry"]) * position["qty"] if position["side"] == "BUY" \
              else (position["entry"] - last) * position["qty"]
        capital += pnl
        trades.append({"time": klines[-1][0], "side": position["side"],
                       "entry": position["entry"], "exit": last,
                       "pnl": pnl, "reason": "END"})

    return capital, trades


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ اجرا کن: pip install python-binance"); return

    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)

    print(f"📥 دریافت {DAYS_BACK} روز داده {SYMBOL} ({TIMEFRAME})...")
    klines = fetch_klines(client, SYMBOL, DAYS_BACK)
    print(f"✅ {len(klines)} کندل دریافت شد\n")

    capital, trades = backtest(klines, INITIAL_CAPITAL)

    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    total = sum(t["pnl"] for t in trades)
    ret_pct = (capital - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100

    print("═══════════ نتیجه بک‌تست ═══════════")
    print(f"💰 سرمایه اولیه:     {INITIAL_CAPITAL}")
    print(f"💰 سرمایه نهایی:     {capital:.2f}")
    print(f"📈 بازده:            {ret_pct:+.2f}%")
    print(f"📊 تعداد معاملات:    {len(trades)}")
    print(f"✅ سودده:            {len(wins)}")
    print(f"❌ زیان‌ده:           {len(losses)}")
    if trades:
        wr = len(wins) / len(trades) * 100
        print(f"🎯 وین‌ریت:           {wr:.1f}%")
    if losses:
        avg_loss = sum(t["pnl"] for t in losses) / len(losses)
        max_loss = min(t["pnl"] for t in losses)
        print(f"📉 میانگین زیان:     {avg_loss:.2f}")
        print(f"⚠️ بدترین معامله:    {max_loss:.2f}")
    if wins:
        avg_win = sum(t["pnl"] for t in wins) / len(wins)
        print(f"📈 میانگین سود:      {avg_win:.2f}")
    print(f"💵 مجموع P&L:        {total:.2f}")
    print("════════════════════════════════════\n")

    # ذخیره معاملات
    import json
    with open("backtest_trades.json", "w") as f:
        json.dump(trades, f, indent=2, ensure_ascii=False)
    print("📁 معاملات در backtest_trades.json ذخیره شد")


if __name__ == "__main__":
    main()
