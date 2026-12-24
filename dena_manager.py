# ==========================================
# دنا - قدم ۱۴: هماهنگ‌کننده (اجرای هر دو ربات با یک دستور)
# ==========================================
# 📘 این فایل هر دو ربات (تحلیل‌گر + معامله‌گر) را همزمان اجرا می‌کند:
#    - تحلیل‌گر در نخ (Thread) جدا
#    - معامله‌گر در نخ جدا
#    - پنل وب برای کنترل و مشاهده هر دو
#    - Kill Switch مشترک (فایل STOP یا دکمه اضطراری)
# ==========================================

import json, os, time, threading, traceback
from datetime import datetime, date, timedelta
from flask import Flask, jsonify

# ===== Config =====
API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
TIMEFRAME = "15m"
LIMIT = 200
ANALYZE_INTERVAL = 60
TRADER_INTERVAL = 15
MIN_SCORE = 60
MAX_SIGNAL_AGE_SEC = 120
RISK_PER_TRADE = 0.01
DAILY_LOSS_LIMIT = 0.03
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04

SIGNALS_FILE = "signals.json"
STATE_FILE   = "trader_state.json"
PORT = 5000

app = Flask(__name__)
running = False
emergency = False
analyzer_running = False
trader_running = False
last_analyze = "—"
last_trade_cycle = "—"
client = None
trading_lock = threading.Lock()
analyzer_thread = None
trader_thread = None


# ===== Utils =====

def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open("dena_log.txt", "a", encoding="utf-8") as f:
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
        trs.append(max(hi[i] - lo[i], abs(hi[i] - cl[i-1]), abs(lo[i] - cl[i-1])))
    return sum(trs[-per:]) / per
def stoch(hi, lo, cl, k=14, d=3):
    hh = max(hi[-k:]); ll = min(lo[-k:])
    if hh == ll: return 50, 50
    kv = (cl[-1] - ll) / (hh - ll) * 100
    ks = []
    for i in range(-d, 0):
        h = max(hi[i-k+1:i+1]); l = min(lo[i-k+1:i+1])
        ks.append(50 if h == l else (cl[i] - l) / (h - l) * 100)
    return kv, sum(ks) / len(ks)
def detect_patterns(kl):
    if len(kl) < 3: return []
    o = [float(k[1]) for k in kl[-3:]]
    h = [float(k[2]) for k in kl[-3:]]
    l = [float(k[3]) for k in kl[-3:]]
    c = [float(k[4]) for k in kl[-3:]]
    pats = []
    bp, bc = abs(c[1]-o[1]), abs(c[2]-o[2])
    if bc > bp*1.5:
        if c[2]>o[2] and c[1]<o[1] and c[2]>o[1] and o[2]<c[1]:
            pats.append(("Bullish Engulfing","buy"))
        if c[2]<o[2] and c[1]>o[1] and c[2]<o[1] and o[2]>c[1]:
            pats.append(("Bearish Engulfing","sell"))
    b = abs(c[2]-o[2]); lw = min(c[2],o[2])-l[2]; up = h[2]-max(c[2],o[2])
    if b>0 and lw>b*2 and up<b*0.5: pats.append(("Hammer","buy"))
    if b>0 and up>b*2 and lw<b*0.5: pats.append(("Shooting Star","sell"))
    if b < (h[2]-l[2])*0.1: pats.append(("Doji","neutral"))
    if all(c[i]>o[i] for i in [0,1,2]) and c[2]>c[1]>c[0]:
        pats.append(("Three White Soldiers","buy"))
    if all(c[i]<o[i] for i in [0,1,2]) and c[2]<c[1]<c[0]:
        pats.append(("Three Black Crows","sell"))
    return pats


# ===== Analyzer =====

def analyze_symbol(symbol, c):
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

    base = {
        "symbol": symbol, "price": price, "atr": av,
        "indicators": {"rsi": round(r,2), "ma20": round(ma20,2),
                       "ma50": round(ma50,2), "ma200": round(ma200,2),
                       "macd": round(m,4), "stoch_k": round(sk,1)},
        "patterns": [p[0] for p in pats],
        "timestamp": datetime.now().isoformat()
    }
    if bs >= ss and bs >= MIN_SCORE:
        return {**base, "side": "BUY", "score": bs, "reasons": br}
    if ss > bs and ss >= MIN_SCORE:
        return {**base, "side": "SELL", "score": ss, "reasons": sr}
    return None

def analyzer_loop():
    global analyzer_running, last_analyze
    while analyzer_running:
        if emergency or os.path.exists("STOP"):
            analyzer_running = False; break
        try:
            new_sigs = []
            for sym in WATCH_SYMBOLS:
                if not analyzer_running: break
                try:
                    sig = analyze_symbol(sym, client)
                    if sig:
                        new_sigs.append(sig)
                        log(f"🎯 {sym} {sig['side']} | امتیاز={sig['score']}")
                except Exception as e:
                    log(f"❌ تحلیل {sym}: {e}")
            data = load_json(SIGNALS_FILE, {"signals": []})
            cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
            data["signals"] = [s for s in data["signals"] if s["timestamp"] > cutoff]
            data["signals"].extend(new_sigs)
            data["last_update"] = datetime.now().isoformat()
            save_json(SIGNALS_FILE, data)
            last_analyze = datetime.now().strftime("%H:%M:%S")
        except Exception as e:
            log(f"❌ analyzer: {e}\n{traceback.format_exc()}")
        for _ in range(ANALYZE_INTERVAL):
            if not analyzer_running or emergency or os.path.exists("STOP"): break
            time.sleep(1)


# ===== Trader =====

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)
def add_pnl(state, amt):
    k = str(date.today()); state["daily_pnl"][k] = state["daily_pnl"].get(k, 0.0) + amt
def calc_qty(cap, entry, sl):
    r_amt = cap * RISK_PER_TRADE; pu = abs(entry - sl)
    return round(r_amt / pu, 6) if pu > 0 else 0

def manage_open(c, state):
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
                try:
                    c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=q)
                except Exception as e: log(f"⚠️ {t['symbol']}: {e}")
                pnl = (price-en)*q if sd=="BUY" else (en-price)*q
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": reason, "pnl": round(pnl, 4)})
                state["history"].append(t)
                log(f"✅ {t['symbol']} ({reason}) | PnL={pnl:.4f}")
            else:
                still.append(t)
        except Exception as e:
            log(f"❌ {t['symbol']}: {e}"); still.append(t)
    state["trades"] = still

def open_trade(c, sig, cap):
    sym, side, entry = sig["symbol"], sig["side"], float(sig["price"])
    if side == "BUY":
        sl, tp = round(entry*(1-STOP_LOSS_PCT),2), round(entry*(1+TAKE_PROFIT_PCT),2)
    else:
        sl, tp = round(entry*(1+STOP_LOSS_PCT),2), round(entry*(1-TAKE_PROFIT_PCT),2)
    q = calc_qty(cap, entry, sl)
    if q <= 0: return None
    order = c.create_order(symbol=sym, side=side, type="MARKET", quantity=q)
    fill = float(order.get("fills",[{}])[0].get("price", entry))
    opp = "SELL" if side == "BUY" else "BUY"
    try:
        c.create_oco_order(symbol=sym, side=opp, quantity=q,
            price=str(tp), stopPrice=str(sl), stopLimitPrice=str(sl),
            stopLimitTimeInForce="GTC")
    except Exception as e: log(f"⚠️ OCO: {e}")
    return {"symbol": sym, "side": side, "qty": q, "entry": fill,
            "sl": sl, "tp": tp, "score": sig["score"],
            "opened_at": str(datetime.now()), "order_id": order["orderId"]}

def consume_signals(c, state, cap):
    data = load_json(SIGNALS_FILE, {"signals": []})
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
            tr = open_trade(c, sig, cap)
            if tr:
                state["trades"].append(tr); used.add(sid)
                log(f"🎯 {sig['side']} {sig['symbol']} | امتیاز={sig['score']}")
        except Exception as e: log(f"❌ سیگنال: {e}")
    state["used_signal_ids"] = list(used)[-200:]

def trader_loop():
    global trader_running, last_trade_cycle
    while trader_running:
        if emergency or os.path.exists("STOP"):
            trader_running = False; break
        try:
            with trading_lock:
                state = load_json(STATE_FILE,
                    {"trades": [], "history": [], "daily_pnl": {}, "used_signal_ids": []})
                if state["trades"]: manage_open(client, state)
                try:
                    cap = float([b for b in client.get_account()["balances"]
                                 if b["asset"] == "USDT"][0]["free"])
                except Exception: cap = 0
                if today_pnl(state) > -cap * DAILY_LOSS_LIMIT:
                    consume_signals(client, state, cap)
                else:
                    log("🛑 سقف زیان روزانه")
                save_json(STATE_FILE, state)
                last_trade_cycle = datetime.now().strftime("%H:%M:%S")
        except Exception as e:
            log(f"❌ trader: {e}\n{traceback.format_exc()}")
        for _ in range(TRADER_INTERVAL):
            if not trader_running or emergency or os.path.exists("STOP"): break
            time.sleep(1)


# ===== Dashboard =====

DASHBOARD = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا - مدیر</title>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:12px}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px}
h1{font-size:18px;margin:0 0 12px;color:#38bdf8}
h3{font-size:14px;margin:0 0 10px;color:#94a3b8}
.btn{padding:10px 16px;border:none;border-radius:8px;font-size:14px;
     cursor:pointer;margin:4px;color:#fff;font-family:Tahoma}
.green{background:#16a34a}.red{background:#dc2626}.orange{background:#ea580c}
.row{display:flex;justify-content:space-between;padding:6px 0;
     border-bottom:1px solid #334155;font-size:13px}
.trade{padding:8px;background:#0f172a;border-radius:6px;margin-bottom:6px;font-size:12px}
.sig{padding:8px;background:#0f172a;border-radius:6px;margin-bottom:6px;font-size:12px}
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:bold}
.buy{background:#16a34a}.sell{background:#dc2626}
</style></head><body>
<h1>🤖 مدیر دنا (دو ربات)</h1>
<div class="card">
<h3>وضعیت</h3>
<div class="row"><span>وضعیت کلی:</span><span id="status">—</span></div>
<div class="row"><span>تحلیل‌گر:</span><span id="a">—</span></div>
<div class="row"><span>معامله‌گر:</span><span id="t">—</span></div>
<div class="row"><span>آخرین تحلیل:</span><span id="la">—</span></div>
<div class="row"><span>آخرین چرخه معامله:</span><span id="lt">—</span></div>
<div class="row"><span>سرمایه:</span><span id="cap">—</span></div>
<div class="row"><span>P&L امروز:</span><span id="pnl">—</span></div>
<div style="margin-top:10px">
<button class="btn green" onclick="call('/api/start')">▶️ شروع هر دو</button>
<button class="btn orange" onclick="call('/api/stop')">⏸️ توقف</button>
<button class="btn red" onclick="if(confirm('همه بسته شود؟'))call('/api/emergency')">🛑 اضطراری</button>
</div>
</div>
<div class="card"><h3>🎯 سیگنال‌های فعال تحلیل‌گر</h3><div id="signals">—</div></div>
<div class="card"><h3>📋 معاملات باز</h3><div id="trades">—</div></div>
<div class="card"><h3>📜 تاریخچه (۱۰ مورد آخر)</h3><div id="hist">—</div></div>
<script>
async function call(p){const r=await fetch(p,{method:'POST'});
const j=await r.json();alert(j.message);refresh();}
async function refresh(){
  try{
    const r=await fetch('/api/status');const j=await r.json();
    document.getElementById('status').textContent=j.running?'🟢 فعال':(j.emergency?'🔴 اضطراری':'⚪ متوقف');
    document.getElementById('a').textContent=j.analyzer_running?'🟢 در حال تحلیل':'⚪ متوقف';
    document.getElementById('t').textContent=j.trader_running?'🟢 در حال معامله':'⚪ متوقف';
    document.getElementById('la').textContent=j.last_analyze;
    document.getElementById('lt').textContent=j.last_trade_cycle;
    document.getElementById('cap').textContent=j.capital+' USDT';
    document.getElementById('pnl').textContent=j.pnl;
    let sh='';
    for(const s of j.signals){
      const bc=s.side==='BUY'?'buy':'sell';
      sh+=`<div class="sig"><span class="badge ${bc}">${s.side}</span> <b>${s.symbol}</b> | امتیاز=${s.score} | قیمت=${s.price}<br><small style="color:#94a3b8">${(s.reasons||[]).slice(0,3).join(' • ')}</small></div>`;
    }
    document.getElementById('signals').innerHTML=sh||'<span style="color:#64748b">—</span>';
    let th='';
    for(const t of j.trades){
      th+=`<div class="trade"><b>${t.symbol}</b> ${t.side} | qty=${t.qty} | entry=${t.entry} | SL=${t.sl} | TP=${t.tp}</div>`;
    }
    document.getElementById('trades').innerHTML=th||'<span style="color:#64748b">—</span>';
    let hh='';
    for(const h of j.history.slice(-10).reverse()){
      const cls=h.pnl>=0?'color:#22c55e':'color:#ef4444';
      hh+=`<div class="trade"><b>${h.symbol}</b> ${h.side} | ${h.reason||''} | <span style="${cls}">PnL=${h.pnl}</span></div>`;
    }
    document.getElementById('hist').innerHTML=hh||'<span style="color:#64748b">—</span>';
  }catch(e){}
}
setInterval(refresh,3000);refresh();
</script></body></html>"""

@app.route('/')
def index(): return DASHBOARD

@app.route('/api/start', methods=['POST'])
def api_start():
    global running, emergency, analyzer_running, trader_running, analyzer_thread, trader_thread
    emergency = False
    if not running:
        running = True
        analyzer_running = True
        trader_running = True
        analyzer_thread = threading.Thread(target=analyzer_loop, daemon=True)
        trader_thread = threading.Thread(target=trader_loop, daemon=True)
        analyzer_thread.start(); trader_thread.start()
        log("▶️ هر دو ربات شروع شدند")
        return jsonify({"message": "هر دو ربات فعال شدند ✅"})
    return jsonify({"message": "قبلاً فعال است"})

@app.route('/api/stop', methods=['POST'])
def api_stop():
    global running, analyzer_running, trader_running
    running = False; analyzer_running = False; trader_running = False
    log("⏸️ متوقف شد")
    return jsonify({"message": "متوقف شد ⏸️"})

@app.route('/api/emergency', methods=['POST'])
def api_emergency():
    global running, emergency, analyzer_running, trader_running
    running = False; emergency = True
    analyzer_running = False; trader_running = False
    log("🛑 اضطراری")
    try:
        with trading_lock:
            state = load_json(STATE_FILE,
                {"trades": [], "history": [], "daily_pnl": {}})
            for t in list(state["trades"]):
                try:
                    opp = "SELL" if t["side"] == "BUY" else "BUY"
                    client.create_order(symbol=t["symbol"], side=opp,
                                        type="MARKET", quantity=t["qty"])
                    price = float(client.get_symbol_ticker(symbol=t["symbol"])["price"])
                    pnl = (price-t["entry"])*t["qty"] if t["side"]=="BUY" else (t["entry"]-price)*t["qty"]
                    add_pnl(state, pnl)
                    t.update({"closed_at": str(datetime.now()), "close_price": price,
                              "reason": "EMERGENCY", "pnl": round(pnl, 4)})
                    state["history"].append(t)
                except Exception as e: log(f"❌ بستن {t['symbol']}: {e}")
            state["trades"] = []
            save_json(STATE_FILE, state)
    except Exception as e: log(f"❌ اضطراری: {e}")
    return jsonify({"message": "🛑 اضطراری اجرا شد"})

@app.route('/api/status')
def api_status():
    state = load_json(STATE_FILE, {"trades": [], "history": [], "daily_pnl": {}})
    sigs = load_json(SIGNALS_FILE, {"signals": []})
    try:
        cap = float([b for b in client.get_account()["balances"]
                     if b["asset"] == "USDT"][0]["free"])
    except Exception: cap = 0
    return jsonify({
        "running": running, "emergency": emergency,
        "analyzer_running": analyzer_running, "trader_running": trader_running,
        "last_analyze": last_analyze, "last_trade_cycle": last_trade_cycle,
        "capital": round(cap, 2), "pnl": round(today_pnl(state), 4),
        "signals": sigs.get("signals", [])[-10:],
        "trades": state["trades"], "history": state["history"][-20:]
    })

if __name__ == "__main__":
    from binance.client import Client
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); exit()
    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 مدیر دنا راه افتاد")
    print(f"🌐 پنل: http://localhost:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False)
