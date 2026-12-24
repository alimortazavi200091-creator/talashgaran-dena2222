# ==========================================
# دنا - قدم ۸: نسخه نهایی برای اجرای ۲۴ ساعته روی سرور
# ==========================================
# این فایل همان سیستم قدم ۶ است، ولی برای اجرای مداوم روی VPS
# بهینه شده: مدیریت خطای شبکه، تلاش مجدد، لاگ چرخشی، هشدار تلگرام.
# ==========================================

import json, os, time, threading, traceback
from datetime import datetime, date
from flask import Flask, jsonify

# ===== Config =====
API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

# --- تلگرام (اختیاری) ---
TELEGRAM_TOKEN = ""       # اگر می‌خواهی هشدار تلگرام بگیری
TELEGRAM_CHAT_ID = ""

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
LOG_MAX_BYTES = 5 * 1024 * 1024   # ۵ مگابایت، بعدش چرخش
PORT = 5000
MAX_RETRIES = 3

app = Flask(__name__)
running = False
emergency = False
last_cycle = "—"
client = None
trader_thread = None
trading_lock = threading.Lock()


# ==========================================
# 📘 توضیحات تکمیلی (قابل کپی همراه کد)
# ==========================================
#
# 🎯 هدف:
#     اجرای ۲۴ ساعته سیستم دنا روی سرور VPS بدون نیاز به کامپیوتر روشن.
#
# 🔑 نکات کلیدی:
#     1) log() → هر خط لاگ را با timestamp در فایل می‌نویسد (چرخش خودکار).
#     2) send_telegram() → هشدارهای مهم (باز شدن معامله، SL/TP، اضطراری).
#     3) retry() → اگر API بایننس خطای شبکه داد، ۳ بار تلاش مجدد.
#     4) run_cycle() → همان منطق قدم ۶ ولی مقاوم‌تر در برابر خطا.
#     5) Kill Switch از سه راه: دکمه پنل، فایل STOP، دستور pkill.
#
# ⚙️ تنظیمات مهم:
#     - CYCLE_SECONDS: هر ۳۰ ثانیه یک بار بازار را چک می‌کند.
#       اگر می‌خواهی سریع‌تر باشد، ۱۵ بگذار (بار سرور بیشتر).
#     - TELEGRAM_TOKEN: از @BotFather در تلگرام بگیر.
#       TELEGRAM_CHAT_ID: از @userinfobot بگیر.
#     - LOG_MAX_BYTES: بعد از این حجم، لاگ قدیمی به dena_log.old
#       منتقل می‌شود (جلوگیری از پر شدن دیسک VPS).
#
# ⚠️ هشدارها:
#     - قبل از اجرا روی حساب واقعی، حتماً چند روز روی Testnet تست کن.
#     - فایل .env را هرگز در گیت‌هاب آپلود نکن.
#     - این کد در Codespaces یا کامپیوتر شخصی هم کار می‌کند،
#       ولی برای ۲۴ ساعته باید روی VPS اجرا شود.
#
# ▶️ نحوه اجرا روی VPS:
#     1) سرور Ubuntu بگیر (Oracle Cloud Free یا Hetzner).
#     2) ssh به سرور، Python نصب کن:
#        sudo apt update && sudo apt install -y python3-pip
#     3) کد را با scp یا git clone آپلود کن.
#     4) pip install python-binance flask
#     5) اجرا با systemd (پایین‌تر در بخش "systemd"):
#        sudo systemctl start dena
#     6) پنل: http://IP-سرور:5000 (با SSH Tunnel امن‌تر است).
#
# 🔗 ارتباط با قدم بعدی:
#     قدم ۹ = بک‌تست پیشرفته + بهینه‌سازی پارامترها (RSI، MA، SL/TP).
# ==========================================


# ===== Utils =====

def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
            os.replace(LOG_FILE, LOG_FILE + ".old")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def send_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        import urllib.request
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": msg}).encode()
        req = urllib.request.Request(url, data=data,
                                      headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        log(f"⚠️ تلگرام: {e}")


def retry(fn, *args, **kw):
    """تلاش مجدد در برابر خطای شبکه"""
    for i in range(MAX_RETRIES):
        try:
            return fn(*args, **kw)
        except Exception as e:
            if i == MAX_RETRIES - 1:
                raise
            log(f"⚠️ تلاش {i+1} ناموفق: {e} — مجدد...")
            time.sleep(2 ** i)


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
    kl = retry(c.get_klines, symbol=symbol, interval=TIMEFRAME, limit=LIMIT)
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
    return {"price": price, "trend": trend, "signal": signal, "rsi": r}


# ===== State =====

def load_state():
    if os.path.exists(STATE_FILE):
        try:
            return json.load(open(STATE_FILE))
        except Exception:
            log("⚠️ state خراب — بازسازی")
    return {"trades": [], "history": [], "daily_pnl": {}}

def save_state(st):
    tmp = STATE_FILE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)   # atomic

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
            price = float(retry(c.get_symbol_ticker, symbol=t["symbol"])["price"])
            side, entry, sl, tp, qty = t["side"], t["entry"], t["sl"], t["tp"], t["qty"]
            hit_sl = (price <= sl) if side == "BUY" else (price >= sl)
            hit_tp = (price >= tp) if side == "BUY" else (price <= tp)
            if hit_sl or hit_tp:
                reason = "SL" if hit_sl else "TP"
                opp = "SELL" if side == "BUY" else "BUY"
                try:
                    retry(c.create_order, symbol=t["symbol"], side=opp,
                          type="MARKET", quantity=qty)
                except Exception as e:
                    log(f"⚠️ بستن {t['symbol']}: {e}")
                pnl = (price - entry) * qty if side == "BUY" else (entry - price) * qty
                add_pnl(state, pnl)
                t.update({"closed_at": str(datetime.now()), "close_price": price,
                          "reason": reason, "pnl": round(pnl, 4)})
                state["history"].append(t)
                msg = f"✅ {t['symbol']} بسته شد ({reason}) | PnL={pnl:.4f}"
                log(msg); send_telegram(msg)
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
    order = retry(c.create_order, symbol=symbol, side=side,
                  type="MARKET", quantity=qty)
    fill_price = float(order.get("fills", [{}])[0].get("price", entry))
    opp = "SELL" if side == "BUY" else "BUY"
    try:
        retry(c.create_oco_order, symbol=symbol, side=opp, quantity=qty,
              price=str(tp), stopPrice=str(sl),
              stopLimitPrice=str(sl), stopLimitTimeInForce="GTC")
        log(f"✅ OCO | {symbol} SL={sl} TP={tp}")
    except Exception as e:
        log(f"⚠️ OCO: {e}")
    msg = f"🎯 {side} | {symbol} qty={qty} entry={fill_price} SL={sl} TP={tp}"
    log(msg); send_telegram(msg)
    return {"symbol": symbol, "side": side, "qty": qty, "entry": fill_price,
            "sl": sl, "tp": tp, "opened_at": str(datetime.now()),
            "order_id": order["orderId"]}


def close_all_positions(c, state):
    for t in list(state["trades"]):
        try:
            opp = "SELL" if t["side"] == "BUY" else "BUY"
            retry(c.create_order, symbol=t["symbol"], side=opp,
                  type="MARKET", quantity=t["qty"])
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
        capital = float([b for b in client.get_account()["balances"]
                         if b["asset"] == "USDT"][0]["free"])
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


# ===== Web =====

DASHBOARD = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا</title>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:16px}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px}
h1{font-size:18px;margin:0 0 12px}
.btn{padding:10px 16px;border:none;border-radius:8px;font-size:14px;
     cursor:pointer;margin:4px;color:#fff;font-family:Tahoma}
.green{background:#16a34a}.red{background:#dc2626}.orange{background:#ea580c}
.row{display:flex;justify-content:space-between;padding:6px 0;
     border-bottom:1px solid #334155;font-size:14px}
.on{color:#22c55e}.off{color:#94a3b8}
.trade{padding:8px;background:#0f172a;border-radius:6px;margin-bottom:6px;font-size:12px}
</style></head><body>
<h1>🤖 پنل دنا</h1>
<div class="card">
<div class="row"><span>وضعیت:</span><span id="s" class="off">—</span></div>
<div class="row"><span>آخرین چرخه:</span><span id="c">—</span></div>
<div class="row"><span>سرمایه:</span><span id="cap">—</span></div>
<div class="row"><span>P&L امروز:</span><span id="p">—</span></div>
<div class="row"><span>باز:</span><span id="o">—</span></div>
<div class="row"><span>تاریخچه:</span><span id="h">—</span></div>
</div>
<div class="card">
<button class="btn green" onclick="call('/api/start')">▶️ شروع</button>
<button class="btn orange" onclick="call('/api/stop')">⏸️ توقف</button>
<button class="btn red" onclick="if(confirm('همه بسته شود؟'))call('/api/emergency')">🛑 اضطراری</button>
</div>
<div class="card"><h3>📋 باز</h3><div id="t">—</div></div>
<script>
async function call(p){const r=await fetch(p,{method:'POST'});
const j=await r.json();alert(j.message);refresh();}
async function refresh(){const r=await fetch('/api/status');
const j=await r.json();
const s=document.getElementById('s');
s.textContent=j.running?'🟢 اجرا':(j.emergency?'🔴 اضطراری':'⚪ متوقف');
s.className=j.running?'on':'off';
document.getElementById('c').textContent=j.last_cycle;
document.getElementById('cap').textContent=j.capital;
document.getElementById('p').textContent=j.pnl;
document.getElementById('o').textContent=j.open_count;
document.getElementById('h').textContent=j.history_count;
let t='';for(const x of j.trades)
t+=`<div class="trade"><b>${x.symbol}</b> ${x.side} | qty=${x.qty} | entry=${x.entry}</div>`;
document.getElementById('t').innerHTML=t||'—';}
setInterval(refresh,3000);refresh();
</script></body></html>"""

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
        log("▶️ شروع شد"); send_telegram("▶️ سیستم دنا شروع شد")
        return jsonify({"message": "شروع شد ✅"})
    return jsonify({"message": "قبلاً فعال است"})

@app.route('/api/stop', methods=['POST'])
def api_stop():
    global running
    running = False
    log("⏸️ متوقف"); send_telegram("⏸️ متوقف شد")
    return jsonify({"message": "متوقف شد ⏸️"})

@app.route('/api/emergency', methods=['POST'])
def api_emergency():
    global running, emergency
    running = False; emergency = True
    log("🛑 اضطراری"); send_telegram("🛑 توقف اضطراری!")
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
    except Exception: cap = 0
    return jsonify({"running": running, "emergency": emergency,
                    "last_cycle": last_cycle, "capital": round(cap, 2),
                    "pnl": round(today_pnl(state), 4),
                    "open_count": len(state["trades"]),
                    "history_count": len(state["history"]),
                    "trades": state["trades"]})

if __name__ == "__main__":
    from binance.client import Client
    if "کلید_واقعی" in API_KEY:
        print("❌ کلیدها را جایگزین کن"); exit()
    client = Client(API_KEY, API_SECRET, testnet=True)
    log("🚀 پنل دنا روی سرور راه افتاد")
    send_telegram("🚀 سیستم دنا استارت خورد")
    print(f"🌐 پنل: http://IP-سرور:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False)
