# ==========================================
# دنا - قدم ۱۸: آموزش مدل ML (فایل جدا)
# ==========================================
# این فایل مدل را آموزش می‌دهد و dena_model.pkl را می‌سازد.
# قدم ۱۷ (نسخه نهایی) همین فایل pkl را می‌خواند و استفاده می‌کند.
#
# نصب: pip install python-binance scikit-learn numpy
# اجرا: python dena_train_ml.py
# ==========================================

import pickle
from datetime import datetime, timedelta
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

SYMBOLS = ["BTCUSDT", "ETHUSDT"]   # از چند نماد آموزش بده
TIMEFRAME = "15m"
DAYS_BACK = 180
FUTURE_CANDLES = 4
UP_THRESHOLD = 0.003
MODEL_FILE = "dena_model.pkl"
MIN_SAMPLES = 500


def ema_s(p, per):
    k = 2/(per+1); e = p[0]; o = [e]
    for x in p[1:]: e = x*k + e*(1-k); o.append(e)
    return o

def rsi(c, per=14):
    g, l = [], []
    for i in range(1, len(c)):
        d = c[i]-c[i-1]; g.append(max(d, 0)); l.append(max(-d, 0))
    ag, al = sum(g[-per:])/per, sum(l[-per:])/per
    return 100.0 if al == 0 else 100 - 100/(1 + ag/al)

def macd(c):
    e12, e26 = ema_s(c, 12), ema_s(c, 26)
    m = [a-b for a, b in zip(e12, e26)]
    return m[-1], ema_s(m, 9)[-1], m

def boll(c, per=20, sm=2):
    ma = sum(c[-per:])/per
    var = sum((x-ma)**2 for x in c[-per:])/per
    sd = var**0.5
    return ma+sm*sd, ma, ma-sm*sd

def atr(h, l, c, per=14):
    trs = [max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
           for i in range(1, len(c))]
    return sum(trs[-per:])/per

def stoch(h, l, c, k=14):
    hh, ll = max(h[-k:]), min(l[-k:])
    return 50 if hh == ll else (c[-1]-ll)/(hh-ll)*100


def make_features(closes, highs, lows, volumes, idx):
    if idx < 200:
        return None
    c = closes[:idx+1]
    h = highs[:idx+1]
    l = lows[:idx+1]
    v = volumes[:idx+1]
    p = c[-1]
    ma20, ma50, ma200 = sum(c[-20:])/20, sum(c[-50:])/50, sum(c[-200:])/200
    r = rsi(c)
    m, s, mh = macd(c)
    bbu, bbm, bbl = boll(c)
    av = atr(h, l, c)
    sk = stoch(h, l, c)
    r1 = (c[-1]-c[-2])/c[-2] if len(c) > 1 else 0
    r5 = (c[-1]-c[-6])/c[-6] if len(c) > 5 else 0
    va = sum(v[-20:])/20
    vr = v[-1]/va if va > 0 else 1
    return [
        r, m/p, s/p, mh/p,
        (p-ma20)/ma20, (p-ma50)/ma50, (p-ma200)/ma200,
        (ma20-ma50)/ma50,
        (p-bbl)/(bbu-bbl+1e-9), (bbu-bbl)/p,
        sk/100, av/p,
        r1, r5, vr,
        1 if p > ma20 else 0,
        1 if ma20 > ma50 else 0,
        1 if p > ma200 else 0,
        1 if r > 70 else 0,
        1 if r < 30 else 0,
        1 if c[-1] > c[-2] else 0,
    ]


def build_dataset(client, symbol):
    start = (datetime.utcnow() - timedelta(days=DAYS_BACK)).strftime("%d %b %Y")
    kl = client.get_historical_klines(symbol, TIMEFRAME, start)
    closes = [float(k[4]) for k in kl]
    highs = [float(k[2]) for k in kl]
    lows = [float(k[3]) for k in kl]
    volumes = [float(k[5]) for k in kl]
    X, y = [], []
    n = len(closes)
    for i in range(200, n - FUTURE_CANDLES):
        f = make_features(closes, highs, lows, volumes, i)
        if f is None:
            continue
        change = (closes[i + FUTURE_CANDLES] - closes[i]) / closes[i]
        if change > UP_THRESHOLD:
            X.append(f); y.append(1)
        elif change < -UP_THRESHOLD:
            X.append(f); y.append(0)
    return np.array(X), np.array(y), len(kl)


def main():
    try:
        from binance.client import Client
    except ImportError:
        print("❌ pip install python-binance"); return
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); return

    client = Client(API_KEY, API_SECRET, testnet=True)

    X_all, y_all = [], []
    for sym in SYMBOLS:
        print(f"📥 دریافت داده {sym}...")
        try:
            X, y, nk = build_dataset(client, sym)
            print(f"   ✅ {nk} کندل → {len(X)} نمونه "
                  f"(صعودی={int(sum(y))} | نزولی={int(len(y)-sum(y))})")
            X_all.append(X); y_all.append(y)
        except Exception as e:
            print(f"   ❌ {sym}: {e}")

    if not X_all:
        print("❌ هیچ داده‌ای جمع نشد"); return

    X = np.vstack(X_all)
    y = np.concatenate(y_all)
    print(f"\n📊 مجموع: {len(X)} نمونه × {X.shape[1]} ویژگی")

    if len(X) < MIN_SAMPLES:
        print(f"❌ نمونه کافی نیست (حداقل {MIN_SAMPLES})"); return

    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, shuffle=True, random_state=42
    )

    print("🧠 آموزش RandomForest...")
    model = RandomForestClassifier(
        n_estimators=200, max_depth=10,
        min_samples_leaf=20, random_state=42, n_jobs=-1
    )
    model.fit(X_tr, y_tr)

    y_pred = model.predict(X_te)
    acc = accuracy_score(y_te, y_pred)
    print(f"\n📊 دقت روی داده تست: {acc*100:.2f}%")
    print(classification_report(y_te, y_pred, target_names=["نزولی", "صعودی"]))

    with open(MODEL_FILE, "wb") as f:
        pickle.dump(model, f)
    print(f"💾 مدل در {MODEL_FILE} ذخیره شد")

    # نمایش اهمیت ویژگی‌ها
    names = ["RSI","MACD","Signal","Hist",
             "DistMA20","DistMA50","DistMA200","MA20-MA50",
             "BB_pos","BB_width","Stoch","Volatility",
             "Ret1","Ret5","VolRatio",
             "AboveMA20","GoldenCross","AboveMA200",
             "RSI_over","RSI_under","CandleUp"]
    imp = sorted(zip(names, model.feature_importances_),
                 key=lambda x: x[1], reverse=True)[:8]
    print("\n🔝 ۸ ویژگی مهم:")
    for n, v in imp:
        print(f"   {n:<14} {v*100:.2f}%")

    print("\n⚠️ یادآوری: دقت ۵۵-۶۰٪ در بازار واقعی «خوب» است.")


if __name__ == "__main__":
    main()
