# ==========================================
# دنا - گزارش روزانه عملکرد
# ==========================================
# اجرا: python dena_report.py
# گزارش کامل روزانه را در فایل report_YYYYMMDD.txt ذخیره می‌کند
# ==========================================

import json, os
from datetime import datetime, date, timedelta

STATE_FILE = "state_account1.json"
SIGNALS_FILE = "signals_account1.json"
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


def generate_report():
    st = load(STATE_FILE, {"trades": [], "history": [], "daily_pnl": {}})
    sg = load(SIGNALS_FILE, {"signals": []})

    now = datetime.now()
    today = str(date.today())
    week_ago = str(date.today() - timedelta(days=7))
    month_ago = str(date.today() - timedelta(days=30))

    history = st.get("history", [])
    trades = st.get("trades", [])
    daily_pnl = st.get("daily_pnl", {})

    # ===== محاسبات =====
    pnl_today = daily_pnl.get(today, 0.0)
    pnl_week = sum(v for k, v in daily_pnl.items() if k >= week_ago)
    pnl_month = sum(v for k, v in daily_pnl.items() if k >= month_ago)
    pnl_total = sum(daily_pnl.values())

    # آمار کل
    wins = [t for t in history if t.get("pnl", 0) > 0]
    losses = [t for t in history if t.get("pnl", 0) <= 0]
    wr = len(wins) / len(history) * 100 if history else 0

    avg_win = sum(t["pnl"] for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t["pnl"] for t in losses) / len(losses) if losses else 0
    pf = (sum(t["pnl"] for t in wins) / abs(sum(t["pnl"] for t in losses))
          if losses and sum(t["pnl"] for t in losses) != 0 else 0)

    # Max drawdown
    eq, running = [], 0
    for t in history:
        running += t["pnl"]
        eq.append(running)
    dd = 0
    if eq:
        peak = eq[0]
        for v in eq:
            if v > peak: peak = v
            d = (peak - v) / peak * 100 if peak else 0
            if d > dd: dd = d

    # معاملات امروز
    today_trades = [t for t in history if (t.get("closed_at", "") or "").startswith(today)]

    # ===== ساخت گزارش =====
    lines = []
    lines.append("═" * 60)
    lines.append(f"  📊 گزارش دنا - {now.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("═" * 60)

    lines.append("\n💰 خلاصه سرمایه:")
    lines.append(f"  سرمایه اولیه:     {fmt(INITIAL_CAPITAL_TOMAN)} تومان")
    lines.append(f"  P&L امروز:        {fmt(to_toman(pnl_today))} تومان")
    lines.append(f"  P&L هفته:         {fmt(to_toman(pnl_week))} تومان")
    lines.append(f"  P&L ماه:          {fmt(to_toman(pnl_month))} تومان")
    lines.append(f"  P&L کل:           {fmt(to_toman(pnl_total))} تومان")
    lines.append(f"  سرمایه فعلی:      {fmt(INITIAL_CAPITAL_TOMAN + to_toman(pnl_total))} تومان")
    ret_pct = (pnl_total / (INITIAL_CAPITAL_TOMAN / TOMAN_PER_USDT) * 100
               if INITIAL_CAPITAL_TOMAN > 0 else 0)
    lines.append(f"  بازده کل:         {ret_pct:+.2f}%")

    lines.append("\n📈 آمار معاملات:")
    lines.append(f"  کل معاملات:       {len(history)}")
    lines.append(f"  سودده:            {len(wins)}")
    lines.append(f"  زیان‌ده:           {len(losses)}")
    lines.append(f"  وین‌ریت:           {wr:.1f}%")
    lines.append(f"  Profit Factor:    {pf:.2f}")
    lines.append(f"  Max Drawdown:     {dd:.2f}%")
    lines.append(f"  میانگین سود:      {fmt(to_toman(avg_win))} تومان")
    lines.append(f"  میانگین زیان:     {fmt(to_toman(avg_loss))} تومان")

    lines.append(f"\n📋 معاملات امروز ({len(today_trades)} مورد):")
    if today_trades:
        for t in today_trades:
            cls = "🟢" if t.get("pnl", 0) > 0 else "🔴"
            lines.append(
                f"  {cls} {t['symbol']} {t['side']} | "
                f"{t.get('reason', '?')} | "
                f"{fmt(to_toman(t.get('pnl', 0)))} تومان"
            )
    else:
        lines.append("  هیچ معامله‌ای امروز بسته نشده")

    lines.append(f"\n📂 معاملات باز ({len(trades)} مورد):")
    if trades:
        for t in trades:
            opened = t.get("opened_at", "")
            age = "—"
            if opened:
                try:
                    dt = datetime.fromisoformat(opened)
                    hours = (now - dt).total_seconds() / 3600
                    age = f"{hours:.1f}h"
                except: pass
            lines.append(
                f"  🔸 {t['symbol']} {t['side']} | "
                f"qty={t['qty']} | entry={t['entry']} | عمر={age}"
            )
    else:
        lines.append("  هیچ معامله بازی وجود ندارد")

    signals = sg.get("signals", [])
    lines.append(f"\n🎯 سیگنال‌های فعال ({len(signals)} مورد):")
    if signals:
        for s in signals[-5:]:
            lines.append(
                f"  🔸 {s['symbol']} {s['side']} | "
                f"امتیاز={s['score']} | قیمت={s['price']}"
            )
    else:
        lines.append("  هیچ سیگنال فعالی نیست")

    # ===== ۱۰ معامله آخر =====
    if history:
        lines.append("\n📜 ۱۰ معامله آخر:")
        for t in history[-10:][::-1]:
            cls = "🟢" if t.get("pnl", 0) > 0 else "🔴"
            lines.append(
                f"  {cls} {t['symbol']} {t['side']} | "
                f"{t.get('reason', '?')} | "
                f"{fmt(to_toman(t.get('pnl', 0)))} تومان | "
                f"{(t.get('closed_at', '') or '')[:16]}"
            )

    lines.append("\n" + "═" * 60)
    lines.append("✅ پایان گزارش")
    lines.append("═" * 60)

    return "\n".join(lines)


def main():
    report = generate_report()
    print(report)

    # ذخیره در فایل
    filename = f"report_{date.today().strftime('%Y%m%d')}.txt"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n💾 گزارش ذخیره شد: {filename}")


if __name__ == "__main__":
    main()
