# binarias_triple_confluencia_pc.py
# Script profesional para opciones binarias — PC
# Requisitos:
# pip install python-binance pandas numpy matplotlib ta colorama

import os
import time
import random
import winsound
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
from colorama import Fore, Style, init
import ta
from binance.client import Client
import warnings
warnings.filterwarnings("ignore")
init(autoreset=True)
plt.ion()

# -------------------- CONFIG --------------------
# === CLAVES DE API BINANCE ===
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
ACTIVOS = ["BTCUSDT", "EURUSD", "ETHUSDT", "SOLUSDT", "GBPJPY"]
TIMEFRAMES = ["3m", "5m"]
LIMIT = 200
INTERVALO_ANALISIS = 25   # segundos entre actualizaciones
LOG_CSV = "binary_signals_log.csv"
CONFIRM_THRESHOLD = 10     # puntuación mínima (de confirmaciones) para considerar una señal fuerte
REQUIRE_SYNC = True       # requiere confirmación en ambas TF (3m y 5m)

# -------------------- BINANCE CLIENT (opcional) --------------------
usar_binance = False
client = None
try:
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
        print("Conectado a Binance.")
    else:
        raise Exception("Modo demo sin API")
except Exception:
    usar_binance = False
    client = None
    print("Modo DEMO activo (datos sintéticos para algunos símbolos).")

# -------------------- UTIL --------------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def beep_alert():
    try:
        winsound.Beep(1000, 350)
    except Exception:
        print("🔔 ALERTA (no pudo sonar winsound)")

def safe_get_klines(symbol, interval, limit=200):
    """Devuelve dataframe con timestamp, open, high, low, close, volume"""
    if usar_binance and symbol.endswith("USDT"):
        kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(kl, columns=['ts','open','high','low','close','volume','close_time','qav','trades','tb_base','tb_quote','ignore'])
        df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
        df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
        return df[['timestamp','open','high','low','close','volume']]
    else:
        # DEMO synthetic (suitable for FX pairs or when no API)
        end = datetime.utcnow()
        step = int(interval[:-1])
        times = [end - timedelta(minutes=i*step) for i in range(limit)][::-1]
        base = {
            "EURUSD": 1.08,
            "GBPJPY": 160.0
        }.get(symbol, 30000 + random.uniform(-2000, 2000))
        noise_scale = 0.0004 if symbol in ["EURUSD","GBPJPY"] else 0.002
        noise = np.random.normal(0, noise_scale, size=limit).cumsum()
        close = base * (1 + noise)
        high = close * (1 + np.random.uniform(0.0002, 0.0015, size=limit))
        low = close * (1 - np.random.uniform(0.0002, 0.0015, size=limit))
        openp = close * (1 + np.random.uniform(-0.0008, 0.0008, size=limit))
        volume = np.random.uniform(10, 1000, size=limit)
        df = pd.DataFrame({'timestamp': times, 'open': openp, 'high': high, 'low': low, 'close': close, 'volume': volume})
        return df

# -------------------- INDICADORES --------------------
def add_indicators(df):
    df = df.copy().reset_index(drop=True)
    df['EMA9'] = ta.trend.ema_indicator(df['close'], window=9)
    df['EMA21'] = ta.trend.ema_indicator(df['close'], window=21)
    df['EMA50'] = ta.trend.ema_indicator(df['close'], window=50)
    df['EMA200'] = ta.trend.ema_indicator(df['close'], window=200)
    df['RSI'] = ta.momentum.rsi(df['close'], window=14)
    macd = ta.trend.MACD(df['close'])
    df['MACD'] = macd.macd()
    df['MACD_SIG'] = macd.macd_signal()
    df['ADX'] = ta.trend.adx(df['high'], df['low'], df['close'], window=14)
    df['ATR'] = ta.volatility.average_true_range(df['high'], df['low'], df['close'], window=14)
    bb = ta.volatility.BollingerBands(df['close'], window=20, window_dev=2)
    df['BB_H'] = bb.bollinger_hband()
    df['BB_L'] = bb.bollinger_lband()
    # SMA volume
    df['VOL_SMA20'] = df['volume'].rolling(20).mean()
    return df

# -------------------- PATRONES --------------------
def detectar_patrones(df):
    patrones = []
    n = len(df)
    if n < 3:
        return patrones
    o, c, h, l = df['open'], df['close'], df['high'], df['low']
    # Última vela
    body = abs(c.iloc[-1] - o.iloc[-1]) + 1e-12
    lower_wick = (o.iloc[-1] - l.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (c.iloc[-1] - l.iloc[-1])
    upper_wick = (h.iloc[-1] - c.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (h.iloc[-1] - o.iloc[-1])
    # Martillo
    if (lower_wick > body * 2) and (upper_wick < body * 0.6):
        patrones.append(("Martillo", "CALL"))
    # Shooting star
    if (upper_wick > body * 2) and (lower_wick < body * 0.6):
        patrones.append(("Shooting Star", "PUT"))
    # Engulfing
    if n >= 2:
        if (c.iloc[-1] > o.iloc[-1]) and (c.iloc[-2] < o.iloc[-2]) and (c.iloc[-1] > o.iloc[-2]) and (o.iloc[-1] < c.iloc[-2]):
            patrones.append(("Bullish Engulfing", "CALL"))
        if (c.iloc[-1] < o.iloc[-1]) and (c.iloc[-2] > o.iloc[-2]) and (c.iloc[-1] < o.iloc[-2]) and (o.iloc[-1] > c.iloc[-2]):
            patrones.append(("Bearish Engulfing", "PUT"))
    # double bottom/top (simple)
    if n >= 6:
        last5 = df['close'].iloc[-6:-1].values
        mid = df['close'].iloc[-3]
        if abs(mid - last5.min()) < 1e-9:
            patrones.append(("Doble Suelo", "CALL"))
        if abs(mid - last5.max()) < 1e-9:
            patrones.append(("Doble Techo", "PUT"))
    return patrones

# -------------------- CONFIRMACIONES --------------------
def confirmations_score(df, direction):
    """direction: 'CALL' or 'PUT' -> devuelve score y detalles"""
    score = 0; details = []
    last = df.iloc[-1]
    # EMA cross (short)
    if direction == "CALL":
        if df['EMA9'].iloc[-1] > df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2] <= df['EMA21'].iloc[-2]:
            score += 1; details.append("EMA cross up")
    else:
        if df['EMA9'].iloc[-1] < df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2] >= df['EMA21'].iloc[-2]:
            score += 1; details.append("EMA cross down")
    # MACD cross
    if direction == "CALL":
        if df['MACD'].iloc[-2] < df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1] > df['MACD_SIG'].iloc[-1]:
            score += 1; details.append("MACD cross")
    else:
        if df['MACD'].iloc[-2] > df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1] < df['MACD_SIG'].iloc[-1]:
            score += 1; details.append("MACD cross")
    # RSI momentum
    if direction == "CALL":
        if df['RSI'].iloc[-1] < 60 and df['RSI'].iloc[-1] > df['RSI'].iloc[-2]:
            score += 1; details.append("RSI up")
    else:
        if df['RSI'].iloc[-1] > 40 and df['RSI'].iloc[-1] < df['RSI'].iloc[-2]:
            score += 1; details.append("RSI down")
    # ADX strong
    if df['ADX'].iloc[-1] >= 25:
        score += 1; details.append("ADX strong")
    # ATR relative
    atr_rel = df['ATR'].iloc[-1] / (df['close'].iloc[-1] + 1e-9)
    if atr_rel > 0.0008:
        score += 1; details.append("ATR ok")
    # Bollinger breakout
    if direction == "CALL" and last['close'] > df['BB_H'].iloc[-1]:
        score += 1; details.append("BB breakout up")
    if direction == "PUT" and last['close'] < df['BB_L'].iloc[-1]:
        score += 1; details.append("BB breakout down")
    # Volume spike
    if 'volume' in df.columns and not df['VOL_SMA20'].isna().all():
        vol_rel = last['volume'] / (df['VOL_SMA20'].iloc[-1] + 1e-9)
        if vol_rel > 1.5:
            score += 1; details.append("Volume spike")
    return score, details

def compute_confidence_pct(score, max_score=7):
    return min(100.0, (score / max_score) * 100.0)

def classify_label(conf_pct):
    if conf_pct >= 66:
        return "ALTA"
    elif conf_pct >= 40:
        return "MEDIA"
    else:
        return "BAJA"

# -------------------- PROYECCIÓN 5m --------------------
def project_5min(df):
    y = df['close'].values[-30:]
    if len(y) < 6:
        return None, 0
    x = np.arange(len(y))
    coef = np.polyfit(x, y, 1)
    slope = coef[0]
    proj = float(y[-1] + slope * 5)
    return proj, slope

# -------------------- LOGGING --------------------
def log_signal(symbol, timeframe, timestamp, direction, conf_label, conf_pct, score, details, patterns, trend, price):
    row = {
        "timestamp": timestamp,
        "symbol": symbol,
        "timeframe": timeframe,
        "direction": direction,
        "confidence_label": conf_label,
        "confidence_pct": round(conf_pct,1),
        "score": score,
        "details": "|".join(details),
        "patterns": "|".join([p for p,k in patterns]),
        "trend": trend,
        "price": price
    }
    dfrow = pd.DataFrame([row])
    header = not os.path.exists(LOG_CSV)
    dfrow.to_csv(LOG_CSV, mode='a', header=header, index=False)

# -------------------- PLOTTING (candles + arrows) --------------------
def plot_candles(ax, df, width=0.0006, color_up="#4caf50", color_down="#f44336"):
    """Dibuja velas simples en ax. width es en días (mdates)."""
    df2 = df.copy()
    df2['date_num'] = mdates.date2num(df2['timestamp'])
    for idx, row in df2.iterrows():
        t = row['date_num']
        o, h, l, c = row['open'], row['high'], row['low'], row['close']
        color = color_up if c >= o else color_down
        # wick
        ax.plot([t, t], [l, h], color=color, linewidth=0.6)
        # body (rectangle)
        lower = min(o, c)
        height = abs(c - o)
        # small height guard
        if height == 0:
            height = (df['close'].iloc[-1] * 0.00002)
        rect = Rectangle((t - width/2, lower), width, height, color=color, alpha=0.9)
        ax.add_patch(rect)
    ax.xaxis_date()
    ax.autoscale_view()

def annotate_arrow(ax, timestamp, price, direction):
    x = mdates.date2num(timestamp)
    if direction == "CALL":
        ax.annotate("▲", xy=(x, price), xytext=(0,8), textcoords="offset points",
                    ha="center", va="bottom", color="lime", fontsize=18, weight="bold",
                    bbox=dict(boxstyle="round,pad=0.2", fc="black", ec="none", alpha=0.6))
    else:
        ax.annotate("▼", xy=(x, price), xytext=(0,-10), textcoords="offset points",
                    ha="center", va="top", color="red", fontsize=18, weight="bold",
                    bbox=dict(boxstyle="round,pad=0.2", fc="black", ec="none", alpha=0.6))

# -------------------- PANEL INIT --------------------
def init_panel(symbols):
    n = len(symbols)
    fig, axs = plt.subplots(n, len(TIMEFRAMES), figsize=(6*len(TIMEFRAMES), 4*n), squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    plt.subplots_adjust(hspace=0.6)
    return fig, axs

def format_ax(ax):
    ax.set_facecolor("#0f0f0f")
    ax.tick_params(colors="white")
    for spine in ax.spines.values():
        spine.set_color("#333333")

# -------------------- UPDATE LOOP --------------------
def update_once(symbols, axs):
    results = {}
    for i, sym in enumerate(symbols):
        # collect per-timeframe results to check sync
        tf_results = {}
        for j, tf in enumerate(TIMEFRAMES):
            try:
                df = safe_get_klines(sym, tf, limit=LIMIT)
                df = add_indicators(df)
                # market trend detection
                trend = "LATERAL" if df['ADX'].iloc[-1] < 20 else ("ALCISTA" if df['EMA50'].iloc[-1] > df['EMA200'].iloc[-1] else "BAJISTA")
                # patterns
                patterns = detectar_patrones(df)
                # confirmations per side
                score_call, det_call = confirmations_score(df, "CALL")
                score_put, det_put = confirmations_score(df, "PUT")
                # pick best side evidence
                if score_call > score_put:
                    direction = "CALL"; score = score_call; details = det_call
                elif score_put > score_call:
                    direction = "PUT"; score = score_put; details = det_put
                else:
                    direction = "NONE"; score = max(score_call, score_put); details = det_call if score_call>=score_put else det_put
                conf_pct = compute_confidence_pct(score, max_score=7)
                conf_label = classify_label(conf_pct)
                proj, slope = project_5min(df)
                # plotting
                ax = axs[i][j]
                ax.clear()
                format_ax(ax)
                plot_candles(ax, df.tail(80))
                ax.plot(df['timestamp'], df['EMA9'], color="#FFD700", linewidth=0.8, label="EMA9")
                ax.plot(df['timestamp'], df['EMA21'], color="#00FFFF", linewidth=0.8, label="EMA21")
                if proj is not None:
                    future_times = [df['timestamp'].iloc[-1] + timedelta(minutes=k*int(tf[:-1])) for k in range(1,6)]
                    y_future = np.linspace(df['close'].iloc[-1], proj, num=5)
                    times_plot = [df['timestamp'].iloc[-1]] + future_times
                    y_plot = [df['close'].iloc[-1]] + list(y_future)
                    ax.plot(times_plot, y_plot, linestyle="--", color="#7CFC00" if slope>0 else "#FF4500", linewidth=1.4, label="Proyección 5m")
                    ax.annotate(f"{proj:.6f}", xy=(future_times[-1], y_future[-1]), color="white", fontsize=8)
                # mark patterns (annotate last candle)
                pat_names = []
                for p, kind in patterns:
                    pat_names.append(p)
                # add arrows if signal qualifies (but only display arrow on chart if strong AND optionally confirm sync)
                price = df['close'].iloc[-1]
                title = f"{sym} {tf} | Trend:{trend} | Dir:{direction} {conf_label}({conf_pct:.0f}%)"
                ax.set_title(title, color="white", fontsize=9)
                ax.legend(loc="upper left", facecolor="#222222")
                # logging & alerting (if meets thresholds)
                tf_results[tf] = {
                    "df": df, "direction": direction, "score": score, "conf_pct": conf_pct,
                    "conf_label": conf_label, "details": details, "patterns": patterns, "trend": trend, "proj": proj
                }
            except Exception as e:
                print(f"⚠️ Error {sym} {tf}: {e}")
                tf_results[tf] = None
        # After both timeframes processed -> check synchronization and emit arrow & log
        res_3m = tf_results.get("3m")
        res_5m = tf_results.get("5m")
        # require both exist
        if res_3m and res_5m:
            # require same direction and both at least MEDIA, and score threshold
            same_dir = (res_3m['direction'] == res_5m['direction']) and res_3m['direction'] in ["CALL","PUT"]
            both_medium = (res_3m['conf_label'] in ["ALTA","MEDIA"]) and (res_5m['conf_label'] in ["ALTA","MEDIA"])
            score_ok = (res_3m['score'] >= CONFIRM_THRESHOLD) and (res_5m['score'] >= CONFIRM_THRESHOLD)
            if REQUIRE_SYNC:
                signal_ok = same_dir and both_medium and score_ok
            else:
                # if no sync required, accept if either tf strong
                signal_ok = (res_3m['score'] >= CONFIRM_THRESHOLD) or (res_5m['score'] >= CONFIRM_THRESHOLD)
            if signal_ok:
                direction = res_3m['direction']
                conf_pct = (res_3m['conf_pct'] + res_5m['conf_pct']) / 2.0
                conf_label = "ALTA" if conf_pct >= 66 else ("MEDIA" if conf_pct >=40 else "BAJA")
                patterns = res_3m['patterns'] + res_5m['patterns']
                trend = res_3m['trend']
                price = res_3m['df']['close'].iloc[-1]
                # annotate arrows on both TF plots at the last candle
                annotate_arrow(axs[i][0], res_3m['df']['timestamp'].iloc[-1], price, direction)  # 3m column
                annotate_arrow(axs[i][1], res_5m['df']['timestamp'].iloc[-1], price, direction)  # 5m column
                # sound + console + log
                beep_alert()
                color = Fore.GREEN if direction=="CALL" else Fore.RED
                print(color + f"[{now_utc()}] SIGNAL {sym} -> {direction} | {conf_label} ({conf_pct:.0f}%) | score3m={res_3m['score']} score5m={res_5m['score']} patterns={[p for p,_ in patterns]} trend={trend}")
                log_signal(sym, "3m/5m", now_utc(), direction, conf_label, conf_pct, (res_3m['score']+res_5m['score'])//2, res_3m['details']+res_5m['details'], patterns, trend, price)
        results[sym] = tf_results
    return results

# -------------------- MAIN --------------------
def main():
    fig, axs = init_panel(ACTIVOS)
    print("Iniciando BINARIAS Triple Confluencia Pro (PC). Ctrl+C para detener.")
    try:
        while True:
            update_once(ACTIVOS, axs)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("Detenido por usuario.")
    except Exception as e:
        print("Error principal:", e)

if __name__ == "__main__":
    main()
