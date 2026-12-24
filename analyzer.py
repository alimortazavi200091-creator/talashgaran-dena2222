# ==========================================
# دنا - قدم ۱۲: ربات تحلیل‌گر حرفه‌ای
# ==========================================
#
# 📘 توضیحات تکمیلی
# ==========================================
#
# 🎯 هدف:
#     تحلیل‌گر مستقل که بازار را رصد می‌کند، ۱۵+ اندیکاتور را
#     محاسبه می‌کند، الگوهای کندلی را تشخیص می‌دهد، و برای هر
#     فرصت یک «سیگنال با امتیاز اعتماد» تولید می‌کند.
#
# 🔑 نکات کلیدی:
#     1) خروجی: فایل signals.json — معامله‌گر این را می‌خواند.
#     2) هر سیگنال شامل: نماد، جهت، قیمت، SL، TP، امتیاز (0-100)،
#        دلیل (کدام اندیکاتورها تأیید کردند).
#     3) امتیازدهی: هر اندیکاتور وزن دارد؛ مجموع وزن‌ها = امتیاز.
#     4) فقط سیگنال با امتیاز ≥ MIN_SCORE ذخیره می‌شود.
#     5) تشخیص الگو: Engulfing، Hammer، Doji، Three Soldiers.
#     6) بدون اجرای سفارش — فقط تحلیل و تولید سیگنال.
#
# ⚙️ پارامترها:
#     - MIN_SCORE: حداقل امتیاز برای سیگنال معتبر (پیش‌فرض 60)
#     - TIMEFRAME: تایم‌فریم تحلیل (15m)
#     - WATCH_SYMBOLS: جفت‌ارزهای رصد
#     - ANALYZE_INTERVAL: هر چند ثانیه تحلیل کن
#
# ⚠️ هشدارها:
#     - امتیاز ۸۰ یعنی «شرایط خوب»، نه «تضمین سود».
#     - هیچ تحلیلی ۱۰۰٪ درست نیست.
#     - حتماً باید معامله‌گر قوانین ریسک را جدا اعمال کند.
#
# ▶️ اجرا:
#     python analyzer.py
#     خروجی زنده در ترمینال + ذخیره در signals.json
#
# 🔗 قدم بعدی:
#     قدم ۱۳ = ربات معامله‌گر که signals.json را می‌خواند و اجرا می‌کند.
# ==========================================


import json, os, time
from datetime import datetime, timedelta

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
TIMEFRAME = "15m"
LIMIT = 200                # ۲۰۰ کندل برای اندیکاتورهای بلندمدت
ANALYZE_INTERVAL = 60      # هر ۶۰ ثانیه تحلیل کن
MIN_SCORE = 60             # حداقل امتیاز برای ذخیره سیگنال

SIGNALS_FILE = "signals.json"
ANALYZER_LOG = "analyzer_log.txt"


# ===== Utils =====

def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(ANALYZER_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def sma(p, n): return sum(p[-n:]) / n

def ema_series(p, per):
    k = 2 / (per + 1); e = p[0]; out = [e]
    for x in p[1:]: e = x * k + e * (1 - k); out.append(e)
    return out

def ema(p, per): return ema_series(p, per)[-1]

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
    return m[-1], ema_series(m, 9)[-1], m

def bollinger(c, per=20, std_mult=2):
    ma = sma(c, per)
    var = sum((x - ma) ** 2 for x in c[-per:]) / per
    sd = var ** 0.5
    return ma + std_mult * sd, ma, ma - std_mult * sd

def atr(highs, lows, closes, per=14):
    trs = []
    for i in range(1, len(closes)):
        tr = max(highs[i] - lows[i],
                 abs(highs[i] - closes[i - 1]),
                 abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    return sum(trs[-per:]) / per

def stoch(highs, lows, closes, k=14, d=3):
    hh = max(highs[-k:]); ll = min(lows[-k:])
    if hh == ll: return 50, 50
    k_val = (closes[-1] - ll) / (hh - ll) * 100
    # K-Smooth ساده
    ks = []
    for i in range(-d, 0):
        h = max(highs[i - k + 1:i + 1]); l = min(lows[i - k + 1:i + 1])
        if h == l: ks.append(50)
        else: ks.append((closes[i] - l) / (h - l) * 100)
    return k_val, sum(ks) / len(ks)


# ===== تشخیص الگوهای کندلی =====

def detect_patterns(klines):
    """آخرین ۳ کندل را بررسی می‌کند"""
    if len(klines) < 3: return []
    o, h, l, c = [], [], [], []
    for k in klines[-3:]:
        o.append(float(k[1])); h.append(float(k[2]))
        l.append(float(k[3])); c.append(float(k[4]))

    patterns = []
    # ۱) Engulfing
    body_prev = abs(c[1] - o[1]); body_curr = abs(c[2] - o[2])
    if body_curr > body_prev * 1.5:
        if c[2] > o[2] and c[1] < o[1] and c[2] > o[1] and o[2] < c[1]:
            patterns.append(("Bullish Engulfing", "buy"))
        if c[2] < o[2] and c[1] > o[1] and c[2] < o[1] and o[2] > c[1]:
            patterns.append(("Bearish Engulfing", "sell"))

    # ۲) Hammer
    body = abs(c[2] - o[2])
    lower = min(c[2], o[2]) - l[2]
    upper = h[2] - max(c[2], o[2])
    if body > 0 and lower > body * 2 and upper < body * 0.5:
        patterns.append(("Hammer", "buy"))
    if body > 0 and upper > body * 2 and lower < body * 0.5:
        patterns.append(("Shooting Star", "sell"))

    # ۳) Doji
    if body < (h[2] - l[2]) * 0.1:
        patterns.append(("Doji", "neutral"))

    # ۴) Three White Soldiers
    if all(c[i] > o[i] for i in [0, 1, 2]) and c[2] > c[1] > c[0]:
        patterns.append(("Three White Soldiers", "buy"))
    if all(c[i] < o[i] for i in [0, 1, 2]) and c[2] < c[1] < c[0]:
        patterns.append(("Three Black Crows", "sell"))

    return patterns


# ===== موتور تحلیل با امتیازدهی =====

def analyze_symbol(symbol, client):
    """تحلیل کامل یک نماد و برگرداندن سیگنال با امتیاز"""
    kl = client.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in kl]
    highs  = [float(k[2]) for k in kl]
    lows   = [float(k[3]) for k in kl]
    price = closes[-1]

    # ---- محاسبه اندیکاتورها ----
    ma20 = sma(closes, 20)
    ma50 = sma(closes, 50)
    ma200 = sma(closes, 200)
    r = rsi(closes)
    m, s, m_hist = macd(closes)
    bb_up, bb_mid, bb_low = bollinger(closes)
    atr_val = atr(highs, lows, closes)
    stoch_k, stoch_d = stoch(highs, lows, closes)
    patterns = detect_patterns(kl)

    # ---- امتیازدهی خرید ----
    buy_score = 0
    buy_reasons = []

    # روند کلی: قیمت بالای MA200
    if price > ma200:
        buy_score += 15; buy_reasons.append("قیمت بالای MA200")

    # تقاطع MA20 و MA50 (Golden Cross)
    if ma20 > ma50 and price > ma20:
        buy_score += 15; buy_reasons.append("MA20 بالای MA50")

    # RSI
    if 30 <= r <= 50:
        buy_score += 15; buy_reasons.append(f"RSI={r:.1f} در محدوده خرید")
    elif r < 30:
        buy_score += 20; buy_reasons.append(f"RSI={r:.1f} اشباع فروش")

    # MACD
    if m > s and m_hist[-1] > m_hist[-2]:
        buy_score += 10; buy_reasons.append("MACD صعودی")

    # بولینگر
    if price <= bb_low * 1.01:
        buy_score += 10; buy_reasons.append("قیمت نزدیک باند پایین")

    # استوکاستیک
    if stoch_k < 20 and stoch_k > stoch_d:
        buy_score += 10; buy_reasons.append("Stochastic اشباع فروش")

    # الگوها
    for pat, direction in patterns:
        if direction == "buy":
            buy_score += 5; buy_reasons.append(f"الگو: {pat}")

    # ---- امتیازدهی فروش ----
    sell_score = 0
    sell_reasons = []

    if price < ma200:
        sell_score += 15; sell_reasons.append("قیمت زیر MA200")
    if ma20 < ma50 and price < ma20:
        sell_score += 15; sell_reasons.append("MA20 زیر MA50")
    if 50 <= r <= 70:
        sell_score += 15; sell_reasons.append(f"RSI={r:.1f} در محدوده فروش")
    elif r > 70:
        sell_score += 20; sell_reasons.append(f"RSI={r:.1f} اشباع خرید")
    if m < s and m_hist[-1] < m_hist[-2]:
        sell_score += 10; sell_reasons.append("MACD نزولی")
    if price >= bb_up * 0.99:
        sell_score += 10; sell_reasons.append("قیمت نزدیک باند بالا")
    if stoch_k > 80 and stoch_k < stoch_d:
        sell_score += 10; sell_reasons.append("Stochastic اشباع خرید")
    for pat, direction in patterns:
        if direction == "sell":
            sell_score += 5; sell_reasons.append(f"الگو: {pat}")

    # ---- تصمیم نهایی ----
    if buy_score >= sell_score and buy_score >= MIN_SCORE:
        return {
            "symbol": symbol, "side": "BUY",
            "score": buy_score, "price": price,
            "reasons": buy_reasons,
            "indicators": {
                "rsi": round(r, 2), "ma20": round(ma20, 2),
                "ma50": round(ma50, 2), "ma200": round(ma200, 2),
                "macd": round(m, 4), "macd_signal": round(s, 4),
                "atr": round(atr_val, 2),
                "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
            },
            "patterns": [p[0] for p in patterns],
            "atr": atr_val,
            "timestamp": datetime.now().isoformat()
        }
    elif sell_score > buy_score and sell_score >= MIN_SCORE:
        return {
            "symbol": symbol, "side": "SELL",
            "score": sell_score, "price": price,
            "reasons": sell_reasons,
            "indicators": {
                "rsi": round(r, 2), "ma20": round(ma20, 2),
                "ma50": round(ma50, 2), "ma200": round(ma200, 2),
                "macd": round(m, 4), "macd_signal": round(s, 4),
                "atr": round(atr_val, 2),
                "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
            },
            "patterns": [p[0] for p in patterns],
            "atr": atr_val,
            "timestamp": datetime.now().isoformat()
        }

    return None


# ===== ذخیره سیگنال‌ها =====

def load_signals():
    if os.path.exists(SIGNALS_FILE):
        try: return json.load(open(SIGNALS_FILE))
        except: pass
    return {"signals": [], "last_update": ""}

def save_signals(data):
    tmp = SIGNALS_FILE + ".tmp"
    json.dump(data, open(tmp, "w"), ensure_ascii=False, indent=2)
    os.replace(tmp, SIGNALS_FILE)


# ===== حلقه اصلی =====

def run_analysis(client):
    new_signals = []
    for symbol in WATCH_SYMBOLS:
        try:
            sig = analyze_symbol(symbol, client)
            if sig:
                new_signals.append(sig)
                log(f"🎯 {symbol} {sig['side']} | امتیاز={sig['score']} | "
                    f"قیمت={sig['price']}")
                log(f"   دلایل: {', '.join(sig['reasons'][:3])}")
            else:
                log(f"⏸️ {symbol}: سیگنال معتبر نیست")
        except Exception as e:
            log(f"❌ {symbol}: {e}")

    # ذخیره سیگنال‌های جدید (سیگنال‌های قدیمی‌تر از ۱۰ دقیقه حذف)
    data = load_signals()
    cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
    data["signals"] = [s for s in data["signals"] if s["timestamp"] > cutoff]
    data["signals"].extend(new_signals)
    data["last_update"] = datetime.now().isoformat()
    save_signals(data)

    return new_signals


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 ربات تحلیل‌گر دنا شروع شد")
    log(f"📊 نمادها: {WATCH_SYMBOLS} | تایم‌فریم: {TIMEFRAME} | حداقل امتیاز: {MIN_SCORE}")

    while True:
        if os.path.exists("STOP"):
            log("🛑 STOP file — توقف تحلیل‌گر")
            break
        try:
            log("─" * 40)
            log("🔍 شروع دور تحلیل...")
            sigs = run_analysis(client)
            log(f"✅ {len(sigs)} سیگنال معتبر تولید شد")
        except Exception as e:
            log(f"❌ خطا: {e}")
        log(f"⏳ انتظار {ANALYZE_INTERVAL} ثانیه...")
        for _ in range(ANALYZE_INTERVAL):
            if os.path.exists("STOP"): break
            time.sleep(1)


if __name__ == "__main__":
    main()
