# ==========================================
# دنا - تنظیمات متمرکز
# ==========================================
# این فایل را در کنار dena_trader_ai.py بگذار و در کد اصلی import کن
# ==========================================

# ===== API Keys =====
API_KEY = "کلید_حساب_اول"
API_SECRET = "سکرت_حساب_اول"
TESTNET = True

# ===== بازار =====
SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TIMEFRAME = "15m"
LIMIT = 200

# ===== تحلیل =====
ANALYZE_INTERVAL = 60
TRADER_INTERVAL = 15
MIN_SCORE = 60
MAX_SIGNAL_AGE = 120

# ===== ریسک =====
RISK_PER_TRADE = 0.01
DAILY_LOSS_LIMIT = 0.03
SL_PCT = 0.02
TP_PCT = 0.04
MAX_TRADE_HOURS = 5

# ===== تومان =====
TOMAN_PER_USDT = 60000
INITIAL_CAPITAL_TOMAN = 1000000

# ===== فایل‌ها =====
MODEL_FILE = "dena_model.pkl"
STATE_FILE = "state_account1.json"
SIGNALS_FILE = "signals_account1.json"
LOG_FILE = "log_account1.txt"

# ===== پنل =====
PORT = 5000
