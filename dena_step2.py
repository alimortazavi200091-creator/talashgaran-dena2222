# ==========================================
# دنا - قدم ۲: تحلیل بازار و تولید سیگنال
# ==========================================

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TIMEFRAME = "15m"   # تایم‌فریم کندل‌ها
LIMIT = 100         # تعداد کندل برای تحلیل


# ---------- ابزارهای محاسبه ----------

def sma(prices, n):
    return sum(prices[-n:]) / n


def ema_series(prices, period):
    k = 2 / (period + 1)
    e = prices[0]
    out = [e]
    for p in prices[1:]:
        e = p * k + e * (1 - k)
        out.append(e)
    return out


def rsi(closes, period=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    avg_g = sum(gains[-period:]) / period
    avg_l = sum(losses[-period:]) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100 - (100 / (1 + rs))


def macd(closes):
    e12 = ema_series(closes, 12)
    e26 = ema_series(closes, 26)
    macd_line = [a - b for a, b in zip(e12, e26)]
    signal = ema_series(macd_line, 9)
    return macd_line[-1], signal[-1]


# ---------- تحلیل ----------

def analyze(symbol, client):
    klines = client.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in klines]
    price = closes[-1]

    ma20 = sma(closes, 20)
    ma50 = sma(closes, 50)
    r = rsi(closes)
    m_line, s_line = macd(closes)

    # تشخیص روند
    if price > ma50 and ma20 > ma50:
        trend = "صعودی"
    elif price < ma50 and ma20 < ma50:
        trend = "نزولی"
    else:
        trend = "خنثی"

    # سیگنال
    signal = "صبر"
    if trend == "صعودی" and (r < 40 or m_line > s_line and r < 60):
        signal = "خرید"
    elif trend == "نزولی" and (r > 60 or m_line < s_line and r > 40):
        signal = "فروش"

    print(f"\n━━━ {symbol} ━━━")
    print(f"💰 قیمت:       {price}")
    print(f"📈 MA20:       {ma20:.2f}")
    print(f"📈 MA50:       {ma50:.2f}")
    print(f"📊 RSI:        {r:.2f}")
    print(f"📉 MACD:       {m_line:.4f}  /  Signal: {s_line:.4f}")
    print(f"🧭 روند:       {trend}")
    print(f"🎯 سیگنال:     {signal}")

    return {"symbol": symbol, "price": price, "trend": trend, "signal": signal}


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ اجرا کن: pip install python-binance")
        return

    if "کلید_واقعی" in API_KEY:
        print("❌ اول API_KEY و API_SECRET را جایگزین کن")
        return

    client = Client(API_KEY, API_SECRET, testnet=True)
    print(f"🔍 تحلیل {len(WATCH_SYMBOLS)} جفت‌ارز در تایم‌فریم {TIMEFRAME}...")

    for s in WATCH_SYMBOLS:
        try:
            analyze(s, client)
        except Exception as e:
            print(f"❌ خطا در {s}: {e}")

    print("\n✅ پایان تحلیل.")


if __name__ == "__main__":
    main()
