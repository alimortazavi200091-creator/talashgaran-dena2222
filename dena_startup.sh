#!/bin/bash
# ==========================================
# دنا - اسکریپت راه‌اندازی روی سرور
# ==========================================
# اجرا: bash dena_startup.sh
# ==========================================

set -e

echo "════════════════════════════════════════"
echo "  🚀 راه‌اندازی دنا"
echo "════════════════════════════════════════"

cd ~/dena

# ۱) نصب پیش‌نیازها
echo "📦 نصب پایتون و ابزارها..."
sudo apt update -y
sudo apt install -y python3-pip python3-venv git curl

# ۲) ساخت venv
if [ ! -d "venv" ]; then
    echo "🐍 ساخت محیط مجازی..."
    python3 -m venv venv
fi

source venv/bin/activate

# ۳) نصب کتابخانه‌ها
echo "📚 نصب کتابخانه‌ها..."
pip install --upgrade pip
pip install -r requirements.txt

# ۴) آموزش مدل ML (اگر نیست)
if [ ! -f "dena_model.pkl" ]; then
    echo "🧠 آموزش مدل ML..."
    python dena_train_ml.py
fi

# ۵) تست اتصال
echo "🔌 تست اتصال..."
python dena_test_final.py || echo "⚠️ برخی تست‌ها ناموفق"

# ۶) ساخت systemd service
echo "⚙️ ساخت systemd..."
sudo tee /etc/systemd/system/dena.service > /dev/null <<EOF
[Unit]
Description=Dena Trading Bot
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$HOME/dena
Environment="PATH=$HOME/dena/venv/bin"
ExecStart=$HOME/dena/venv/bin/python $HOME/dena/dena_trader_ai.py
Restart=always
RestartSec=10
StandardOutput=append:$HOME/dena/systemd.log
StandardError=append:$HOME/dena/systemd.log

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/dena-backup.service > /dev/null <<EOF
[Unit]
Description=Dena Backup
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$HOME/dena
Environment="PATH=$HOME/dena/venv/bin"
ExecStart=$HOME/dena/venv/bin/python $HOME/dena/dena_backup.py
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
EOF

# ۷) فعال‌سازی
echo "🔧 فعال‌سازی سرویس‌ها..."
sudo systemctl daemon-reload
sudo systemctl enable dena dena-backup
sudo systemctl start dena dena-backup

# ۸) وضعیت
sleep 3
echo ""
echo "════════════════════════════════════════"
echo "  ✅ راه‌اندازی کامل شد"
echo "════════════════════════════════════════"
sudo systemctl status dena --no-pager | head -5
echo ""
echo "🌐 پنل: http://localhost:5000"
echo "📝 لاگ: tail -f ~/dena/log_account1.txt"
echo "🛑 توقف: sudo systemctl stop dena"
echo "🔄 ریستارت: sudo systemctl restart dena"
echo ""
echo "🔒 دسترسی از راه دور با SSH Tunnel:"
echo "   ssh -i کلید.pem -L 5000:localhost:5000 user@IP -N"
echo "   سپس در مرورگر: http://localhost:5000"
