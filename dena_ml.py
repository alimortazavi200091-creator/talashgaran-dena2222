# ==========================================
# دنا - قدم ۱۶: هوش مصنوعی واقعی (ML)
# ==========================================
# 📘 این فایل یک مدل یادگیری ماشین واقعی آموزش می‌دهد:
#    ۱) داده تاریخی می‌گیرد
#    ۲) ۲۵ ویژگی (feature) از اندیکاتورها می‌سازد
#    ۳) برچسب (label) می‌سازد: آیا قیمت ۴ کندل بعد بالا می‌رود؟
#    ۴) مدل RandomForest آموزش می‌دهد
#    ۵) دقت را روی داده تست (پیش‌بینی نشده) می‌سنجد
#    ۶) مدل را در dena_model.pkl ذخیره می‌کند
#    ۷) تابع predict() برای تحلیل‌گر فراهم می‌کند
#
# 📦 پیش‌نیاز (نصب کن):
#    pip install scikit-learn pandas numpy
#
# ▶️ اجرا برای آموزش:
#    python dena_ml.py train
#
# ▶️ اجرا برای پیش‌بینی یک نماد:
#    python dena_ml.py predict BTCUSDT
#
# ⚠️ هشدار: دقت ۵۵-۶۰٪ در بازار واقعی «خوب» است. بالاتر از ۷۰٪
#    معمولاً نشانه Overfitting است، نه هوش واقعی!
# ==========================================


import sys, os, json, pickle
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

SYMBOL = "BTCUSDT"
TIMEFRAME = "15m"
DAYS_BACK = 180              # ۶ ماه داده
FUTURE_CANDLES = 4           # پیش‌بینی ۴ کندل بعد (۱ ساعت در ۱۵m)
UP_THRESHOLD = 0.003         # حداقل ۰.۳٪ رشد برای برچسب «صعودی»
MODEL_FILE = "dena_model.pkl"
MIN_SAMPLES = 500            # حداقل نمونه برای آموزش


# ===== اندیکاتورها =====

def ema_series(p, per):
    k = 2 / (per + 1); e = p[0]; out = [e]
    for x in p[1:]: e = x * k + e * (1 - k); out.append(e)
    return out

def rsi(c, per=14):
    g, l = [], []
    for i in range(1, len(c)):
        d = c[i] - c[i-1]; g.append(max(d, 0)); l.append(max(-d, 0))
    ag = sum(g[-per:]) / per; al = sum(l[-per:]) / per
    if al == 0: return 100.0
    return 100 - (100 / (1 + ag / al))

def macd_vals(c):
    e12, e26 = ema_series(c, 12), ema_series(c, 26)
    m = [a-b for a, b in zip(e12, e26)]
    s = ema_series(m, 9)
    return m[-1], s[-1], m[-1] - s[-1]

def bollinger(c, per=20, sm=2):
    ma = sum(c[-per:]) / per
    var = sum((x-ma)**2 for x in c[-per:]) / per
    sd = var ** 0.5
    return ma + sm*sd, ma, ma - sm*sd

def atr(hi, lo, cl, per=14):
    trs = [max(hi[i]-lo[i], abs(hi[i]-cl[i-1]), abs(lo[i]-cl[i-1]))
           for i in range(1, len(cl))]
    return sum(trs[-per:]) / per

def stoch(hi, lo, cl, k=14):
    hh = max(hi[-k:]); ll = min(lo[-k:])
    if hh == ll: return 50
    return (cl[-1] - ll) / (hh - ll) * 100


# ===== ساخت ویژگی‌ها از یک ردیف کندل =====

def make_features(closes, highs, lows, volumes, idx):
    """۲۵ ویژگی از کندل idx به عقب"""
    if idx < 200:
        return None
    c = closes[:idx+1]
    h = highs[:idx+1]
    l = lows[:idx+1]
    v = volumes[:idx+1]
    price = c[-1]

    ma20 = sum(c[-20:]) / 20
    ma50 = sum(c[-50:]) / 50
    ma200 = sum(c[-200:]) / 200
    r = rsi(c)
    m, s, mh = macd_vals(c)
    bbu, bbm, bbl = bollinger(c)
    av = atr(h, l, c)
    sk = stoch(h, l, c)

    # بازده‌های قبلی
    ret1 = (c[-1] - c[-2]) / c[-2] if len(c) > 1 else 0
    ret3 = (c[-1] - c[-4]) / c[-4] if len(c) > 3 else 0
    ret5 = (c[-1] - c[-6]) / c[-6] if len(c) > 5 else 0
    ret10 = (c[-1] - c[-11]) / c[-11] if len(c) > 10 else 0

    # حجم نسبی
    vol_avg = sum(v[-20:]) / 20
    vol_ratio = v[-1] / vol_avg if vol_avg > 0 else 1

    # نوسان
    volatility = av / price if price > 0 else 0

    return [
        r,                                    # RSI
        m / price,                            # MACD نرمال‌شده
        s / price,                            # Signal نرمال‌شده
        mh / price,                           # MACD hist
        (price - ma20) / ma20,                # فاصله از MA20
        (price - ma50) / ma50,                # فاصله از MA50
        (price - ma200) / ma200,              # فاصله از MA200
        (ma20 - ma50) / ma50,                 # تقاطع MA
        (price - bbl) / (bbu - bbl + 1e-9),   # موقعیت در باند بولینگر (0-1)
        (bbu - bbl) / price,                  # پهنای باند
        sk / 100,                             # Stochastic نرمال‌شده
        volatility,                           # ATR نرمال‌شده
        ret1, ret3, ret5, ret10,              # بازده‌ها
        vol_ratio,                            # نسبت حجم
        1 if price > ma20 else 0,             # بالای MA20؟
        1 if ma20 > ma50 else 0,              # Golden Cross؟
        1 if price > ma200 else 0,            # روند بلندمدت
        1 if r > 70 else 0,                   # RSI اشباع خرید
        1 if r < 30 else 0,                   # RSI اشباع فروش
        (h[-1] - max(c[-1], 0)) / price if price > 0 else 0,  # سایه بالا
        (min(c[-1], c[-2]) - l[-1]) / price if price > 0 else 0,  # سایه پایین
        1 if c[-1] > c[-2] else 0,            # کندل صعودی؟
    ]


# ===== ساخت دیتاست =====

def build_dataset(klines):
    closes  = [float(k[4]) for k in klines]
    highs   = [float(k[2]) for k in klines]
    lows    = [float(k[3]) for k in klines]
    volumes = [float(k[5]) for k in klines]

    X, y = [], []
    n = len(closes)
    for i in range(200, n - FUTURE_CANDLES):
        f = make_features(closes, highs, lows, volumes, i)
        if f is None: continue
        future_price = closes[i + FUTURE_CANDLES]
        change = (future_price - closes[i]) / closes[i]
        if change > UP_THRESHOLD:
            label = 1   # صعودی
        elif change < -UP_THRESHOLD:
            label = 0   # نزولی
        else:
            continue    # خنثی — از آموزش حذف
        X.append(f)
        y.append(label)

    return np.array(X), np.array(y)


# ===== آموزش =====

def train():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)
    print(f"📥 دریافت {DAYS_BACK} روز داده {SYMBOL} ({TIMEFRAME})...")
    start = (datetime.utcnow() - timedelta(days=DAYS_BACK)).strftime("%d %b %Y")
    klines = client.get_historical_klines(SYMBOL, TIMEFRAME, start)
    print(f"✅ {len(klines)} کندل دریافت شد")

    print("🔧 ساخت دیتاست...")
    X, y = build_dataset(klines)
    print(f"✅ {len(X)} نمونه، {X.shape[1]} ویژگی")
    print(f"   توزیع برچسب: صعودی={sum(y)} | نزولی={len(y)-sum(y)}")

    if len(X) < MIN_SAMPLES:
        print(f"❌ نمونه کافی نیست (حداقل {MIN_SAMPLES})")
        return

    # تقسیم به train/test (۸۰/۲۰)
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, shuffle=False, random_state=42
    )

    print("🧠 آموزش مدل RandomForest...")
    model = RandomForestClassifier(
        n_estimators=100, max_depth=8,
        min_samples_leaf=20, random_state=42, n_jobs=-1
    )
    model.fit(X_tr, y_tr)

    # ارزیابی روی داده تست
    y_pred = model.predict(X_te)
    acc = accuracy_score(y_te, y_pred)
    print(f"\n📊 دقت روی داده تست: {acc*100:.2f}%")
    print(classification_report(y_te, y_pred, target_names=["نزولی", "صعودی"]))

    # ذخیره مدل
    with open(MODEL_FILE, "wb") as f:
        pickle.dump(model, f)
    print(f"💾 مدل در {MODEL_FILE} ذخیره شد")
    print("\n⚠️ یادآوری: دقت بین ۵۵-۶۰٪ در بازار واقعی «خوب» است.")
    print("   بالای ۷۰٪ معمولاً Overfitting است.")


# ===== پیش‌بینی زنده =====

_model_cache = None

def load_model():
    global _model_cache
    if _model_cache is None:
        if not os.path.exists(MODEL_FILE):
            return None
        with open(MODEL_FILE, "rb") as f:
            _model_cache = pickle.load(f)
    return _model_cache


def predict(symbol=None):
    """پیش‌بینی احتمال صعودی برای نماد"""
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return None
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return None

    model = load_model()
    if model is None:
        print(f"❌ مدل پیدا نشد. اول اجرا کن: python dena_ml.py train")
        return None

    symbol = symbol or SYMBOL
    client = Client(API_KEY, API_SECRET, testnet=True)
    kl = client.get_klines(symbol=symbol, interval=TIMEFRAME, limit=300)

    closes  = [float(k[4]) for k in kl]
    highs   = [float(k[2]) for k in kl]
    lows    = [float(k[3]) for k in kl]
    volumes = [float(k[5]) for k in kl]

    f = make_features(closes, highs, lows, volumes, len(closes) - 1)
    if f is None:
        print("❌ داده کافی برای ویژگی‌ها نیست"); return None

    probs = model.predict_proba([f])[0]
    prob_up = probs[1] if len(probs) > 1 else 0
    prob_down = 1 - prob_up

    direction = "صعودی" if prob_up > 0.5 else "نزولی"
    confidence = max(prob_up, prob_down) * 100

    result = {
        "symbol": symbol,
        "price": closes[-1],
        "direction": direction,
        "prob_up": round(prob_up * 100, 2),
        "prob_down": round(prob_down * 100, 2),
        "confidence": round(confidence, 2),
        "timestamp": datetime.now().isoformat()
    }
    print(f"\n🤖 پیش‌بینی ML برای {symbol}:")
    print(f"   قیمت فعلی:    {result['price']}")
    print(f"   احتمال صعود:  {result['prob_up']}%")
    print(f"   احتمال نزول:  {result['prob_down']}%")
    print(f"   جهت:          {direction}")
    print(f"   اعتماد:       {confidence:.1f}%")
    return result


def predict_for_analyzer(symbol):
    """
    این تابع توسط analyzer.py صدا زده می‌شود:
    یه دیکشنری برمی‌گرداند یا None.
    """
    try:
        from binance.client import Client
        if "کلید_واقعی" in API_KEY: return None
        model = load_model()
        if model is None: return None
        client = Client(API_KEY, API_SECRET, testnet=True)
        kl = client.get_klines(symbol=symbol, interval=TIMEFRAME, limit=300)
        closes  = [float(k[4]) for k in kl]
        highs   = [float(k[2]) for k in kl]
        lows    = [float(k[3]) for k in kl]
        volumes = [float(k[5]) for k in kl]
        f = make_features(closes, highs, lows, volumes, len(closes) - 1)
        if f is None: return None
        probs = model.predict_proba([f])[0]
        prob_up = probs[1] if len(probs) > 1 else 0
        return {
            "prob_up": round(prob_up * 100, 2),
            "direction": "BUY" if prob_up > 0.55 else ("SELL" if prob_up < 0.45 else "NEUTRAL"),
            "confidence": round(abs(prob_up - 0.5) * 200, 1)
        }
    except Exception:
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("استفاده:")
        print("  python dena_ml.py train")
        print("  python dena_ml.py predict BTCUSDT")
        sys.exit(0)

    cmd = sys.argv[1]
    if cmd == "train":
        train()
    elif cmd == "predict":
        sym = sys.argv[2] if len(sys.argv) > 2 else SYMBOL
        predict(sym)
    else:
        print("دستور نامعتبر")
