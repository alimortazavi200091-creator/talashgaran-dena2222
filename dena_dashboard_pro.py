# ==========================================
# دنا - قدم ۱۹: داشبورد گرافیکی حرفه‌ای
# ==========================================
# نصب: pip install python-binance flask
# اجرا: python dena_dashboard_pro.py
# این فایل نسخه گرافیکی قدم ۱۷ است — همان state/signals را می‌خواند
# ==========================================

import json, os
from datetime import date
from flask import Flask, jsonify

API_KEY = "کلید_واقعی_خودت_را_اینجا_بگذار"
API_SECRET = "سکرت_واقعی_خودت_را_اینجا_بگذار"

ACCOUNTS = {
    "account1": {"api_key": API_KEY, "api_secret": API_SECRET,
                 "testnet": True, "symbols": ["BTCUSDT", "ETHUSDT"]},
}

PORT = 5001   # پورت جدا از نسخه اصلی
clients = {}


def load_json(p, d):
    if os.path.exists(p):
        try: return json.load(open(p))
        except: pass
    return d

def today_pnl(st):
    return st["daily_pnl"].get(str(date.today()), 0.0)

def compute_stats(st):
    h = st.get("history", [])
    if not h:
        return {"n":0,"wins":0,"losses":0,"wr":0,"total":0,
                "aw":0,"al":0,"pf":0,"dd":0,"sharpe":0}
    w = [t["pnl"] for t in h if t["pnl"] > 0]
    l = [t["pnl"] for t in h if t["pnl"] <= 0]
    total = sum(t["pnl"] for t in h)
    aw = sum(w)/len(w) if w else 0
    al = sum(l)/len(l) if l else 0
    pf = sum(w)/abs(sum(l)) if l and sum(l) != 0 else 0
    # max drawdown from running equity
    eq = []; running = 0
    for t in h:
        running += t["pnl"]; eq.append(running)
    dd = 0
    if eq:
        peak = eq[0]
        for v in eq:
            if v > peak: peak = v
            d = (peak - v)/peak*100 if peak else 0
            if d > dd: dd = d
    if len(h) > 1:
        m = sum(t["pnl"] for t in h)/len(h)
        var = sum((t["pnl"]-m)**2 for t in h)/(len(h)-1)
        std = var**0.5
        sharpe = m/std if std > 0 else 0
    else:
        sharpe = 0
    return {"n":len(h),"wins":len(w),"losses":len(l),
            "wr":round(len(w)/len(h)*100,1) if h else 0,
            "total":round(total,2),"aw":round(aw,2),"al":round(al,2),
            "pf":round(pf,2),"dd":round(dd,2),"sharpe":round(sharpe,2)}


DASH = """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>دنا - گرافیکی</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
body{font-family:Tahoma;background:#0f172a;color:#e2e8f0;margin:0;padding:12px}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px}
h1{font-size:18px;color:#38bdf8;margin:0 0 12px}
h3{font-size:14px;color:#94a3b8;margin:0 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.stat{background:#0f172a;border-radius:8px;padding:12px;text-align:center}
.lbl{font-size:11px;color:#94a3b8}
.val{font-size:20px;font-weight:bold;color:#38bdf8;margin-top:4px}
.pos{color:#22c55e}.neg{color:#ef4444}
.row{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid #334155;font-size:13px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{padding:6px;text-align:left;border-bottom:1px solid #334155}
th{color:#94a3b8;font-weight:normal}
canvas{max-height:220px}
.badge{padding:2px 6px;border-radius:3px;font-size:10px;font-weight:bold}
.buy{background:#16a34a}.sell{background:#dc2626}
</style></head><body>
<h1>📊 داشبورد گرافیکی دنا</h1>
<div class="card"><h3>وضعیت حساب‌ها</h3><div id="accounts">—</div></div>
<div class="card"><h3>📈 نمودار سرمایه</h3><canvas id="eqChart"></canvas></div>
<div class="card"><h3>📊 نمودار سود/زیان تجمعی</h3><canvas id="pnlChart"></canvas></div>
<div class="card"><h3>🎯 سیگنال‌های فعال</h3><div id="signals">—</div></div>
<div class="card"><h3>📜 آخرین معاملات</h3><div id="hist">—</div></div>
<script>
let eqChart=null, pnlChart=null;
async function refresh(){
  try{
    const r=await fetch('/api/status'); const j=await r.json();
    let h='';
    for(const [n,a] of Object.entries(j.accounts)){
      h+=`<div style="margin-bottom:8px"><b>${n}</b>
      <div class="row"><span>سرمایه:</span><span>${a.capital} USDT</span></div>
      <div class="row"><span>P&L امروز:</span>
        <span class="${a.pnl>=0?'pos':'neg'}">${a.pnl}</span></div>
      <div class="row"><span>معاملات باز:</span><span>${a.trades.length}</span></div>
      <div class="row"><span>وین‌ریت:</span><span>${a.stats.wr}%</span></div>
      <div class="row"><span>Profit Factor:</span><span>${a.stats.pf}</span></div>
      <div class="row"><span>Max DD:</span><span>${a.stats.dd}%</span></div>
      <div class="row"><span>Sharpe:</span><span>${a.stats.sharpe}</span></div>
      </div>`;
    }
    document.getElementById('accounts').innerHTML=h||'—';

    // نمودارها
    const chart=j.chart;
    if(chart.equity.length > 1){
      drawChart('eqChart', chart.labels, chart.equity, 'سرمایه', '#38bdf8', 'eqChart');
      drawChart('pnlChart', chart.labels, chart.cum_pnl, 'P&L تجمعی', '#22c55e', 'pnlChart');
    }

    // سیگنال‌ها
    let sh='';
    for(const s of j.signals){
      const bc=s.side==='BUY'?'buy':'sell';
      sh+=`<div class="row"><span><span class="badge ${bc}">${s.side}</span>
        <b>${s.symbol}</b> | امتیاز=${s.score}</span>
        <span>${s.price}${s.ml?' | ML:'+s.ml.prob_up+'%':''}</span></div>`;
    }
    document.getElementById('signals').innerHTML=sh||'—';

    // تاریخچه
    let ht='<table><tr><th>نماد</th><th>جهت</th><th>ورود</th><th>خروج</th><th>P&L</th><th>دلیل</th></tr>';
    for(const x of j.history){
      const cls=x.pnl>=0?'pos':'neg';
      ht+=`<tr><td>${x.symbol}</td><td>${x.side}</td>
      <td>${x.entry}</td><td>${x.close_price||'—'}</td>
      <td class="${cls}">${x.pnl}</td><td>${x.reason||'—'}</td></tr>`;
    }
    ht+='</table>';
    document.getElementById('hist').innerHTML=j.history.length?ht:'—';
  }catch(e){console.error(e);}
}

function drawChart(id, labels, data, label, color, key){
  const el=document.getElementById(id).getContext('2d');
  const existing = (key==='eqChart') ? eqChart : pnlChart;
  if(existing){
    existing.data.labels=labels;
    existing.data.datasets[0].data=data;
    existing.update('none');
  } else {
    const ch = new Chart(el, {
      type:'line',
      data:{labels:labels,datasets:[{
        label:label,data:data,
        borderColor:color,
        backgroundColor:color+'20',
        fill:true,tension:0.3,pointRadius:0
      }]},
      options:{responsive:true,maintainAspectRatio:false,
        plugins:{legend:{display:false}},
        scales:{y:{ticks:{color:'#94a3b8'},grid:{color:'#334155'}},
                x:{ticks:{color:'#94a3b8',maxTicksLimit:10},grid:{display:false}}}}
    });
    if(key==='eqChart') eqChart=ch; else pnlChart=ch;
  }
}
setInterval(refresh,5000);refresh();
</script></body></html>"""

app = Flask(__name__)

@app.route('/')
def idx(): return DASH

@app.route('/api/status')
def api_status():
    accs = {}
    for n, cfg in ACCOUNTS.items():
        st = load_json(f"state_{n}.json",
                       {"trades":[], "history":[], "daily_pnl":{}})
        sg = load_json(f"signals_{n}.json", {"signals":[]})
        try:
            c = clients[n]
            cap = float([b for b in c.get_account()["balances"]
                         if b["asset"]=="USDT"][0]["free"])
        except: cap = 0
        accs[n] = {
            "capital": round(cap, 2),
            "pnl": round(today_pnl(st), 4),
            "trades": st["trades"],
            "stats": compute_stats(st),
        }

    # نمودار از حساب اول (یا حساب با بیشترین تاریخچه)
    main_state = {"history": []}
    for n in ACCOUNTS:
        st = load_json(f"state_{n}.json", {"history":[]})
        if len(st.get("history", [])) > len(main_state["history"]):
            main_state = st

    labels, equity, cum_pnl = [], [], []
    running = 0
    for t in main_state.get("history", [])[-200:]:
        labels.append((t.get("closed_at") or "")[:16])
        running += t["pnl"]
        cum_pnl.append(round(running, 4))
        equity.append(round(10000 + running, 2))

    # سیگنال‌های همه حساب‌ها
    all_sigs = []
    for n in ACCOUNTS:
        sg = load_json(f"signals_{n}.json", {"signals": []})
        all_sigs.extend(sg.get("signals", [])[-3:])

    return jsonify({
        "accounts": accs,
        "signals": all_sigs[-10:],
        "history": main_state.get("history", [])[-30:],
        "chart": {"labels": labels, "equity": equity, "cum_pnl": cum_pnl}
    })


if __name__ == "__main__":
    from binance.client import Client
    for n, cfg in ACCOUNTS.items():
        if "کلید_" in cfg["api_key"]:
            print(f"❌ {n}: کلید جایگزین کن"); exit()
        clients[n] = Client(cfg["api_key"], cfg["api_secret"],
                            testnet=cfg["testnet"])
    print(f"🌐 داشبورد: http://localhost:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False)
