# ==========================================
# دنا - قدم ۱۵: چند حساب مستقل همزمان
# ==========================================
# 📘 هر حساب یک API Key جدا دارد، یک state جدا، یک سرمایه جدا،
#    و یک نمونه از ربات تحلیل‌گر + معامله‌گر مخصوص خودش.
#    - پنل وب برای همه حساب‌ها
#    - کنترل جداگانه هر حساب (شروع/توقف)
#    - Kill Switch مشترک (همه را متوقف می‌کند)
# ==========================================

import json, os, time, threading, traceback
from datetime import datetime, date, timedelta
from flask import Flask, jsonify

# ===== حساب‌ها (اضافه کردن حساب جدید = یک بلوک جدید) =====
ACCOUNTS = {
    "account1": {
        "api_key": "کلید_حساب_اول",
        "api_secret": "سکرت_حساب_اول",
        "testnet": True,
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "risk_per_trade": 0.01,
        "daily_loss_limit": 0.03,
    },
    "account2": {
        "api_key": "کلید_حساب_دوم",
        "api_secret": "سکرت_حساب_دوم",
        "testnet": True,
        "symbols": ["BTCUSDT", "BNBUSDT"],
        "risk_per_trade": 0.01,
        "daily_loss_limit": 0.03,
    },
    # حساب سوم / چهارم / ... را همین شکل اضافه کن
}

# ===== Config مشترک =====
TIMEFRAME = "15m"
LIMIT = 200
ANALYZE_INTERVAL = 60
TRADER_INTERVAL = 15
MIN_SCORE = 60
MAX_SIGNAL_AGE_SEC = 120
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04
PORT = 5000

app = Flask(__name__)
emergency = False
clients = {}          # {name: Client}
states = {}           # {name: {"running": bool, "analyzer": bool, "trader": bool, ...}}
locks = {}            # {name: Lock}
threads = {}          # {name: {"analyzer": Thread, "trader": Thread}}


# ===== Utils =====

def log(name, msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{name}] {msg}"
    print(line)
    with open(f"log_{name}.txt", "a", encoding="utf-8") as f:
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
    return m[-1], ema_series(m, 9)[-1], m
def bollinger(c, per=20, sm=2):
    ma = sma(c, per)
    var = sum((x - ma) ** 2 for x in c[-per:]) / per
    sd = var ** 0.5
    return ma + sm * sd, ma, ma - sm * sd
def atr(hi, lo, cl, per=14):
    trs = []
    for i in range(1, len(cl)):
        trs.append(max(hi[i]-lo[i], abs(hi[i]-cl[i-1]), abs(lo[i]-cl[i-1])))
    return sum(trs[-per:]) / per
def stoch(hi, lo, cl, k=14, d=3):
    hh = max(hi[-k:]); ll = min(lo[-k:])
    if hh == ll: return 50, 50
    kv = (cl[-1]-ll)/(hh-ll)*100
    ks = []
    for i in range(-d, 0):
        h = max(hi[i-k+1:i+1]); l = min(lo[i-k+1:i+1])
        ks.append(50 if h == l else (cl[i]-l)/(h-l)*100)
    return kv, sum(ks)/len(ks)
def detect_patterns(kl):
    if len(kl) < 3: return []
    o = [float(k[1]) for k in kl[-3:]]
    h = [float(k[2]) for k in kl[-3:]]
    l = [float(k[3]) for k in kl[-3:]]
    c = [float(k[4]) for k in kl[-3:]]
    pats = []
    bp, bc = abs(c[1]-o[1]), abs(c[2]-o[2])
    if bc > bp*1.5:
        if c[2]>o[2] and c[1]<o[1] and c[2]>o[1] and o[2]<c[1]: pats.append(("Bullish Engulfing","buy"))
        if c[2]<o[2] and c[1]>o[1] and c[2]<o[1] and o[2]>c[1]: pats.append(("Bearish Engulfing","sell"))
    b = abs(c[2]-o[2]); lw = min(c[2],o[2])-l[2]; up = h[2]-max(c[2],o[2])
    if b>0 and lw>b*2 and up<b*0.5: pats.append(("Hammer","buy"))
    if b>0 and up>b*2 and lw<b*0.5: pats.append(("Shooting Star","sell"))
    if b < (h[2]-l[2])*0.1: pats.append(("Doji","neutral"))
    if all(c[i]>o[i] for i in [0,1,2]) and c[2]>c[1]>c[0]: pats.append(("Three White Soldiers","buy"))
    if all(c[i]<o[i] for i in [0,1,2]) and c[2]<c[1]<c[0]: pats.append(("Three Black Crows","sell"))
    return pats


# ===== Analyzer =====

def analyze_symbol(name, symbol):
    c = clients[name]
    kl = c.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in kl]
    highs = [float(k[2]) for k in kl]
    lows = [float(k[3]) for k in kl]
    price = closes[-1]
    ma20, ma50, ma200 = sma(closes,20), sma(closes,50), sma(closes,200)
    r = rsi(closes); m, s, mh = macd(closes)
    bbu, bbm, bbl = bollinger(closes)
    av = atr(highs, lows, closes)
    sk, sd = stoch(highs, lows, closes)
    pats = detect_patterns(kl)

    bs, br = 0, []
    if price > ma200: bs += 15; br.append("قیمت بالای MA200")
    if ma20 > ma50 and price > ma20: bs += 15; br.append("MA20 بالای MA50")
    if 30 <= r <= 50: bs += 15; br.append(f"RSI={r:.1f} خرید")
    elif r < 30: bs += 20; br.append(f"RSI={r:.1f} اشباع فروش")
    if m > s and mh[-1] > mh[-2]: bs += 10; br.append("MACD صعودی")
    if price <= bbl*1.01: bs += 10; br.append("باند پایین")
    if sk < 20 and sk > sd: bs += 10; br.append("Stochastic اشباع فروش")
    for p, d in pats:
        if d == "buy": bs += 5; br.append(f"الگو: {p}")

    ss, sr = 0, []
    if price < ma200: ss += 15; sr.append("قیمت زیر MA200")
    if ma20 < ma50 and price < ma20: ss += 15; sr.append("MA20 زیر MA50")
    if 50 <= r <= 70: ss += 15; sr.append(f"RSI={r:.1f} فروش")
    elif r > 70: ss += 20; sr.append(f"RSI={r:.1f} اشباع خرید")
    if m < s and mh[-1] < mh[-2]: ss += 10; sr.append("MACD نزولی")
    if price >= bbu*0.99: ss += 10; sr.append("باند بالا")
    if sk > 80 and sk < sd: ss += 10; sr.append("Stochastic اشباع خرید")
    for p, d in pats:
        if d == "sell": ss += 5; sr.append(f"الگو: {p}")

    base = {"symbol": symbol, "price": price, "atr": av,
            "indicators": {"rsi": round(r,2), "ma20": round(ma20,2),
                           "ma50": round(ma50,2), "ma200": round(ma200,2),
                           "macd": round(m,4), "stoch_k": round(sk,1)},
            "patterns": [p[0] for p in pats],
            "timestamp": datetime.now().isoformat()}
    if bs >= ss and bs >= MIN_SCORE: return {**base, "side": "BUY", "score": bs, "reasons": br}
    if ss > bs and ss >= MIN_SCORE: return {**base, "side": "SELL", "score": ss, "reasons": sr}
    return None


def analyzer_loop(name):
    sig_file = f"signals_{name}.json"
    symbols = ACCOUNTS[name]["symbols"]
    while states[name]["analyzer"]:
        if emergency or os.path.exists(f"STOP_{name}") or os.path.exists("STOP"):
            states[name]["analyzer"] = False; break
        try:
            new_sigs = []
            for sym in symbols:
                if not states[name]["analyzer"]: break
                try:
                    sig = analyze_symbol(name, sym)
                    if sig:
                        new_sigs.append(sig)
                        log(name, f"🎯 {sym} {sig['side']} | امتیاز={sig['score']}")
                except Exception as e:
                    log(name, f"❌ تحلیل {sym}: {e}")
            data = load_json(sig_file, {"signals": []})
            cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
            data["signals"] = [s for s in data["signals"] if s["timestamp"] > cutoff]
            data["signals"].extend(new_sigs)
            data["last_update"] = datetime.now().isoformat()
            save_json(sig_file, data)
            states[name]["last_analyze"] = datetime.now().strftime("%H:%M:%S")
        except Exception as e:
            log(name, f"❌ analyzer: {e}")
        for _ in range(ANALYZE_INTERVAL):
            if not states[name]["analyzer"] or emergency or os.path.exists("STOP"): break
            time.sleep(1)


# ===== Trader =====

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)
def add_pnl(state, amt):
    k = str(date.today()); state["daily_pnl"][k] = state["daily_pnl"].get(k, 0.0) + amt
def calc_qty(cap, entry, sl, risk_pct):
    r_amt = cap * risk_pct; pu = abs(entry - sl)
    return round(r_amt / pu, 6) if pu > 0 else 0

def manage_open(name, state):
    c = clients[name]
    still = []
    for t in state["trades"]:
        try:
            price = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
            sd, en, sl, tp, q = t["side"], t["entry"], t["sl"], t["tp"], t["qty"]
            hsl = (price <= sl) if sd == "BUY" else (price >= sl)
            htp = (price >= tp) if sd == "BUY" else (price <= tp)
            if hsl or htp:
                reason = "SL" if hsl else "TP"
                opp = "SELL" if sd == "BUY" else "BUY"
                try: c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=q)
                except Exception as e: log(name, f"⚠️ {t['symbol']}: {e}")
                pnl = (price-en)*q if sd=="BUY" else (en-price)*q
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": reason, "pnl": round(pnl, 4)})
                state["history"].append(t)
                log(name, f"✅ {t['symbol']} ({reason}) | PnL={pnl:.4f}")
            else:
                still.append(t)
        except Exception as e:
            log(name, f"❌ {t['symbol']}: {e}"); still.append(t)
    state["trades"] = still

def open_trade(name, sig, cap):
    c = clients[name]
    risk_pct = ACCOUNTS[name]["risk_per_trade"]
    sym, side, entry = sig["symbol"], sig["side"], float(sig["price"])
    if side == "BUY":
        sl, tp = round(entry*(1-STOP_LOSS_PCT),2), round(entry*(1+TAKE_PROFIT_PCT),2)
    else:
        sl, tp = round(entry*(1+STOP_LOSS_PCT),2), round(entry*(1-TAKE_PROFIT_PCT),2)
    q = calc_qty(cap, entry, sl, risk_pct)
    if q <= 0: return None
    order = c.create_order(symbol=sym, side=side, type="MARKET", quantity=q)
    fill = float(order.get("fills",[{}])[0].get("price", entry))
    opp = "SELL" if side == "BUY" else "BUY"
    try:
        c.create_oco_order(symbol=sym, side=opp, quantity=q,
            price=str(tp), stopPrice=str(sl), stopLimitPrice=str(sl),
            stopLimitTimeInForce="GTC")
    except Exception as e: log(name, f"⚠️ OCO: {e}")
    return {"symbol": sym, "side": side, "qty": q, "entry": fill,
            "sl": sl, "tp": tp, "score": sig["score"],
            "opened_at": str(datetime.now()), "order_id": order["orderId"]}

def consume_signals(name, state, cap):
    sig_file = f"signals_{name}.json"
    data = load_json(sig_file, {"signals": []})
    now = datetime.now()
    used = set(state.get("used_signal_ids", []))
    for sig in data.get("signals", []):
        try:
            if sig["score"] < MIN_SCORE: continue
            age = (now - datetime.fromisoformat(sig["timestamp"])).total_seconds()
            if age > MAX_SIGNAL_AGE_SEC: continue
            sid = f"{sig['symbol']}_{sig['timestamp']}"
            if sid in used: continue
            if any(t["symbol"] == sig["symbol"] for t in state["trades"]): continue
            tr = open_trade(name, sig, cap)
            if tr:
                state["trades"].append(tr); used.add(sid)
                log(name, f"🎯 {sig['side']} {sig['symbol']} | امتیاز={sig['score']}")
        except Exception as e: log(name, f"❌ سیگنال: {e}")
    state["used_signal_ids"] = list(used)[-200:]

def trader_loop(name):
    state_file = f"state_{name}.json"
    daily_limit = ACCOUNTS[name]["daily_loss_limit"]
    while states[name]["trader"]:
        if emergency or os.path.exists(f"STOP_{name}") or os.path.exists("STOP"):
            states[name]["trader"] = False; break
        try:
            with locks[name]:
                state = load_json(state_file,
                    {"trades": [], "history": [], "daily_pnl": {}, "used_signal_ids": []})
                if state["trades"]: manage_open(name, state)
                try:
                    c = clients[name]
                    cap = float([b for b in c.get_account()["balances"]
                                 if b["asset"] == "USDT"][0]["free"])
                except Exception: cap = 0
                if today_pnl(state) > -cap * daily_limit:
                    consume_signals(name, state, cap)
                else:
                    log(name, "🛑 سقف زیان روزانه")
                save_json(state_file, state)
                states[name]["last_cycle"] = datetime.now().strftime("%H:%M:%S")
        except Exception as e:
            log(name, f"❌ trader: {e}")
        for _ in range(TRADER_INTERVAL):
            if not states[name]["trader"] or emergency or os.path.exists("STOP"): break
            time.sleep(1)


# ===== Dashboard =====

DASHBOARD = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا - چند حساب</title>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:12px}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px}
h1{font-size:18px;margin:0 0 12px;color:#38bdf8}
h2{font-size:15px;margin:0 0 8px;color:#38bdf8}
.btn{padding:8px 12px;border:none;border-radius:6px;font-size:13px;cursor:pointer;margin:2px;color:#fff;font-family:Tahoma}
.green{background:#16a34a}.red{background:#dc2626}.orange{background:#ea580c}.blue{background:#2563eb}
.row{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid #334155;font-size:13px}
.trade{padding:6px;background:#0f172a;border-radius:5px;margin-bottom:4px;font-size:11px}
.sig{padding:6px;background:#0f172a;border-radius:5px;margin-bottom:4px;font-size:11px}
.badge{display:inline-block;padding:2px 6px;border-radius:3px;font-size:10px;font-weight:bold}
.buy{background:#16a34a}.sell{background:#dc2626}
.acct{border:1px solid #334155;border-radius:8px;padding:12px;margin-bottom:12px}
</style></head><body>
<h1>🤖 مدیر دنا — چند حساب مستقل</h1>
<div id="accounts"></div>
<div class="card">
<button class="btn red" onclick="if(confirm('همه حساب‌ها اضطراری؟'))call('/api/emergency')">🛑 اضطراری همه</button>
</div>
<script>
async function call(p,acct){const r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},
body:acct?JSON.stringify({account:acct}):'{}'});const j=await r.json();alert(j.message);refresh();}
async function refresh(){
  try{
    const r=await fetch('/api/status');const j=await r.json();
    let html='';
    for(const [name,info] of Object.entries(j.accounts)){
      html+=`<div class="acct"><h2>${name}</h2>
      <div class="row"><span>تحلیل‌گر:</span><span>${info.analyzer?'🟢':'⚪'}</span></div>
      <div class="row"><span>معامله‌گر:</span><span>${info.trader?'🟢':'⚪'}</span></div>
      <div class="row"><span>سرمایه:</span><span>${info.capital} USDT</span></div>
      <div class="row"><span>P&L امروز:</span><span>${info.pnl}</span></div>
      <div class="row"><span>معاملات باز:</span><span>${info.trades.length}</span></div>
      <div style="margin-top:8px">
      <button class="btn green" onclick="call('/api/start',${JSON.stringify(name)})">▶️ شروع</button>
      <button class="btn orange" onclick="call('/api/stop',${JSON.stringify(name)})">⏸️ توقف</button>
      <button class="btn red" onclick="if(confirm('اضطراری ${name}؟'))call('/api/emergency_account',${JSON.stringify(name)})">🛑</button>
      </div>`;
      if(info.signals.length){
        html+='<div style="margin-top:8px"><b>سیگنال‌ها:</b>';
        for(const s of info.signals){
          const bc=s.side==='BUY'?'buy':'sell';
          html+=`<div class="sig"><span class="badge ${bc}">${s.side}</span> <b>${s.symbol}</b> | امتیاز=${s.score} | ${s.price}</div>`;
        }
        html+='</div>';
      }
      if(info.trades.length){
        html+='<div style="margin-top:8px"><b>معاملات باز:</b>';
        for(const t of info.trades){
          html+=`<div class="trade"><b>${t.symbol}</b> ${t.side} | qty=${t.qty} | entry=${t.entry} | SL=${t.sl} | TP=${t.tp}</div>`;
        }
        html+='</div>';
      }
      html+='</div>';
    }
    document.getElementById('accounts').innerHTML=html;
  }catch(e){console.error(e);}
}
setInterval(refresh,3000);refresh();
</script></body></html>"""

@app.route('/')
def index(): return DASHBOARD

@app.route('/api/start', methods=['POST'])
def api_start():
    from flask import request
    global emergency
    emergency = False
    name = request.get_json(silent=True, force=True).get("account")
    if name not in ACCOUNTS:
        return jsonify({"message": "حساب نامعتبر"})
    if not states[name]["analyzer"]:
        states[name]["analyzer"] = True
        states[name]["trader"] = True
        t1 = threading.Thread(target=analyzer_loop, args=(name,), daemon=True)
        t2 = threading.Thread(target=trader_loop, args=(name,), daemon=True)
        threads[name] = {"analyzer": t1, "trader": t2}
        t1.start(); t2.start()
        log(name, "▶️ شروع شد")
        return jsonify({"message": f"{name} شروع شد ✅"})
    return jsonify({"message": f"{name} قبلاً فعال است"})

@app.route('/api/stop', methods=['POST'])
def api_stop():
    from flask import request
    name = request.get_json(silent=True, force=True).get("account")
    if name not in ACCOUNTS: return jsonify({"message": "نامعتبر"})
    states[name]["analyzer"] = False
    states[name]["trader"] = False
    log(name, "⏸️ متوقف")
    return jsonify({"message": f"{name} متوقف شد"})

def emergency_close(name):
    c = clients[name]
    state_file = f"state_{name}.json"
    with locks[name]:
        state = load_json(state_file, {"trades": [], "history": [], "daily_pnl": {}})
        for t in list(state["trades"]):
            try:
                opp = "SELL" if t["side"] == "BUY" else "BUY"
                c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=t["qty"])
                price = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
                pnl = (price-t["entry"])*t["qty"] if t["side"]=="BUY" else (t["entry"]-price)*t["qty"]
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": "EMERGENCY", "pnl": round(pnl, 4)})
                state["history"].append(t)
            except Exception as e: log(name, f"❌ {t['symbol']}: {e}")
        state["trades"] = []
        save_json(state_file, state)

@app.route('/api/emergency_account', methods=['POST'])
def api_em_acct():
    from flask import request
    name = request.get_json(silent=True, force=True).get("account")
    if name not in ACCOUNTS: return jsonify({"message": "نامعتبر"})
    states[name]["analyzer"] = False
    states[name]["trader"] = False
    emergency_close(name)
    log(name, "🛑 اضطراری")
    return jsonify({"message": f"🛑 {name} اضطراری"})

@app.route('/api/emergency', methods=['POST'])
def api_em_all():
    global emergency
    emergency = True
    for name in ACCOUNTS:
        states[name]["analyzer"] = False
        states[name]["trader"] = False
        emergency_close(name)
        log(name, "🛑 اضطراری همه")
    return jsonify({"message": "🛑 همه اضطراری"})

@app.route('/api/status')
def api_status():
    out = {}
    for name in ACCOUNTS:
        state = load_json(f"state_{name}.json",
            {"trades": [], "history": [], "daily_pnl": {}})
        sigs = load_json(f"signals_{name}.json", {"signals": []})
        try:
            c = clients[name]
            cap = float([b for b in c.get_account()["balances"]
                         if b["asset"] == "USDT"][0]["free"])
        except Exception: cap = 0
        out[name] = {
            "analyzer": states[name]["analyzer"],
            "trader": states[name]["trader"],
            "capital": round(cap, 2),
            "pnl": round(today_pnl(state), 4),
            "trades": state["trades"],
            "signals": sigs.get("signals", [])[-5:],
            "history": state["history"][-10:]
        }
    return jsonify({"accounts": out})


if __name__ == "__main__":
    from binance.client import Client
    for name, cfg in ACCOUNTS.items():
        if "کلید_" in cfg["api_key"]:
            print(f"❌ {name}: کلیدها را جایگزین کن"); exit()
        clients[name] = Client(cfg["api_key"], cfg["api_secret"],
                               testnet=cfg["testnet"])
        states[name] = {"analyzer": False, "trader": False,
                        "last_analyze": "—", "last_cycle": "—"}
        locks[name] = threading.Lock()
        log(name, "✅ کلاینت آماده شد")
    print(f"🌐 پنل: http://localhost:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False)
