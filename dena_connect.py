# ==========================================
# دنا - اتصال به صرافی با یک دکمه
# ==========================================
# نصب: pip install python-binance flask python-dotenv
# اجرا: python dena_connect.py
# سپس: http://localhost:5000
# ==========================================

import os
from flask import Flask, jsonify

# ===== کلیدها (اینجا بگذار) =====
API_KEY = "کلید_API_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_API_خودت_را_اینجا_بگذار"
TESTNET = True   # True = تست | False = واقعی

app = Flask(__name__)


def try_connect():
    if "کلید_API" in API_KEY or "سکرت_API" in API_SECRET:
        return {"ok": False, "msg": "❌ اول API_KEY و API_SECRET را جایگزین کن"}

    try:
        from binance.client import Client
    except ImportError:
        return {"ok": False, "msg": "❌ اجرا کن: pip install python-binance"}

    try:
        c = Client(API_KEY, API_SECRET, testnet=TESTNET)

        # ۱) وضعیت سرور
        status = c.get_system_status()
        if status.get("status") != 0:
            return {"ok": False, "msg": f"⚠️ سرور صرافی مشکل دارد: {status}"}

        # ۲) قیمت
        price = float(c.get_symbol_ticker(symbol="BTCUSDT")["price"])

        # ۳) موجودی
        acc = c.get_account()
        usdt = float([b for b in acc["balances"] if b["asset"] == "USDT"][0]["free"])

        mode = "تست‌نت" if TESTNET else "واقعی"
        return {
            "ok": True,
            "msg": f"✅ اتصال موفق به {mode}",
            "price": price,
            "usdt": usdt,
            "mode": mode
        }

    except Exception as e:
        return {"ok": False, "msg": f"❌ خطا: {e}"}


PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>اتصال به صرافی</title>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;
     display:flex;justify-content:center;align-items:center;
     min-height:100vh;margin:0;padding:16px}
.box{background:#1e293b;border-radius:14px;padding:24px;
     max-width:420px;width:100%;text-align:center}
h1{font-size:18px;color:#38bdf8;margin:0 0 20px}
button{background:#16a34a;color:#fff;border:none;padding:14px 30px;
       border-radius:10px;font-size:16px;font-family:Tahoma;
       cursor:pointer;width:100%;font-weight:bold}
button:hover{background:#15803d}
button:disabled{background:#64748b;cursor:not-allowed}
.result{margin-top:20px;padding:14px;border-radius:8px;
        background:#0f172a;font-size:14px;min-height:20px;
        line-height:1.8}
.ok{color:#22c55e}.err{color:#ef4444}
.price{color:#fbbf24;font-weight:bold;font-size:18px}
.label{color:#94a3b8;font-size:12px}
</style></head><body>
<div class="box">
<h1>🔌 اتصال به صرافی</h1>
<button id="btn" onclick="connect()">🔗 اتصال</button>
<div class="result" id="result">برای شروع کلیک کن</div>
</div>
<script>
async function connect(){
  const btn = document.getElementById('btn');
  const r = document.getElementById('result');
  btn.disabled = true;
  btn.textContent = '⏳ در حال اتصال...';
  r.innerHTML = 'در حال بررسی...';
  r.className = 'result';
  try{
    const res = await fetch('/api/connect', {method:'POST'});
    const j = await res.json();
    if(j.ok){
      r.className = 'result ok';
      r.innerHTML = `
        ✅ ${j.msg}<br>
        <span class="label">حالت:</span> ${j.mode}<br>
        <span class="label">قیمت BTC:</span>
        <span class="price">$${j.price.toLocaleString()}</span><br>
        <span class="label">موجودی:</span>
        <span class="price">${j.usdt.toFixed(4)} USDT</span>
      `;
    } else {
      r.className = 'result err';
      r.innerHTML = j.msg;
    }
  } catch(e){
    r.className = 'result err';
    r.innerHTML = '❌ خطای شبکه: ' + e.message;
  }
  btn.disabled = false;
  btn.textContent = '🔗 اتصال مجدد';
}
</script></body></html>"""


@app.route('/')
def index():
    return PAGE


@app.route('/api/connect', methods=['POST'])
def api_connect():
    return jsonify(try_connect())


if __name__ == "__main__":
    print("🌐 http://localhost:5000")
    print(f"📊 حالت: {'تست‌نت' if TESTNET else 'واقعی'}")
    app.run(host="0.0.0.0", port=5000, debug=False)
