# ==========================================
# دنا - قدم ۲۰: بکاپ خودکار + بازیابی
# ==========================================
# این فایل را کنار dena_final_v4.py بگذار و اجرا کن.
# هر ۶ ساعت از همه state و signals بکاپ می‌گیرد.
# ==========================================

import os, json, shutil, time
from datetime import datetime

BACKUP_DIR = "backups"
FILES_TO_BACKUP = [
    "state_account1.json",
    "signals_account1.json",
    "dena_model.pkl",
    "trader_state.json",
    "signals.json",
]
BACKUP_INTERVAL_HOURS = 6
MAX_BACKUPS = 20          # فقط ۲۰ بکاپ آخر نگه‌داری می‌شود


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open("backup_log.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def backup_now():
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(BACKUP_DIR, stamp)
    os.makedirs(folder, exist_ok=True)

    count = 0
    for f in FILES_TO_BACKUP:
        if os.path.exists(f):
            try:
                shutil.copy2(f, os.path.join(folder, f))
                count += 1
            except Exception as e:
                log(f"⚠️ کپی {f} خطا: {e}")

    if count == 0:
        log("ℹ️ هیچ فایلی برای بکاپ نبود")
        shutil.rmtree(folder, ignore_errors=True)
        return

    # ساخت متادیتا
    meta = {"time": datetime.now().isoformat(), "files": count}
    with open(os.path.join(folder, "meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    log(f"✅ بکاپ ساخته شد: {folder} ({count} فایل)")

    # حذف بکاپ‌های قدیمی
    all_backups = sorted([d for d in os.listdir(BACKUP_DIR)
                          if os.path.isdir(os.path.join(BACKUP_DIR, d))])
    while len(all_backups) > MAX_BACKUPS:
        old = all_backups.pop(0)
        shutil.rmtree(os.path.join(BACKUP_DIR, old), ignore_errors=True)
        log(f"🗑️ بکاپ قدیمی حذف شد: {old}")


def restore(backup_name):
    """بازیابی از یک بکاپ مشخص"""
    folder = os.path.join(BACKUP_DIR, backup_name)
    if not os.path.isdir(folder):
        log(f"❌ بکاپ پیدا نشد: {backup_name}")
        return False

    restored = 0
    for f in os.listdir(folder):
        if f == "meta.json": continue
        try:
            shutil.copy2(os.path.join(folder, f), f)
            restored += 1
        except Exception as e:
            log(f"⚠️ بازیابی {f}: {e}")

    log(f"✅ {restored} فایل بازیابی شد از {backup_name}")
    return True


def list_backups():
    if not os.path.exists(BACKUP_DIR):
        return []
    return sorted([d for d in os.listdir(BACKUP_DIR)
                   if os.path.isdir(os.path.join(BACKUP_DIR, d))])


def main():
    log("🚀 سیستم بکاپ دنا شروع شد")
    log(f"📁 مسیر: {BACKUP_DIR}/ | ⏰ هر {BACKUP_INTERVAL_HOURS} ساعت | 📦 حداکثر {MAX_BACKUPS}")

    while True:
        if os.path.exists("STOP"):
            log("🛑 STOP file — توقف بکاپ")
            break
        try:
            backup_now()
        except Exception as e:
            log(f"❌ خطا: {e}")

        # خواب تا بکاپ بعدی (چک STOP هر ۶۰ ثانیه)
        total_sec = BACKUP_INTERVAL_HOURS * 3600
        for _ in range(total_sec // 60):
            if os.path.exists("STOP"):
                break
            time.sleep(60)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "list":
            backups = list_backups()
            print("📦 بکاپ‌های موجود:")
            for b in backups:
                print(f"   {b}")
        elif cmd == "now":
            backup_now()
        elif cmd == "restore" and len(sys.argv) > 2:
            restore(sys.argv[2])
        else:
            print("استفاده:")
            print("  python dena_backup.py            # اجرای مداوم")
            print("  python dena_backup.py now        # بکاپ فوری")
            print("  python dena_backup.py list       # لیست بکاپ‌ها")
            print("  python dena_backup.py restore <نام_بکاپ>")
    else:
        main()
