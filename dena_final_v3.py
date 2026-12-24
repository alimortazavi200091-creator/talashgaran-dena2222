# ==========================================
# دنا - نسخه نهایی v3 (با پشتیبانی تومان)
# ==========================================
# تغییر جدید:
#   - نمایش همه مقادیر به تومان
#   - امکان تعیین سرمایه اولیه به تومان (پیش‌فرض ۱۰۰ تومان)
#   - نرخ تبدیل قابل تنظیم (TOMAN_PER_USDT)
# ==========================================

import json, os, time, threading, pickle
from datetime import datetime, date, timedelta
import numpy as np
from flask import Flask, jsonify, request

# ===== حساب‌ها =====
ACCOUNTS = {
    "account1": {
        "api_key": "کلید_حساب_اول",
        "api_secret": "سکرت_حساب_اول",
        "testnet": True,
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "risk_per_trade": 0.01,
        "daily_loss_limit": 0.03,
    },
}

TIMEFRAME = "15m"
LIMIT = 200
ANALYZE_INTERVAL = 60
TRADER_INTERVAL = 15
MIN_SCORE = 60
MAX_SIGNAL_AGE = 120
SL_PCT = 0.02
TP_PCT = 0.04
MAX_TRADE_HOURS = 5
MODEL_FILE = "dena_model.pkl"
PORT = 5000

# ===== تنظیمات تومان =====
TOMAN_PER_USDT = 60000        # نرخ تبدیل (قابل تغییر)
INITIAL_CAPITAL_TOMAN = 100   # سرمایه اولیه به تومان (کاربر تعیین می‌کند)


def to_toman(usdt):
    """تبدیل USDT به تومان برای نمایش"""
    return round(usdt * TOMAN_PER_USDT, 0)

def to_usdt(toman):
    """تبدیل تومان به USDT برای محاسبه داخلی"""
    return toman / TOMAN_PER_USDT


app = Flask(__name__)
emergency = False
clients, states, locks = {}, {}, {}


def log(name, msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{name}] {msg}"
    print(line)
    with open(f"log_{name}.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")

def load_json(p, d):
    if os.path.exists(p):
        try: return json.load(open(p))
        except: pass
    return d

def save_json(p, d):
    t = p + ".tmp"
    json.dump(d, open(t, "w"), ensure_ascii=False, indent=2)
    os.replace(t, p)

def sma(p, n): return sum(p[-n:]) / n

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
    ma = sma(c, per)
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

def patterns(kl):
    if len(kl) < 3: return []
    o = [float(k[1]) for k in kl[-3:]]
    h = [float(k[2]) for k in kl[-3:]]
    l = [float(k[3]) for k in kl[-3:]]
    c = [float(k[4]) for k in kl[-3:]]
    p = []
    bp, bc = abs(c[1]-o[1]), abs(c[2]-o[2])
    if bc > bp*1.5:
        if c[2]>o[2] and c[1]<o[1] and c[2]>o[1]: p.append(("BullEng","buy"))
        if c[2]<o[2] and c[1]>o[1] and c[2]<o[1]: p.append(("BearEng","sell"))
    b = abs(c[2]-o[2]); lw = min(c[2],o[2])-l[2]; up = h[2]-max(c[2],o[2])
    if b>0 and lw>b*2 and up<b*0.5: p.append(("Hammer","buy"))
    if b>0 and up>b*2 and lw<b*0.5: p.append(("Star","sell"))
    if all(c[i]>o[i] for i in [0,1,2]) and c[2]>c[1]>c[0]: p.append(("3White","buy"))
    if all(c[i]<o[i] for i in [0,1,2]) and c[2]<c[1]<c[0]: p.append(("3Black","sell"))
    return p

# ===== ML =====
_model = None

def load_model():
    global _model
    if _model is None and os.path.exists(MODEL_FILE):
        try: _model = pickle.load(open(MODEL_FILE, "rb"))
        except: pass
    return _model

def make_features(c, h, l, v):
    if len(c) < 200: return None
    p = c[-1]
    ma20, ma50, ma200 = sma(c,20), sma(c,50), sma(c,200)
    r = rsi(c); m, s, mh = macd(c)
    bbu, bbm, bbl = boll(c); av = atr(h,l,c); sk = stoch(h,l,c)
    r1 = (c[-1]-c[-2])/c[-2] if len(c)>1 else 0
    r5 = (c[-1]-c[-6])/c[-6] if len(c)>5 else 0
    va = sum(v[-20:])/20
    vr = v[-1]/va if va>0 else 1
    return [r, m/p, s/p, mh/p, (p-ma20)/ma20, (p-ma50)/ma50,
            (p-ma200)/ma200, (ma20-ma50)/ma50,
            (p-bbl)/(bbu-bbl+1e-9), (bbu-bbl)/p, sk/100,
            av/p, r1, r5, vr,
            1 if p>ma20 else 0, 1 if ma20>ma50 else 0,
            1 if p>ma200 else 0, 1 if r>70 else 0,
            1 if r<30 else 0, 1 if c[-1]>c[-2] else 0]

def ml_predict(symbol, kl):
    model = load_model()
    if model is None: return None
    try:
        c = [float(k[4]) for k in kl]
        h = [float(k[2]) for k in kl]
        l = [float(k[3]) for k in kl]
        v = [float(k[5]) for k in kl]
        f = make_features(c, h, l, v)
        if not f: return None
        prob = model.predict_proba([f])[0]
        pu = prob[1] if len(prob)>1 else 0
        return {"prob_up": round(pu*100, 1),
                "direction": "BUY" if pu>0.55 else ("SELL" if pu<0.45 else "NEUTRAL"),
                "confidence": round(abs(pu-0.5)*200, 1)}
    except: return None

# ===== تحلیل =====
def analyze(name, symbol):
    c = clients[name]
    kl = c.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in kl]
    highs = [float(k[2]) for k in kl]
    lows = [float(k[3]) for k in kl]
    price = closes[-1]
    ma20, ma50, ma200 = sma(closes,20), sma(closes,50), sma(closes,200)
    r = rsi(closes); m, s, mh = macd(closes)
    bbu, bbm, bbl = boll(closes); av = atr(highs,lows,closes)
    sk = stoch(highs,lows,closes); pats = patterns(kl)

    bs, br = 0, []
    if price>ma200: bs+=15; br.append("بالای MA200")
    if ma20>ma50 and price>ma20: bs+=15; br.append("MA20>MA50")
    if 30<=r<=50: bs+=15; br.append(f"RSI={r:.1f}")
    elif r<30: bs+=20; br.append(f"RSI={r:.1f} اشباع فروش")
    if m>s and mh[-1]>mh[-2]: bs+=10; br.append("MACD+")
    if price<=bbl*1.01: bs+=10; br.append("باند پایین")
    if sk<20: bs+=10; br.append("Stoch اشباع فروش")
    for p, d in pats:
        if d=="buy": bs+=5; br.append(f"الگو:{p}")

    ss, sr = 0, []
    if price<ma200: ss+=15; sr.append("زیر MA200")
    if ma20<ma50 and price<ma20: ss+=15; sr.append("MA20<MA50")
    if 50<=r<=70: ss+=15; sr.append(f"RSI={r:.1f}")
    elif r>70: ss+=20; sr.append(f"RSI={r:.1f} اشباع خرید")
    if m<s and mh[-1]<mh[-2]: ss+=10; sr.append("MACD-")
    if price>=bbu*0.99: ss+=10; sr.append("باند بالا")
    if sk>80: ss+=10; sr.append("Stoch اشباع خرید")
    for p, d in pats:
        if d=="sell": ss+=5; sr.append(f"الگو:{p}")

    ml = ml_predict(symbol, kl)
    if ml:
        if ml["direction"]=="BUY" and bs>=50:
            bs += int(ml["confidence"]/5); br.append(f"ML:{ml['prob_up']}%")
        elif ml["direction"]=="SELL" and ss>=50:
            ss += int(ml["confidence"]/5); sr.append(f"ML:{100-ml['prob_up']:.1f}%")

    base = {"symbol": symbol, "price": price, "atr": av,
            "ml": ml, "patterns": [p[0] for p in pats],
            "timestamp": datetime.now().isoformat()}
    if bs>=ss and bs>=MIN_SCORE: return {**base, "side": "BUY", "score": bs, "reasons": br}
    if ss>bs and ss>=MIN_SCORE: return {**base, "side": "SELL", "score": ss, "reasons": sr}
    return None

def analyzer_loop(name):
    sf = f"signals_{name}.json"
    while states[name]["analyzer"]:
        if emergency or os.path.exists("STOP") or os.path.exists(f"STOP_{name}"):
            states[name]["analyzer"] = False; break
        try:
            new = []
            for sym in ACCOUNTS[name]["symbols"]:
                if not states[name]["analyzer"]: break
                try:
                    sig = analyze(name, sym)
                    if sig:
                        new.append(sig)
                        log(name, f"🎯 {sym} {sig['side']} امتیاز={sig['score']}")
                except Exception as e: log(name, f"❌ {sym}: {e}")
            d = load_json(sf, {"signals": []})
            cut = (datetime.now()-timedelta(minutes=10)).isoformat()
            d["signals"] = [s for s in d["signals"] if s["timestamp"]>cut]
            d["signals"].extend(new)
            save_json(sf, d)
            states[name]["last_a"] = datetime.now().strftime("%H:%M:%S")
        except Exception as e: log(name, f"❌ ana: {e}")
        for _ in range(ANALYZE_INTERVAL):
            if not states[name]["analyzer"] or emergency or os.path.exists("STOP"): break
            time.sleep(1)

# ===== معامله =====
def today_pnl(st): return st["daily_pnl"].get(str(date.today()), 0.0)
def add_pnl(st, a):
    k = str(date.today()); st["daily_pnl"][k] = st["daily_pnl"].get(k,0.0)+a

def qty(cap, entry, sl, rp):
    pu = abs(entry-sl)
    return round(cap*rp/pu, 6) if pu>0 else 0

def trade_age_hours(t):
    try:
        if not t.get("opened_at"): return 0
        return (datetime.now() - datetime.fromisoformat(t["opened_at"])).total_seconds()/3600
    except: return 0

def manage(name, st):
    c = clients[name]; still = []
    for t in st["trades"]:
        try:
            price = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
            sd, en, sl, tp, q = t["side"], t["entry"], t["sl"], t["tp"], t["qty"]
            hsl = (price<=sl) if sd=="BUY" else (price>=sl)
            htp = (price>=tp) if sd=="BUY" else (price<=tp)
            age = trade_age_hours(t)
            expired = age > MAX_TRADE_HOURS
            if hsl or htp or expired:
                if hsl: rsn = "SL"
                elif htp: rsn = "TP"
                else: rsn = "TIMEOUT"
                opp = "SELL" if sd=="BUY" else "BUY"
                try: c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=q)
                except Exception as e: log(name, f"⚠️ {e}")
                pnl = (price-en)*q if sd=="BUY" else (en-price)*q
                add_pnl(st, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": rsn, "pnl": round(pnl,4), "age_hours": round(age,2)})
                st["history"].append(t)
                log(name, f"✅ {t['symbol']} {rsn} PnL={pnl:.4f} ({to_toman(pnl):.0f} تومان)")
            else: still.append(t)
        except Exception as e: log(name, f"❌ {e}"); still.append(t)
    st["trades"] = still

def open_trade(name, sig, cap):
    c = clients[name]; rp = ACCOUNTS[name]["risk_per_trade"]
    sym, sd, en = sig["symbol"], sig["side"], float(sig["price"])
    if sd=="BUY": sl, tp = round(en*(1-SL_PCT),2), round(en*(1+TP_PCT),2)
    else: sl, tp = round(en*(1+SL_PCT),2), round(en*(1-TP_PCT),2)
    q = qty(cap, en, sl, rp)
    if q<=0: return None
    o = c.create_order(symbol=sym, side=sd, type="MARKET", quantity=q)
    fill = float(o.get("fills",[{}])[0].get("price", en))
    opp = "SELL" if sd=="BUY" else "BUY"
    try:
        c.create_oco_order(symbol=sym, side=opp, quantity=q,
            price=str(tp), stopPrice=str(sl), stopLimitPrice=str(sl),
            stopLimitTimeInForce="GTC")
    except Exception as e: log(name, f"⚠️ OCO: {e}")
    return {"symbol": sym, "side": sd, "qty": q, "entry": fill,
            "sl": sl, "tp": tp, "score": sig["score"],
            "opened_at": str(datetime.now()), "order_id": o["orderId"]}

def consume(name, st, cap):
    sf = f"signals_{name}.json"
    d = load_json(sf, {"signals": []})
    now = datetime.now(); used = set(st.get("used_ids", []))
    for sig in d.get("signals", []):
        try:
            if sig["score"]<MIN_SCORE: continue
            age = (now-datetime.fromisoformat(sig["timestamp"])).total_seconds()
            if age>MAX_SIGNAL_AGE: continue
            sid = f"{sig['symbol']}_{sig['timestamp']}"
            if sid in used: continue
            if any(t["symbol"]==sig["symbol"] for t in st["trades"]): continue
            tr = open_trade(name, sig, cap)
            if tr:
                st["trades"].append(tr); used.add(sid)
                log(name, f"🎯 {sig['side']} {sig['symbol']} امتیاز={sig['score']}")
        except Exception as e: log(name, f"❌ sig: {e}")
    st["used_ids"] = list(used)[-200:]

def trader_loop(name):
    sf = f"state_{name}.json"
    dl = ACCOUNTS[name]["daily_loss_limit"]
    while states[name]["trader"]:
        if emergency or os.path.exists("STOP") or os.path.exists(f"STOP_{name}"):
            states[name]["trader"] = False; break
        try:
            with locks[name]:
                st = load_json(sf, {"trades":[], "history":[], "daily_pnl":{}, "used_ids":[]})
                if st["trades"]: manage(name, st)
                try:
                    c = clients[name]
                    cap = float([b for b in c.get_account()["balances"] if b["asset"]=="USDT"][0]["free"])
                except: cap = 0
                if today_pnl(st) > -cap*dl:
                    consume(name, st, cap)
                else: log(name, "🛑 سقف زیان")
                save_json(sf, st)
                states[name]["last_t"] = datetime.now().strftime("%H:%M:%S")
        except Exception as e: log(name, f"❌ trad: {e}")
        for _ in range(TRADER_INTERVAL):
            if not states[name]["trader"] or emergency or os.path.exists("STOP"): break
            time.sleep(1)

# ===== پنل =====
DASH = """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا - تومان</title>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:12px}
.card{background:#1e293b;border-radius:10px;padding:14px;margin-bottom:10px}
h1{font-size:17px;color:#38bdf8;margin:0 0 10px}
h2{font-size:14px;color:#38bdf8;margin:0 0 8px}
.btn{padding:7px 12px;border:none;border-radius:6px;font-size:12px;cursor:pointer;margin:2px;color:#fff;font-family:Tahoma}
.g{background:#16a34a}.r{background:#dc2626}.o{background:#ea580c}
.row{display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #334155;font-size:12px}
.sig{padding:5px;background:#0f172a;border-radius:4px;margin:3px 0;font-size:11px}
.badge{padding:1px 5px;border-radius:3px;font-size:10px;font-weight:bold}
.buy{background:#16a34a}.sell{background:#dc2626}
.acct{border:1px solid #334155;border-radius:8px;padding:10px;margin-bottom:10px}
.toman{color:#fbbf24;font-weight:bold}
.pos{color:#22c55e}.neg{color:#ef4444}
</style></head><body>
<h1>🤖 دنا — نسخه تومان</h1>
<div class="card">
<div class="row"><span>نرخ تبدیل:</span><span>1 USDT = <span id="rate">—</span> تومان</span></div>
<div class="row"><span>سرمایه اولیه:</span><span class="toman"><span id="initcap">—</span> تومان</span></div>
</div>
<div id="a"></div>
<div class="card"><button class="btn r" onclick="if(confirm('همه اضطراری؟'))c('/api/em')">🛑 اضطراری همه</button></div>
<script>
function fmtT(v){return Number(v).toLocaleString('fa-IR');}
async function c(p,n){const r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},
body:n?JSON.stringify({account:n}):'{}'});const j=await r.json();alert(j.message);r_();}
async function r_(){const r=await fetch('/api/s');const j=await r.json();
document.getElementById('rate').textContent=fmtT(j.toman_per_usdt);
document.getElementById('initcap').textContent=fmtT(j.initial_capital_toman);
let h='';for(const [n,i] of Object.entries(j.accounts)){
h+=`<div class="acct"><h2>${n}</h2>
<div class="row"><span>تحلیل‌گر:</span><span>${i.analyzer?'🟢':'⚪'}</span></div>
<div class="row"><span>معامله‌گر:</span><span>${i.trader?'🟢':'⚪'}</span></div>
<div class="row"><span>سرمایه (تومان):</span><span class="toman">${fmtT(i.capital_toman)} تومان</span></div>
<div class="row"><span>P&L امروز (تومان):</span>
<span class="${i.pnl_toman>=0?'pos':'neg'}">${fmtT(i.pnl_toman)} تومان</span></div>
<div class="row"><span>معاملات باز:</span><span>${i.trades.length}</span></div>
<div style="margin-top:6px">
<button class="btn g" onclick="c('/api/start',${JSON.stringify(n)})">▶️</button>
<button class="btn o" onclick="c('/api/stop',${JSON.stringify(n)})">⏸️</button>
<button class="btn r" onclick="if(confirm('${n}؟'))c('/api/em_a',${JSON.stringify(n)})">🛑</button>
</div>`;
if(i.signals.length){h+='<div style="margin-top:6px"><b>سیگنال:</b>';
for(const s of i.signals){const bc=s.side==='BUY'?'buy':'sell';
h+=`<div class="sig"><span class="badge ${bc}">${s.side}</span> <b>${s.symbol}</b> | امتیاز=${s.score} | قیمت=${fmtT(s.price)}`;
if(s.ml)h+=` | ML:${s.ml.prob_up}%`;h+='</div>';}h+='</div>';}
if(i.trades.length){h+='<div style="margin-top:6px"><b>باز:</b>';
for(const t of i.trades){
let age='';if(t.opened_at){const s=(Date.now()-new Date(t.opened_at))/3600000;age=' | عمر='+s.toFixed(1)+'h';}
h+=`<div class="sig"><b>${t.symbol}</b> ${t.side} | qty=${t.qty} | SL=${t.sl} | TP=${t.tp}${age}</div>`;}h+='</div>';}
h+='</div>';}
document.getElementById('a').innerHTML=h;}
setInterval(r_,3000);r_();
</script></body></html>"""

@app.route('/')
def idx(): return DASH

@app.route('/api/start', methods=['POST'])
def a_start():
    global emergency; emergency = False
    n = request.get_json(silent=True).get("account")
    if n not in ACCOUNTS: return jsonify({"message":"نامعتبر"})
    if not states[n]["analyzer"]:
        states[n]["analyzer"] = True; states[n]["trader"] = True
        threading.Thread(target=analyzer_loop, args=(n,), daemon=True).start()
        threading.Thread(target=trader_loop, args=(n,), daemon=True).start()
        log(n, "▶️ شروع"); return jsonify({"message": f"{n} شروع شد"})
    return jsonify({"message": "قبلاً فعال"})

@app.route('/api/stop', methods=['POST'])
def a_stop():
    n = request.get_json(silent=True).get("account")
    if n not in ACCOUNTS: return jsonify({"message":"نامعتبر"})
    states[n]["analyzer"] = False; states[n]["trader"] = False
    return jsonify({"message": f"{n} متوقف"})

def em_close(n):
    c = clients[n]; sf = f"state_{n}.json"
    with locks[n]:
        st = load_json(sf, {"trades":[], "history":[], "daily_pnl":{}})
        for t in list(st["trades"]):
            try:
                opp = "SELL" if t["side"]=="BUY" else "BUY"
                c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=t["qty"])
                p = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
                pnl = (p-t["entry"])*t["qty"] if t["side"]=="BUY" else (t["entry"]-p)*t["qty"]
                add_pnl(st, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": p,
                          "reason": "EMERGENCY", "pnl": round(pnl,4)})
                st["history"].append(t)
            except Exception as e: log(n, f"❌ {e}")
        st["trades"] = []; save_json(sf, st)

@app.route('/api/em_a', methods=['POST'])
def a_em_a():
    n = request.get_json(silent=True).get("account")
    if n not in ACCOUNTS: return jsonify({"message":"نامعتبر"})
    states[n]["analyzer"] = False; states[n]["trader"] = False
    em_close(n); return jsonify({"message": f"🛑 {n}"})

@app.route('/api/em', methods=['POST'])
def a_em():
    global emergency; emergency = True
    for n in ACCOUNTS:
        states[n]["analyzer"] = False; states[n]["trader"] = False
        em_close(n)
    return jsonify({"message": "🛑 همه"})

@app.route('/api/s')
def a_s():
    out = {}
    for n in ACCOUNTS:
        st = load_json(f"state_{n}.json", {"trades":[], "history":[], "daily_pnl":{}})
        sg = load_json(f"signals_{n}.json", {"signals":[]})
        try:
            c = clients[n]
            cap_usdt = float([b for b in c.get_account()["balances"] if b["asset"]=="USDT"][0]["free"])
        except: cap_usdt = 0
        pnl_usdt = today_pnl(st)
        out[n] = {
            "analyzer": states[n]["analyzer"], "trader": states[n]["trader"],
            "capital_usdt": round(cap_usdt, 2),
            "capital_toman": to_toman(cap_usdt),
            "pnl_usdt": round(pnl_usdt, 4),
            "pnl_toman": to_toman(pnl_usdt),
            "trades": st["trades"],
            "signals": sg.get("signals",[])[-5:],
        }
    return jsonify({
        "accounts": out,
        "toman_per_usdt": TOMAN_PER_USDT,
        "initial_capital_toman": INITIAL_CAPITAL_TOMAN
    })

if __name__ == "__main__":
    from binance.client import Client
    for n, cfg in ACCOUNTS.items():
        if "کلید_" in cfg["api_key"]:
            print(f"❌ {n}: کلید جایگزین کن"); exit()
        clients[n] = Client(cfg["api_key"], cfg["api_secret"], testnet=cfg["testnet"])
        states[n] = {"analyzer": False, "trader": False, "last_a":"—", "last_t":"—"}
        locks[n] = threading.Lock()
    print(f"🌐 http://localhost:{PORT}")
    print(f"💵 نرخ تبدیل: 1 USDT = {TOMAN_PER_USDT} تومان")
    print(f"💰 سرمایه اولیه: {INITIAL_CAPITAL_TOMAN} تومان")
    print(f"⏱️ قانون: هر معامله بیش از {MAX_TRADE_HOURS} ساعت → بسته می‌شود")
    app.run(host="0.0.0.0", port=PORT, debug=False)
