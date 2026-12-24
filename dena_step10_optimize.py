# ==========================================
# دنا - قدم ۱۰: بک‌تست پیشرفته + بهینه‌سازی پارامترها
# ==========================================
#
# 📘 توضیحات تکمیلی (قابل کپی همراه کد)
# ==========================================
#
# 🎯 هدف:
#     پیدا کردن بهترین ترکیب پارامترها (RSI، MA، SL/TP، تایم‌فریم) که
#     بیشترین سود و کمترین Drawdown را روی داده گذشته می‌دهد.
#
# 🔑 نکات کلیدی:
#     1) به‌جای یک بک‌تست، صدها ترکیب را تست می‌کند (Grid Search).
#     2) معیار انتخاب: Sharpe-like Score = Return / Max Drawdown.
#     3) بهترین ترکیب در best_params.json ذخیره می‌شود.
#     4) نتایج در optimize_results.csv ریخته می‌شود (برای اکسل).
#     5) قانون ۱٪ ریسک در همه تست‌ها رعایت می‌شود.
#
# ⚙️ پارامترهای قابل بهینه‌سازی:
#     - RSI_BUY: سطح خرید (پیش‌فرض 40) → 30, 35, 40, 45
#     - RSI_SELL: سطح فروش (پیش‌فرض 60) → 55, 60, 65, 70
#     - STOP_LOSS_PCT: 0.01, 0.015, 0.02, 0.025, 0.03
#     - TAKE_PROFIT_PCT: 0.02, 0.03, 0.04, 0.05, 0.06
#     - TIMEFRAME: 5m, 15m, 1h, 4h
#
# ⚠️ هشدارها:
#     - بک‌تست = گذشته. آینده همیشه مثل گذشته نیست!
#     - اگر تعداد معاملات کمتر از ۳۰ شد، نتیجه قابل اعتماد نیست.
#     - از Overfitting بپرهیز: پارامتری که فقط روی گذشته خوب است،
#       ممکن است در آینده بد باشد. بهترین نتیجه را با احتیاط استفاده کن.
#     - قبل از تغییر پارامترهای نسخه واقعی، حتماً چند روز روی Testnet تست کن.
#
# ▶️ نحوه اجرا:
#     python dena_step10_optimize.py
#     خروجی: جدول بهترین ترکیب‌ها + فایل‌های best_params.json و results.csv
#
# 🔗 ارتباط با قدم بعدی:
#     قدم ۱۱ = اعمال بهترین پارامترها روی سیستم اصلی + مانیتورینگ پیشرفته
# ==========================================


import json, itertools, csv
from datetime import datetime, timedelta

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

SYMBOL = "BTCUSDT"
DAYS_BACK = 60           # ۶۰ روز داده (بیشتر = دقیق‌تر ولی کندتر)
INITIAL_CAPITAL = 10000
RISK_PER_TRADE = 0.01    # قانون قطعی ۱٪

# ===== شبکه پارامترها =====
GRID = {
    "TIMEFRAME":       ["15m", "1h", "4h"],
    "RSI_BUY":         [30, 35, 40, 45],
    "RSI_SELL":        [55, 60, 65, 70],
    "STOP_LOSS_PCT":   [0.015, 0.02, 0.025, 0.03],
    "TAKE_PROFIT_PCT": [0.03, 0.04, 0.05, 0.06],
}


# ===== اندیکاتورها =====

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


# ===== دریافت داده =====

def fetch_klines(client, symbol, timeframe, days):
    start = (datetime.utcnow() - timedelta(days=days)).strftime("%d %b %Y")
    kl = client.get_historical_klines(symbol, timeframe, start)
    return [(int(k[0]), float(k[2]), float(k[3]), float(k[4])) for k in kl]


# ===== سیگنال =====

def signal_at(closes, rsi_buy, rsi_sell):
    if len(closes) < 60: return "صبر"
    ma20, ma50 = sma(closes, 20), sma(closes, 50)
    r = rsi(closes)
    m, s = macd(closes)
    price = closes[-1]
    if price > ma50 and ma20 > ma50 and (r < rsi_buy or (m > s and r < rsi_sell)):
        return "خرید"
    if price < ma50 and ma20 < ma50 and (r > rsi_sell or (m < s and r > rsi_buy)):
        return "فروش"
    return "صبر"


# ===== بک‌تست یک ترکیب =====

def backtest_one(klines, sl_pct, tp_pct, rsi_buy, rsi_sell):
    closes = []
    capital = INITIAL_CAPITAL
    peak = capital
    max_dd = 0
    trades = []
    position = None

    for i, (t, hi, lo, close) in enumerate(klines):
        closes.append(close)
        if i < 60: continue

        # مدیریت پوزیشن باز
        if position:
            entry, side, qty = position["entry"], position["side"], position["qty"]
            sl, tp = position["sl"], position["tp"]
            hit_sl = (lo <= sl) if side == "BUY" else (hi >= sl)
            hit_tp = (hi >= tp) if side == "BUY" else (lo <= tp)
            if hit_sl or hit_tp:
                exit_price = sl if hit_sl else tp
                pnl = (exit_price - entry) * qty if side == "BUY" else (entry - exit_price) * qty
                capital += pnl
                trades.append(pnl)
                if capital > peak: peak = capital
                dd = (peak - capital) / peak * 100 if peak else 0
                if dd > max_dd: max_dd = dd
                position = None

        # ورود جدید
        if not position:
            sig = signal_at(closes, rsi_buy, rsi_sell)
            if sig in ("خرید", "فروش"):
                side = "BUY" if sig == "خرید" else "SELL"
                entry = close
                if side == "BUY":
                    sl, tp = entry * (1 - sl_pct), entry * (1 + tp_pct)
                else:
                    sl, tp = entry * (1 + sl_pct), entry * (1 - tp_pct)
                risk_amt = capital * RISK_PER_TRADE
                per_risk = abs(entry - sl)
                qty = risk_amt / per_risk if per_risk else 0
                position = {"side": side, "entry": entry, "qty": qty, "sl": sl, "tp": tp}

    # بستن آخرین پوزیشن
    if position:
        last = closes[-1]
        pnl = (last - position["entry"]) * position["qty"] if position["side"] == "BUY" \
              else (position["entry"] - last) * position["qty"]
        capital += pnl
        trades.append(pnl)

    return capital, trades, max_dd


# ===== ارزیابی =====

def evaluate(capital, trades, max_dd):
    if not trades:
        return {"return_pct": 0, "win_rate": 0, "n_trades": 0,
                "max_dd": 0, "score": -9999}
    wins = [t for t in trades if t > 0]
    wr = len(wins) / len(trades) * 100
    ret_pct = (capital - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100
    score = ret_pct / max(max_dd, 0.01)   # Return / Drawdown
    return {"return_pct": round(ret_pct, 2), "win_rate": round(wr, 1),
            "n_trades": len(trades), "max_dd": round(max_dd, 2),
            "score": round(score, 3)}


# ===== main =====

def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)

    # کش داده برای هر تایم‌فریم (یک بار بگیر، چند بار استفاده کن)
    print(f"📥 دریافت داده {DAYS_BACK} روزه...")
    cache = {}
    for tf in GRID["TIMEFRAME"]:
        print(f"   {tf}...")
        cache[tf] = fetch_klines(client, SYMBOL, tf, DAYS_BACK)
        print(f"   ✅ {len(cache[tf])} کندل")

    # تولید همه ترکیب‌ها
    keys = list(GRID.keys())
    combos = list(itertools.product(*[GRID[k] for k in keys]))
    total = len(combos)
    print(f"\n🔬 تست {total} ترکیب...\n")

    results = []
    for idx, values in enumerate(combos, 1):
        params = dict(zip(keys, values))
        kl = cache[params["TIMEFRAME"]]
        if len(kl) < 100:
            continue

        capital, trades, max_dd = backtest_one(
            kl, params["STOP_LOSS_PCT"], params["TAKE_PROFIT_PCT"],
            params["RSI_BUY"], params["RSI_SELL"]
        )
        ev = evaluate(capital, trades, max_dd)

        # فیلتر: حداقل ۳۰ معامله برای اعتبار
        if ev["n_trades"] < 30:
            continue

        results.append({**params, **ev})

        if idx % 10 == 0 or idx == total:
            print(f"   [{idx}/{total}] بهترین تا الان: "
                  f"score={max([r['score'] for r in results], default=0)}")

    if not results:
        print("❌ هیچ ترکیب معتبری پیدا نشد (تعداد معاملات کم بود)")
        return

    # مرتب‌سازی بر اساس score
    results.sort(key=lambda r: r["score"], reverse=True)

    print("\n══════ ۱۰ ترکیب برتر ══════")
    print(f"{'TF':<5} {'RSI_B':<6} {'RSI_S':<6} {'SL%':<6} {'TP%':<6} "
          f"{'بازده%':<8} {'وین%':<7} {'تعداد':<6} {'DD%':<6} {'امتیاز':<7}")
    for r in results[:10]:
        print(f"{r['TIMEFRAME']:<5} {r['RSI_BUY']:<6} {r['RSI_SELL']:<6} "
              f"{r['STOP_LOSS_PCT']*100:<6.1f} {r['TAKE_PROFIT_PCT']*100:<6.1f} "
              f"{r['return_pct']:<8} {r['win_rate']:<7} {r['n_trades']:<6} "
              f"{r['max_dd']:<6} {r['score']:<7}")

    # ذخیره بهترین
    best = results[0]
    with open("best_params.json", "w") as f:
        json.dump(best, f, indent=2, ensure_ascii=False)
    print(f"\n💾 بهترین در best_params.json:")
    print(json.dumps(best, indent=2, ensure_ascii=False))

    # ذخیره همه
    with open("optimize_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=results[0].keys())
        w.writeheader()
        w.writerows(results)
    print(f"\n📁 همه {len(results)} نتیجه در optimize_results.csv")


if __name__ == "__main__":
    main()
