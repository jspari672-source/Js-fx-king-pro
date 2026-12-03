import os
import json
import datetime as dt
import numpy as np
import pandas as pd
import yfinance as yf
import requests

# ==============================================================================
# JS ALPHA FX BOT v6 (ULTRA-ADVANCE FOREX & GOLD/SILVER CONFIRMED SCANNER)
# 28 Pairs | 10m + 15m + 20m | EMA 9/15 + SR Channel (10) + Candle Patterns
# 3-Candle Catch-Up Logic + 4-Layer Smart Anti-Hunt Stop-Loss Engine
# ==============================================================================
CFG = {
    "telegram_token": os.getenv("TELEGRAM_TOKEN", "9060320504:AAGmdFIW6jy9E3InqN88oLCiYHpbwKGWtMk").strip(),
    "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip(),
    "state_file": "js_alpha_fx_state.json",
    "max_signals_per_run": 4,        # Ek baar ON hone par max 4 best signals
    "cooldown_minutes": 45,          # Same pair par 45 min cooldown
    "min_adx": 20.0,                 # Sideways market block
}

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# --- 28 FOREX PAIRS + GOLD, SILVER & CRUDE OIL ---
FOREX_PAIRS = {
    "EURUSD=X": {"name": "EUR/USD", "pip": 0.0001, "dec": 5},
    "GBPUSD=X": {"name": "GBP/USD", "pip": 0.0001, "dec": 5},
    "USDJPY=X": {"name": "USD/JPY", "pip": 0.01,   "dec": 3},
    "GC=F":     {"name": "XAU/USD (GOLD)",   "pip": 0.10, "dec": 2},
    "SI=F":     {"name": "XAG/USD (SILVER)", "pip": 0.01, "dec": 3},
    "AUDUSD=X": {"name": "AUD/USD", "pip": 0.0001, "dec": 5},
    "USDCAD=X": {"name": "USD/CAD", "pip": 0.0001, "dec": 5},
    "USDCHF=X": {"name": "USD/CHF", "pip": 0.0001, "dec": 5},
    "NZDUSD=X": {"name": "NZD/USD", "pip": 0.0001, "dec": 5},
    "GBPJPY=X": {"name": "GBP/JPY", "pip": 0.01,   "dec": 3},
    "EURJPY=X": {"name": "EUR/JPY", "pip": 0.01,   "dec": 3},
    "EURGBP=X": {"name": "EUR/GBP", "pip": 0.0001, "dec": 5},
    "AUDJPY=X": {"name": "AUD/JPY", "pip": 0.01,   "dec": 3},
    "CADJPY=X": {"name": "CAD/JPY", "pip": 0.01,   "dec": 3},
    "CHFJPY=X": {"name": "CHF/JPY", "pip": 0.01,   "dec": 3},
    "EURAUD=X": {"name": "EUR/AUD", "pip": 0.0001, "dec": 5},
    "EURCAD=X": {"name": "EUR/CAD", "pip": 0.0001, "dec": 5},
    "EURCHF=X": {"name": "EUR/CHF", "pip": 0.0001, "dec": 5},
    "GBPAUD=X": {"name": "GBP/AUD", "pip": 0.0001, "dec": 5},
    "GBPCAD=X": {"name": "GBP/CAD", "pip": 0.0001, "dec": 5},
    "GBPCHF=X": {"name": "GBP/CHF", "pip": 0.0001, "dec": 5},
    "AUDCAD=X": {"name": "AUD/CAD", "pip": 0.0001, "dec": 5},
    "AUDCHF=X": {"name": "AUD/CHF", "pip": 0.0001, "dec": 5},
    "AUDNZD=X": {"name": "AUD/NZD", "pip": 0.0001, "dec": 5},
    "NZDJPY=X": {"name": "NZD/JPY", "pip": 0.01,   "dec": 3},
    "NZDCAD=X": {"name": "NZD/CAD", "pip": 0.0001, "dec": 5},
    "NZDCHF=X": {"name": "NZD/CHF", "pip": 0.0001, "dec": 5},
    "CL=F":     {"name": "USOIL (WTI)", "pip": 0.01, "dec": 2},
}


def now_ist():
    return dt.datetime.now(IST).replace(tzinfo=None)


def is_forex_market_open():
    """Forex Monday 2:30 AM IST se Saturday 2:30 AM IST tak 24x5 chalta hai."""
    ist = now_ist()
    wd = ist.weekday()  # Mon=0 ... Sun=6
    mins = ist.hour * 60 + ist.minute
    if wd == 6:  # Sunday closed
        return False
    if wd == 5 and mins > (2 * 60 + 30):  # Saturday after 2:30 AM closed
        return False
    if wd == 0 and mins < (2 * 60 + 30):  # Monday before 2:30 AM closed
        return False
    return True


def load_state():
    if os.path.exists(CFG["state_file"]):
        try:
            with open(CFG["state_file"], "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"cooldowns": {}}


def save_state(state):
    with open(CFG["state_file"], "w") as f:
        json.dump(state, f, indent=2)


def send_telegram(msg):
    print(msg)
    if not CFG["telegram_token"] or "YOUR_FOREX" in CFG["telegram_token"]:
        print("Error: TELEGRAM_TOKEN missing!")
        return
    url = f"https://api.telegram.org/bot{CFG['telegram_token']}/sendMessage"
    try:
        r = requests.post(
            url,
            json={"chat_id": CFG["telegram_chat_id"], "text": msg, "parse_mode": "HTML"},
            timeout=15,
        )
        print("Telegram Status:", r.status_code)
    except Exception as e:
        print("Telegram Error:", e)


def add_indicators(df):
    c, h, l, o = df["Close"], df["High"], df["Low"], df["Open"]

    # EMA 9, 15, 20, 50
    df["ema9"] = c.ewm(span=9, adjust=False).mean()
    df["ema15"] = c.ewm(span=15, adjust=False).mean()
    df["ema20"] = c.ewm(span=20, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    # MACD (12, 26, 9)
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd_hist"] = (ema12 - ema26) - (ema12 - ema26).ewm(span=9, adjust=False).mean()

    # RSI (14)
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, 1e-9)))

    # ATR (14)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    # ADX (14)
    up = h.diff()
    dn = -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pdi = 100 * pd.Series(pdm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, 1e-9)
    mdi = 100 * pd.Series(mdm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, 1e-9)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, 1e-9)
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    # Supertrend (10, 3)
    atr10 = tr.ewm(alpha=1/10, adjust=False).mean()
    hl2 = (h + l) / 2.0
    upper_band = hl2 + (3.0 * atr10)
    lower_band = hl2 - (3.0 * atr10)
    st_dir = [1] * len(df)
    for i in range(1, len(df)):
        if c.iloc[i] > upper_band.iloc[i - 1]:
            st_dir[i] = 1
        elif c.iloc[i] < lower_band.iloc[i - 1]:
            st_dir[i] = -1
        else:
            st_dir[i] = st_dir[i - 1]
            if st_dir[i] == 1 and lower_band.iloc[i] < lower_band.iloc[i - 1]:
                lower_band.iloc[i] = lower_band.iloc[i - 1]
            if st_dir[i] == -1 and upper_band.iloc[i] > upper_band.iloc[i - 1]:
                upper_band.iloc[i] = upper_band.iloc[i - 1]
    df["supertrend"] = st_dir
    return df


# ==============================================================================
# CANDLESTICK PATTERN DETECTOR (ENGULFING, HAMMER, SHOOTING STAR, MARUBOZU)
# ==============================================================================
def detect_candle_pattern(df):
    curr = df.iloc[-2]  # Last completed candle
    prev = df.iloc[-3]

    o1, h1, l1, c1 = float(prev["Open"]), float(prev["High"]), float(prev["Low"]), float(prev["Close"])
    o2, h2, l2, c2 = float(curr["Open"]), float(curr["High"]), float(curr["Low"]), float(curr["Close"])

    body2 = abs(c2 - o2)
    full_range2 = max(h2 - l2, 1e-9)
    upper_wick2 = h2 - max(o2, c2)
    lower_wick2 = min(o2, c2) - l2

    bull_pattern = None
    bear_pattern = None

    # Bullish Patterns
    if (c1 < o1) and (c2 > o2) and (c2 >= o1) and (o2 <= c1):
        bull_pattern = "BULLISH ENGULFING CANDLE 🕯️🟢"
    elif (lower_wick2 >= 2.0 * body2) and (upper_wick2 <= 0.35 * body2) and (c2 > o2):
        bull_pattern = "BULLISH HAMMER REJECTION 🔨🟢"
    elif (c2 > o2) and (body2 >= 0.72 * full_range2):
        bull_pattern = "STRONG BULLISH MARUBOZU 💪🟢"

    # Bearish Patterns
    if (c1 > o1) and (c2 < o2) and (c2 <= o1) and (o2 >= c1):
        bear_pattern = "BEARISH ENGULFING CANDLE 🕯️🔴"
    elif (upper_wick2 >= 2.0 * body2) and (lower_wick2 <= 0.35 * body2) and (c2 < o2):
        bear_pattern = "SHOOTING STAR REJECTION 🌠🔴"
    elif (c2 < o2) and (body2 >= 0.72 * full_range2):
        bear_pattern = "STRONG BEARISH MARUBOZU 💪🔴"

    return bull_pattern, bear_pattern


# ==============================================================================
# 4-LAYER SMART ANTI-HUNT STOP-LOSS ENGINE (RETAIL SL ZONE PROTECTION)
# ==============================================================================
def calc_forex_anti_hunt_sl(df, df_daily, entry, side, atr, dec, pip):
    if pd.isna(atr) or atr <= 0:
        atr = entry * 0.003

    # Layer 1: Pichhli 15 candles ke Retail Swing High/Low SL zones
    swing_low = float(df["Low"].iloc[-17:-2].min())
    swing_high = float(df["High"].iloc[-17:-2].max())

    # Layer 2: SR Channel (10) Support & Resistance Zones
    sr_lookback = df.iloc[-12:-2]
    res_top = float(sr_lookback["High"].max())
    sup_bot = float(sr_lookback["Low"].min())

    # Layer 3: Previous Day High (PDH) & Previous Day Low (PDL) Liquidity Zones
    pdh = float(df_daily["High"].iloc[-2]) if df_daily is not None and len(df_daily) >= 2 else None
    pdl = float(df_daily["Low"].iloc[-2]) if df_daily is not None and len(df_daily) >= 2 else None

    if side == "BUY":
        retail_floor = min(swing_low, sup_bot)
        raw_sl = min(retail_floor - (0.85 * atr), entry - (1.40 * atr))
        if pdl and abs(raw_sl - pdl) < (0.60 * atr):
            raw_sl = min(raw_sl, pdl - (0.45 * atr))
        # Layer 4: Round Number (.00 / .50) Institutional Sweep Guard
        raw_sl -= (3 * pip)
        sl = round(raw_sl, dec)
        risk = max(entry - sl, 0.8 * atr)
        t1 = round(entry + (1.6 * risk), dec)
        t2 = round(entry + (2.6 * risk), dec)
        t3 = round(entry + (4.0 * risk), dec)
        sl_reason = f"Below Swing Low ({round(swing_low, dec)}) & SR Sup ({round(sup_bot, dec)})"
        if pdl:
            sl_reason += f" | PDL ({round(pdl, dec)}) Safe"
    else:
        retail_ceil = max(swing_high, res_top)
        raw_sl = max(retail_ceil + (0.85 * atr), entry + (1.40 * atr))
        if pdh and abs(raw_sl - pdh) < (0.60 * atr):
            raw_sl = max(raw_sl, pdh + (0.45 * atr))
        raw_sl += (3 * pip)
        sl = round(raw_sl, dec)
        risk = max(sl - entry, 0.8 * atr)
        t1 = round(entry - (1.6 * risk), dec)
        t2 = round(entry - (2.6 * risk), dec)
        t3 = round(entry - (4.0 * risk), dec)
        sl_reason = f"Above Swing High ({round(swing_high, dec)}) & SR Res ({round(res_top, dec)})"
        if pdh:
            sl_reason += f" | PDH ({round(pdh, dec)}) Safe"

    sl_pips = round(abs(entry - sl) / pip, 1)
    t1_pips = round(abs(t1 - entry) / pip, 1)
    return sl, t1, t2, t3, sl_pips, t1_pips, sl_reason


# ==============================================================================
# TIMEFRAME SCANNER WITH 3-CANDLE CATCH-UP (GAP MEIN BANA SIGNAL MISS NAHI HOGA)
# ==============================================================================
def scan_tf_catchup(df, df_daily, meta, tf_label):
    if df is None or len(df) < 55:
        return None

    df = add_indicators(df.copy())
    curr = df.iloc[-2]         # Latest closed candle
    recent_3 = df.iloc[-4:-1]  # Last 3 closed candles (Catch-Up Window)
    sr_zone = df.iloc[-12:-2]

    res_top = float(sr_zone["High"].max())
    res_bot = float(sr_zone[["Open", "Close"]].max(axis=1).max())
    sup_bot = float(sr_zone["Low"].min())
    sup_top = float(sr_zone[["Open", "Close"]].min(axis=1).min())

    price = float(curr["Close"])
    ema9, ema15, ema50 = float(curr["ema9"]), float(curr["ema15"]), float(curr["ema50"])
    rsi = float(curr["rsi"]) if not pd.isna(curr["rsi"]) else 50.0
    adx = float(curr["adx"]) if not pd.isna(curr["adx"]) else 15.0
    atr = float(curr["atr"]) if not pd.isna(curr["atr"]) else price * 0.002
    st = int(curr["supertrend"])
    macd_h = float(curr["macd_hist"]) if not pd.isna(curr["macd_hist"]) else 0.0

    if adx < CFG["min_adx"]:
        return None

    # 3-Candle Catch-Up: Pichhli 3 candles mein EMA 9/15 cross ya SR break hua ho
    bull_cross_catchup = (recent_3["ema9"] <= recent_3["ema15"]).any() and (ema9 > ema15)
    bear_cross_catchup = (recent_3["ema9"] >= recent_3["ema15"]).any() and (ema9 < ema15)
    res_break = price > res_top
    sup_break = price < sup_bot

    bull_candle, bear_candle = detect_candle_pattern(df)

    side = None
    trigger_notes = []
    score = 0

    # CONFIRMED BUY CHECK
    if (ema9 > ema15) and (bull_cross_catchup or res_break) and (price > ema50) and (st == 1) and (macd_h > 0):
        if 48 <= rsi <= 75:
            side = "BUY"
            if res_break:
                trigger_notes.append("SR Resistance Breakout 🚀")
            if bull_cross_catchup:
                trigger_notes.append("EMA 9/15 Bullish Cross ⚡")
            if bull_candle:
                trigger_notes.append(bull_candle)
            score = int(min(100, 76 + (adx - 20) + (8 if bull_candle else 0) + (8 if res_break else 0)))

    # CONFIRMED SELL CHECK
    elif (ema9 < ema15) and (bear_cross_catchup or sup_break) and (price < ema50) and (st == -1) and (macd_h < 0):
        if 25 <= rsi <= 52:
            side = "SELL"
            if sup_break:
                trigger_notes.append("SR Support Breakdown 📉")
            if bear_cross_catchup:
                trigger_notes.append("EMA 9/15 Bearish Cross ⚡")
            if bear_candle:
                trigger_notes.append(bear_candle)
            score = int(min(100, 76 + (adx - 20) + (8 if bear_candle else 0) + (8 if sup_break else 0)))

    if not side:
        return None

    dec, pip = meta["dec"], meta["pip"]
    entry = round(price, dec)
    sl, t1, t2, t3, sl_pips, t1_pips, sl_reason = calc_forex_anti_hunt_sl(
        df, df_daily, entry, side, atr, dec, pip
    )

    return {
        "tf": tf_label,
        "side": side,
        "score": score,
        "triggers": " + ".join(trigger_notes) if trigger_notes else "EMA 9/15 + SR Channel Confirmed",
        "entry": entry,
        "sl": sl,
        "t1": t1,
        "t2": t2,
        "t3": t3,
        "sl_pips": sl_pips,
        "t1_pips": t1_pips,
        "sl_reason": sl_reason,
        "res_zone": f"{round(res_bot, dec)}–{round(res_top, dec)}",
        "sup_zone": f"{round(sup_bot, dec)}–{round(sup_top, dec)}",
        "adx": round(adx, 1),
        "rsi": round(rsi, 1),
    }


def analyze_forex_pair(ticker, meta, state, now_ts):
    cd_secs = CFG["cooldown_minutes"] * 60
    if (now_ts - state.get("cooldowns", {}).get(ticker, 0)) < cd_secs:
        return None

    try:
        df_5m = yf.download(ticker, period="5d", interval="5m", progress=False)
        df_1d = yf.download(ticker, period="1mo", interval="1d", progress=False)
        if df_5m is None or df_5m.empty:
            return None
        if isinstance(df_5m.columns, pd.MultiIndex):
            df_5m.columns = df_5m.columns.get_level_values(0)
        if df_1d is not None and isinstance(df_1d.columns, pd.MultiIndex):
            df_1d.columns = df_1d.columns.get_level_values(0)

        df_5m = df_5m[["Open", "High", "Low", "Close"]].dropna()
        if len(df_5m) < 250:
            return None

        agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
        df_10m = df_5m.resample("10min").agg(agg).dropna()
        df_15m = df_5m.resample("15min").agg(agg).dropna()
        df_20m = df_5m.resample("20min").agg(agg).dropna()

        s10 = scan_tf_catchup(df_10m, df_1d, meta, "10 MIN")
        s15 = scan_tf_catchup(df_15m, df_1d, meta, "15 MIN")
        s20 = scan_tf_catchup(df_20m, df_1d, meta, "20 MIN")

        valid = [s for s in (s10, s15, s20) if s is not None]
        if not valid:
            return None

        valid.sort(key=lambda x: x["score"], reverse=True)
        best = valid[0]
        matched_tfs = [s["tf"] for s in valid if s["side"] == best["side"]]
        best["tf_badge"] = " + ".join(matched_tfs)
        if len(matched_tfs) >= 2:
            best["score"] = min(100, best["score"] + 10)

        best["ticker"] = ticker
        best["pair_name"] = meta["name"]
        return best
    except Exception:
        return None


# ==============================================================================
# MASTER CONTROLLER: ON HOTE HI SAARE 28 PAIRS SCAN -> SEND -> SAVE -> OFF
# ==============================================================================
def run_forex_bot():
    ist = now_ist()
    if not is_forex_market_open():
        print(f"[{ist:%d-%b %I:%M %p IST}] Forex Market Closed (Weekend). Waiting for Monday 2:30 AM IST.")
        return

    state = load_state()
    now_ts = dt.datetime.now(dt.timezone.utc).timestamp()
    found_signals = []

    print(f"[{ist:%d-%b %I:%M %p IST}] Bot ON -> Scanning all {len(FOREX_PAIRS)} Forex & Gold/Silver pairs...")

    for ticker, meta in FOREX_PAIRS.items():
        res = analyze_forex_pair(ticker, meta, state, now_ts)
        if res:
            found_signals.append(res)

    found_signals.sort(key=lambda x: x["score"], reverse=True)
    sent = 0

    for s in found_signals[:CFG["max_signals_per_run"]]:
        side_icon = "BUY / LONG 🟢" if s["side"] == "BUY" else "SELL / SHORT 🔴"
        msg = (
            f"🌍 <b>CONFIRMED FOREX SIGNAL: {s['pair_name']} ({side_icon})</b>\n"
            f"⏱️ <b>Confirmed Timeframe:</b> <b>{s['tf_badge']}</b>\n"
            f"⭐ <b>Setup Score:</b> {s['score']}/100 (3-Candle Catch-Up ✅)\n"
            f"⚡ <b>Confirmation:</b> {s['triggers']}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🎯 <b>Entry Price:</b> <b>{s['entry']}</b>\n"
            f"🛡️ <b>Smart Anti-Hunt SL:</b> <b>{s['sl']}</b> ({s['sl_pips']} Pips)\n"
            f"   <i>({s['sl_reason']})</i>\n"
            f"✅ <b>Target 1:</b> <b>{s['t1']}</b> (+{s['t1_pips']} Pips)\n"
            f"✅ <b>Target 2:</b> <b>{s['t2']}</b>\n"
            f"✅ <b>Target 3:</b> <b>{s['t3']}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🧱 <b>SR Channel (10):</b> Res {s['res_zone']} | Sup {s['sup_zone']}\n"
            f"📊 <b>Tech Strength:</b> ADX {s['adx']} | RSI {s['rsi']} | Supertrend ✅ | MACD ✅\n"
            f"⏰ <b>Scan Time:</b> {ist:%d-%b %I:%M %p IST}"
        )
        send_telegram(msg)
        state.setdefault("cooldowns", {})[s["ticker"]] = now_ts
        sent += 1

    save_state(state)
    print(f"[{ist:%d-%b %I:%M %p IST}] Scan Complete. Confirmed Forex Signals Sent: {sent}. Bot going OFF until next trigger.")


if __name__ == "__main__":
    run_forex_bot()
