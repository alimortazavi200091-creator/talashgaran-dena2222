# ==========================================
# دنا - بررسی وضعیت لحظه‌ای (خط فرمان)
# ==========================================
# اجرا: python dena_status.py
# ==========================================

import json, os
from datetime import datetime, date

STATE_FILE = "state_account1.json"
SIGNALS_FILE = "signals_account1.json"
LOG_FILE = "log_account1.txt"
TOMAN_PER_USDT = 60000
INITIAL_CAPITAL_TOMAN = 1000000


def load(p, d):
    if os.path.exists(p):
        try: return json.load(open(p))
        except: pass
    return d


def to_toman(usdt):
    return round(usdt * TOMAN_PER_USDT, 0)


def fmt(n):
    return f"{n:,.0f}"


def bar(title):
    print("\n" + "═" * 55)
    print(f"  {title}")
    print("═" * 55)


def main():
    print(f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"💵 نرخ: 1 USDT = {fmt(TOMAN_PER_USDT)} تومان")

    # ===== وضعیت سرویس‌ها =====
    bar("🔌 وضعیت سرویس‌ها")
    if os.path.exists("STOP"):
        print("🛑 فایل STOP موجود است — سیستم متوقف است")
    else:
        print("✅ فایل STOP وجود ندارد")

    # بررسی پروسه‌های در حال اجرا
    try:
        import subprocess
        result = subprocess.run(["ps", "aux"], capture_output=True, text=True)
        lines = result.stdout.split("\n")
        for name in ["dena_trader_ai", "dena_backup", "dena_telegram"]:
            found = any(name in l and "python" in l for l in lines)
            print(f"   {'🟢' if found else '⚪'} {name}.py {'فعال' if found else 'غیرفعال'}")
    except Exception as e:
        print(f"   ⚠️ نمی‌توان پروسه‌ها را چک کرد: {e}")

    # ===== state =====
    st = load(STATE_FILE, {"trades": [], "history": [], "daily_pnl": {}})
    bar("📊 وضعیت معاملات")

    trades = st.get("trades", [])
    history = st.get("history", [])
    today = str(date.today())
    pnl_today = st.get("daily_pnl", {}).get(today, 0.0)
    pnl_total = sum(st.get("daily_pnl", {}).values())

    print(f"📂 معاملات باز:        {len(trades)}")
    print(f"📜 تاریخچه کل:         {len(history)}")
    print(f"💰 P&L امروز:          {fmt(to_toman(pnl_today))} تومان")
    print(f"💰 P&L کل:             {fmt(to_toman(pnl_total))} تومان")
    print(f"🏦 سرمایه اولیه:       {fmt(INITIAL_CAPITAL_TOMAN)} تومان")
    print(f"📈 سرمایه فعلی:        {fmt(INITIAL_CAPITAL_TOMAN + to_toman(pnl_total))} تومان")

    # ===== معاملات باز =====
    if trades:
        bar("📋 معاملات باز")
        for t in trades:
            opened = t.get("opened_at", "")
            age = "—"
            if opened:
                try:
                    dt = datetime.fromisoformat(opened)
                    hours = (datetime.now() - dt).total_seconds() / 3600
                    age = f"{hours:.1f}h"
                except: pass
            print(f"\n  🔸 {t['symbol']} | {t['side']} | qty={t['qty']}")
            print(f"     ورود: {t['entry']} | SL: {t['sl']} | TP: {t['tp']}")
            print(f"     عمر: {age} | امتیاز: {t.get('score', '—')}")

    # ===== آمار =====
    if history:
        bar("📈 آمار عملکرد")
        wins = [t for t in history if t.get("pnl", 0) > 0]
        losses = [t for t in history if t.get("pnl", 0) <= 0]
        total_pnl = sum(t.get("pnl", 0) for t in history)

        wr = len(wins) / len(history) * 100 if history else 0
        print(f"🎯 تعداد کل:            {len(history)}")
        print(f"✅ سودده:               {len(wins)}")
        print(f"❌ زیان‌ده:               {len(losses)}")
        print(f"📊 وین‌ریت:              {wr:.1f}%")
        print(f"💰 مجموع P&L:           {fmt(to_toman(total_pnl))} تومان")

        if wins:
            avg_w = sum(t["pnl"] for t in wins) / len(wins)
            print(f"📈 میانگین سود:         {fmt(to_toman(avg_w))} تومان")
        if losses:
            avg_l = sum(t["pnl"] for t in losses) / len(losses)
            print(f"📉 میانگین زیان:        {fmt(to_toman(avg_l))} تومان")

        # ۵ معامله آخر
        bar("📜 ۵ معامله آخر")
        for t in history[-5:][::-1]:
            cls = "🟢" if t.get("pnl", 0) > 0 else "🔴"
            pnl_t = to_toman(t.get("pnl", 0))
            print(f"  {cls} {t['symbol']} {t['side']} | "
                  f"{t.get('reason', '?')} | "
                  f"{fmt(pnl_t)} تومان")

    # ===== سیگنال‌ها =====
    sg = load(SIGNALS_FILE, {"signals": []})
    signals = sg.get("signals", [])
    if signals:
        bar("🎯 سیگنال‌های فعال")
        for s in signals[-5:]:
            print(f"  🔸 {s['symbol']} {s['side']} | امتیاز={s['score']} | "
                  f"قیمت={s['price']}")
            if s.get("reasons"):
                print(f"     دلیل: {', '.join(s['reasons'][:2])}")
    else:
        bar("🎯 سیگنال‌های فعال")
        print("  ⏸️ هیچ سیگنال فعالی نیست")

    # ===== لاگ آخر =====
    if os.path.exists(LOG_FILE):
        bar("📝 ۵ خط آخر لاگ")
        try:
            with open(LOG_FILE, encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()[-5:]
            for l in lines:
                print(f"  {l.strip()[:100]}")
        except Exception as e:
            print(f"  ⚠️ {e}")

    bar("✅ پایان بررسی")


if __name__ == "__main__":
    main()
