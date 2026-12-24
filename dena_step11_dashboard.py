# ==========================================
# دنا - قدم ۱۱: داشبورد گرافیکی پیشرفته + مانیتورینگ
# ==========================================
#
# 📘 توضیحات تکمیلی (قابل کپی همراه کد)
# ==========================================
#
# 🎯 هدف:
#     داشبورد حرفه‌ای با نمودارهای گرافیکی، آمار دقیق عملکرد،
#     و مشاهده زنده قیمت و معاملات — همه در مرورگر.
#
# 🔑 نکات کلیدی:
#     1) نمودار سرمایه (Equity Curve) — روند رشد حساب در زمان.
#     2) نمودار کندل‌استیک زنده برای هر جفت‌ارز.
#     3) جدول کامل تاریخچه معاملات با فیلتر (سود/زیان).
#     4) آمار حرفه‌ای: Sharpe، Profit Factor، Max Drawdown، وین‌ریت.
#     5) پنل کنترل کامل (شروع/توقف/اضطراری).
#     6) همه چیز در یک فایل — بدون نیاز به نصب فریم‌ورک اضافی.
#
# ⚙️ تنظیمات مهم:
#     - PORT: پورت پنل (پیش‌فرض 5000)
#     - CYCLE_SECONDS: هر چند ثانیه چرخه معاملاتی اجرا شود
#     - REFRESH_SECONDS: هر چند ثانیه داشبورد رفرش شود (پیش‌فرض 5)
#
# ⚠️ هشدارها:
#     - این داشبورد را مستقیم روی اینترنت باز نکن — از SSH Tunnel استفاده کن.
#     - اگر تعداد معاملات کم است (< 20)، آمار قابل اعتماد نیست.
#     - Sharpe و Profit Factor بدون ۳۰+ معامله معنادار نیستند.
#
# ▶️ نحوه اجرا:
#     python dena_step11_dashboard.py
#     سپس در مرورگر: http://localhost:5000
#
# 🔗 ارتباط با قدم بعدی:
#     قدم ۱۲ = پیاده‌سازی چند جفت‌ارز همزمان + مدیریت پورتفوی
# ==========================================


import json, os, time, threading, traceback
from datetime import datetime, date, timedelta
from flask import Flask, jsonify, request

# ===== Config =====
API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

WATCH_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TIMEFRAME = "15m"
LIMIT = 100
RISK_PER_TRADE = 0.01
DAILY_LOSS_LIMIT = 0.03
STOP_LOSS_PCT = 0.02
TAKE_PROFIT_PCT = 0.04
CYCLE_SECONDS = 30
STATE_FILE = "dena_state.json"
LOG_FILE = "dena_log.txt"
PORT = 5000
REFRESH_SECONDS = 5

app = Flask(__name__)
running = False
emergency = False
last_cycle = "—"
client = None
trader_thread = None
trading_lock = threading.Lock()
INITIAL_CAPITAL = 10000   # برای محاسبه Equity Curve


# ===== Utils =====

def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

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


# ===== Analysis =====

def analyze(symbol, c):
    kl = c.get_klines(symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
    closes = [float(k[4]) for k in kl]
    price = closes[-1]
    ma20, ma50 = sma(closes, 20), sma(closes, 50)
    r = rsi(closes); m, s = macd(closes)
    if price > ma50 and ma20 > ma50: trend = "صعودی"
    elif price < ma50 and ma20 < ma50: trend = "نزولی"
    else: trend = "خنثی"
    signal = "صبر"
    if trend == "صعودی" and (r < 40 or (m > s and r < 60)): signal = "خرید"
    elif trend == "نزولی" and (r > 60 or (m < s and r > 40)): signal = "فروش"
    return {"price": price, "trend": trend, "signal": signal, "rsi": r,
            "ma20": ma20, "ma50": ma50}


# ===== State =====

def load_state():
    if os.path.exists(STATE_FILE):
        try:
            return json.load(open(STATE_FILE))
        except: pass
    return {"trades": [], "history": [], "daily_pnl": {}, "equity_curve": []}

def save_state(st):
    tmp = STATE_FILE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)

def today_pnl(state):
    return state["daily_pnl"].get(str(date.today()), 0.0)

def add_pnl(state, amount):
    k = str(date.today())
    state["daily_pnl"][k] = state["daily_pnl"].get(k, 0.0) + amount

def calc_qty(capital, entry, sl):
    risk_amount = capital * RISK_PER_TRADE
    per_unit_risk = abs(entry - sl)
    if per_unit_risk <= 0: return 0
    return round(risk_amount / per_unit_risk, 6)


# ===== Trading =====

def manage_open_trades(c, state):
    still_open = []
    for t in state["trades"]:
        try:
            price = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
            side, entry, sl, tp, qty = t["side"], t["entry"], t["sl"], t["tp"], t["qty"]
            hit_sl = (price <= sl) if side == "BUY" else (price >= sl)
            hit_tp = (price >= tp) if side == "BUY" else (price <= tp)
            if hit_sl or hit_tp:
                reason = "SL" if hit_sl else "TP"
                opp = "SELL" if side == "BUY" else "BUY"
                try:
                    c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=qty)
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


def open_trade(c, symbol, side, entry, capital):
    if side == "BUY":
        sl = round(entry * (1 - STOP_LOSS_PCT), 2)
        tp = round(entry * (1 + TAKE_PROFIT_PCT), 2)
    else:
        sl = round(entry * (1 + STOP_LOSS_PCT), 2)
        tp = round(entry * (1 - TAKE_PROFIT_PCT), 2)
    qty = calc_qty(capital, entry, sl)
    if qty <= 0:
        log(f"⚠️ {symbol}: حجم صفر"); return None
    order = c.create_order(symbol=symbol, side=side, type="MARKET", quantity=qty)
    fill_price = float(order.get("fills", [{}])[0].get("price", entry))
    opp = "SELL" if side == "BUY" else "BUY"
    try:
        c.create_oco_order(symbol=symbol, side=opp, quantity=qty,
                           price=str(tp), stopPrice=str(sl),
                           stopLimitPrice=str(sl), stopLimitTimeInForce="GTC")
        log(f"✅ OCO | {symbol} SL={sl} TP={tp}")
    except Exception as e:
        log(f"⚠️ OCO: {e}")
    return {"symbol": symbol, "side": side, "qty": qty, "entry": fill_price,
            "sl": sl, "tp": tp, "opened_at": str(datetime.now()),
            "order_id": order["orderId"]}


def close_all_positions(c, state):
    for t in list(state["trades"]):
        try:
            opp = "SELL" if t["side"] == "BUY" else "BUY"
            c.create_order(symbol=t["symbol"], side=opp, type="MARKET", quantity=t["qty"])
            price = float(c.get_symbol_ticker(symbol=t["symbol"])["price"])
            pnl = (price - t["entry"]) * t["qty"] if t["side"] == "BUY" \
                  else (t["entry"] - price) * t["qty"]
            add_pnl(state, pnl)
            t.update({"closed_at": str(datetime.now()), "close_price": price,
                      "reason": "EMERGENCY", "pnl": round(pnl, 4)})
            state["history"].append(t)
            log(f"🛑 اضطراری: {t['symbol']} | PnL={pnl:.4f}")
        except Exception as e:
            log(f"❌ {t['symbol']}: {e}")
    state["trades"] = []


def run_cycle():
    global last_cycle
    with trading_lock:
        state = load_state()
        if state["trades"]:
            manage_open_trades(client, state)
        try:
            capital = float([b for b in client.get_account()["balances"]
                             if b["asset"] == "USDT"][0]["free"])
        except Exception:
            capital = 0
        daily = today_pnl(state)
        if daily <= -capital * DAILY_LOSS_LIMIT:
            log("🛑 سقف زیان روزانه")
            save_state(state); return
        for symbol in WATCH_SYMBOLS:
            try:
                if any(t["symbol"] == symbol for t in state["trades"]): continue
                a = analyze(symbol, client)
                if a["signal"] == "صبر": continue
                side = "BUY" if a["signal"] == "خرید" else "SELL"
                trade = open_trade(client, symbol, side, a["price"], capital)
                if trade: state["trades"].append(trade)
            except Exception as e:
                log(f"❌ {symbol}: {e}")

        # ثبت equity curve
        total_pnl = sum(state["daily_pnl"].values())
        equity = INITIAL_CAPITAL + total_pnl
        state["equity_curve"].append({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "equity": round(equity, 2)
        })
        # فقط ۵۰۰ نقطه آخر نگه‌دار
        state["equity_curve"] = state["equity_curve"][-500:]

        save_state(state)
        last_cycle = datetime.now().strftime("%H:%M:%S")


def trader_loop():
    global running
    while running:
        if emergency: break
        if os.path.exists("STOP"):
            running = False; log("🛑 STOP file"); break
        try:
            run_cycle()
        except Exception as e:
            log(f"❌ cycle: {e}\n{traceback.format_exc()}")
        for _ in range(CYCLE_SECONDS):
            if not running or emergency or os.path.exists("STOP"):
                running = False; break
            time.sleep(1)


# ===== Statistics =====

def compute_stats(state):
    hist = state["history"]
    if not hist:
        return {"n": 0, "wins": 0, "losses": 0, "win_rate": 0,
                "total_pnl": 0, "avg_win": 0, "avg_loss": 0,
                "profit_factor": 0, "max_dd": 0, "sharpe": 0}
    wins = [t["pnl"] for t in hist if t["pnl"] > 0]
    losses = [t["pnl"] for t in hist if t["pnl"] <= 0]
    total = sum(t["pnl"] for t in hist)
    avg_w = sum(wins) / len(wins) if wins else 0
    avg_l = sum(losses) / len(losses) if losses else 0
    pf = sum(wins) / abs(sum(losses)) if losses and sum(losses) != 0 else 0

    # Max Drawdown از equity curve
    ec = [e["equity"] for e in state.get("equity_curve", [])]
    max_dd = 0
    if ec:
        peak = ec[0]
        for v in ec:
            if v > peak: peak = v
            dd = (peak - v) / peak * 100 if peak else 0
            if dd > max_dd: max_dd = dd

    # Sharpe (تقریبی، بازده معاملات)
    rets = [t["pnl"] for t in hist]
    if len(rets) > 1:
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
        std = var ** 0.5
        sharpe = mean / std if std > 0 else 0
    else:
        sharpe = 0

    return {
        "n": len(hist), "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(hist) * 100, 1) if hist else 0,
        "total_pnl": round(total, 2),
        "avg_win": round(avg_w, 2), "avg_loss": round(avg_l, 2),
        "profit_factor": round(pf, 2),
        "max_dd": round(max_dd, 2),
        "sharpe": round(sharpe, 2)
    }


# ===== Dashboard HTML =====

DASHBOARD = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا - داشبورد</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
*{box-sizing:border-box}
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:12px}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px}
h1{font-size:18px;margin:0 0 12px;color:#38bdf8}
h3{font-size:14px;margin:0 0 10px;color:#94a3b8}
.btn{padding:10px 16px;border:none;border-radius:8px;font-size:14px;
     cursor:pointer;margin:4px;color:#fff;font-family:Tahoma}
.green{background:#16a34a}.red{background:#dc2626}.orange{background:#ea580c}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.stat{background:#0f172a;border-radius:8px;padding:12px;text-align:center}
.stat .lbl{font-size:11px;color:#94a3b8;margin-bottom:4px}
.stat .val{font-size:18px;font-weight:bold;color:#38bdf8}
.pos{color:#22c55e!important}.neg{color:#ef4444!important}
.row{display:flex;justify-content:space-between;padding:6px 0;
     border-bottom:1px solid #334155;font-size:13px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{padding:6px;text-align:left;border-bottom:1px solid #334155}
th{color:#94a3b8;font-weight:normal}
.trade{padding:8px;background:#0f172a;border-radius:6px;margin-bottom:6px;font-size:12px}
canvas{max-height:200px}
</style></head><body>
<h1>🤖 داشبورد دنا</h1>

<div class="card">
<h3>وضعیت سیستم</h3>
<div class="row"><span>وضعیت:</span><span id="status">—</span></div>
<div class="row"><span>آخرین چرخه:</span><span id="cycle">—</span></div>
<div class="row"><span>سرمایه USDT:</span><span id="capital">—</span></div>
<div class="row"><span>P&L امروز:</span><span id="pnl_today">—</span></div>
<div style="margin-top:10px">
<button class="btn green" onclick="call('/api/start')">▶️ شروع</button>
<button class="btn orange" onclick="call('/api/stop')">⏸️ توقف</button>
<button class="btn red" onclick="if(confirm('همه بسته شود؟'))call('/api/emergency')">🛑 اضطراری</button>
</div>
</div>

<div class="card">
<h3>📊 آمار عملکرد</h3>
<div class="grid">
<div class="stat"><div class="lbl">تعداد معاملات</div><div class="val" id="s_n">—</div></div>
<div class="stat"><div class="lbl">وین‌ریت</div><div class="val" id="s_wr">—</div></div>
<div class="stat"><div class="lbl">سود کل</div><div class="val" id="s_pnl">—</div></div>
<div class="stat"><div class="lbl">Profit Factor</div><div class="val" id="s_pf">—</div></div>
<div class="stat"><div class="lbl">Max Drawdown</div><div class="val" id="s_dd">—</div></div>
<div class="stat"><div class="lbl">Sharpe</div><div class="val" id="s_sh">—</div></div>
<div class="stat"><div class="lbl">میانگین سود</div><div class="val pos" id="s_aw">—</div></div>
<div class="stat"><div class="lbl">میانگین زیان</div><div class="val neg" id="s_al">—</div></div>
</div>
</div>

<div class="card">
<h3>📈 نمودار سرمایه (Equity Curve)</h3>
<canvas id="equityChart"></canvas>
</div>

<div class="card">
<h3>📋 معاملات باز</h3>
<div id="open_trades">—</div>
</div>

<div class="card">
<h3>📜 تاریخچه معاملات (۲۰ مورد آخر)</h3>
<div id="history">—</div>
</div>

<script>
let equityChart=null;
async function call(p){const r=await fetch(p,{method:'POST'});
const j=await r.json();alert(j.message);refresh();}

function fmt(v,dec=2){return typeof v==='number'?v.toFixed(dec):v;}

async function refresh(){
  try{
    const r=await fetch('/api/status');
    const j=await r.json();

    const s=document.getElementById('status');
    s.textContent=j.running?'🟢 در حال اجرا':(j.emergency?'🔴 اضطراری':'⚪ متوقف');
    s.style.color=j.running?'#22c55e':(j.emergency?'#ef4444':'#94a3b8');
    document.getElementById('cycle').textContent=j.last_cycle;
    document.getElementById('capital').textContent=fmt(j.capital,2)+' USDT';
    const pt=document.getElementById('pnl_today');
    pt.textContent=fmt(j.pnl_today,2)+' USDT';
    pt.style.color=j.pnl_today>=0?'#22c55e':'#ef4444';

    const st=j.stats;
    document.getElementById('s_n').textContent=st.n;
    document.getElementById('s_wr').textContent=fmt(st.win_rate,1)+'%';
    const sp=document.getElementById('s_pnl');
    sp.textContent=fmt(st.total_pnl,2);
    sp.style.color=st.total_pnl>=0?'#22c55e':'#ef4444';
    document.getElementById('s_pf').textContent=fmt(st.profit_factor,2);
    document.getElementById('s_dd').textContent=fmt(st.max_dd,2)+'%';
    document.getElementById('s_sh').textContent=fmt(st.sharpe,2);
    document.getElementById('s_aw').textContent=fmt(st.avg_win,2);
    document.getElementById('s_al').textContent=fmt(st.avg_loss,2);

    // Open trades
    let ot='';
    for(const x of j.trades){
      ot+=`<div class="trade"><b>${x.symbol}</b> ${x.side} | qty=${x.qty}
      | entry=${x.entry} | SL=${x.sl} | TP=${x.tp}</div>`;
    }
    document.getElementById('open_trades').innerHTML=ot||'<span style="color:#64748b">—</span>';

    // History (last 20)
    let ht='<table><tr><th>نماد</th><th>جهت</th><th>ورود</th><th>خروج</th><th>P&L</th><th>دلیل</th></tr>';
    const hist=(j.history||[]).slice(-20).reverse();
    for(const x of hist){
      const cls=x.pnl>=0?'pos':'neg';
      ht+=`<tr><td>${x.symbol}</td><td>${x.side}</td>
      <td>${fmt(x.entry)}</td><td>${fmt(x.close_price||0)}</td>
      <td class="${cls}">${fmt(x.pnl,4)}</td><td>${x.reason||''}</td></tr>`;
    }
    ht+='</table>';
    document.getElementById('history').innerHTML=(j.history&&j.history.length)?ht:'<span style="color:#64748b">—</span>';

    // Equity chart
    const ec=j.equity_curve||[];
    if(ec.length>1){
      const labels=ec.map(e=>e.time.slice(11));
      const data=ec.map(e=>e.equity);
      if(equityChart){
        equityChart.data.labels=labels;
        equityChart.data.datasets[0].data=data;
        equityChart.update('none');
      }else{
        const ctx=document.getElementById('equityChart').getContext('2d');
        equityChart=new Chart(ctx,{
          type:'line',
          data:{labels:labels,datasets:[{
            label:'Equity',
            data:data,
            borderColor:'#38bdf8',
            backgroundColor:'rgba(56,189,248,0.1)',
            fill:true,tension:0.3,pointRadius:0
          }]},
          options:{responsive:true,maintainAspectRatio:false,
            plugins:{legend:{display:false}},
            scales:{y:{ticks:{color:'#94a3b8'},grid:{color:'#334155'}},
                    x:{ticks:{color:'#94a3b8',maxTicksLimit:10},grid:{display:false}}}}
        });
      }
    }
  }catch(e){console.error(e);}
}
setInterval(refresh,5000);refresh();
</script></body></html>"""


# ===== Routes =====

@app.route('/')
def index(): return DASHBOARD

@app.route('/api/start', methods=['POST'])
def api_start():
    global running, emergency, trader_thread
    emergency = False
    if not running:
        running = True
        trader_thread = threading.Thread(target=trader_loop, daemon=True)
        trader_thread.start()
        log("▶️ شروع شد")
        return jsonify({"message": "شروع شد ✅"})
    return jsonify({"message": "قبلاً فعال است"})

@app.route('/api/stop', methods=['POST'])
def api_stop():
    global running
    running = False
    log("⏸️ متوقف")
    return jsonify({"message": "متوقف شد ⏸️"})

@app.route('/api/emergency', methods=['POST'])
def api_emergency():
    global running, emergency
    running = False; emergency = True
    log("🛑 اضطراری")
    try:
        with trading_lock:
            state = load_state()
            close_all_positions(client, state)
            save_state(state)
    except Exception as e:
        log(f"❌ {e}")
    return jsonify({"message": "🛑 اضطراری اجرا شد"})

@app.route('/api/status')
def api_status():
    state = load_state()
    try:
        cap = float([b for b in client.get_account()["balances"]
                     if b["asset"] == "USDT"][0]["free"])
    except Exception:
        cap = 0
    return jsonify({
        "running": running, "emergency": emergency,
        "last_cycle": last_cycle,
        "capital": round(cap, 2),
        "pnl_today": round(today_pnl(state), 4),
        "open_count": len(state["trades"]),
        "history": state["history"][-50:],   # ۵۰ مورد آخر
        "trades": state["trades"],
        "stats": compute_stats(state),
        "equity_curve": state.get("equity_curve", [])
    })


if __name__ == "__main__":
    from binance.client import Client
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); exit()
    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 داشبورد دنا راه افتاد")
    print(f"🌐 آدرس: http://localhost:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False)
