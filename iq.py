# binarias_pro_panel_iq.py
# Sistema profesional para opciones binarias — multi-activo (EURUSD, GBPJPY, BTCUSD, ETHUSD)
# Temporalidades: 1m, 3m, 5m
# Requisitos:
#   pip install iqoptionapi pandas numpy matplotlib ta

import os
import time
import random
import platform
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import ta
import warnings
from iqoptionapi.stable_api import IQ_Option

warnings.filterwarnings("ignore")
plt.ion()

# ---------------- CONFIG ----------------
IQ_EMAIL = "frankokmc@gmail.com"        # <--- pon aquí tu correo IQ Option
IQ_PASSWORD = "Ve20672182"           # <--- pon aquí tu contraseña
ACTIVOS = ["EURUSD", "GBPJPY", "BTCUSD", "ETHUSD"]
TIMEFRAMES = ["1m", "3m", "5m"]
LIMIT = 200
INTERVALO_ANALISIS = 20  # segundos entre actualizaciones
LOG_CSV = "binary_signals_log.csv"

# ---------------- CONEXIÓN IQ OPTION ----------------
usar_iqoption = False
iq = None
try:
    iq = IQ_Option(IQ_EMAIL, IQ_PASSWORD)
    iq.connect()
    if iq.check_connect():
        usar_iqoption = True
        print("✅ Conectado correctamente a IQ Option.")
    else:
        raise Exception("Error de conexión.")
except Exception as e:
    usar_iqoption = False
    print("⚠️ No se pudo conectar a IQ Option, usando modo DEMO:", e)

# ---------------- UTILIDADES ----------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

# ---------------- DATOS (IQ OPTION o DEMO) ----------------
def safe_get_klines(symbol, interval, limit=200):
    """Obtiene velas desde IQ Option si está disponible, o genera datos simulados."""
    if usar_iqoption:
        try:
            tf_map = {"1m": 60, "3m": 180, "5m": 300}
            if interval not in tf_map:
                raise ValueError(f"Temporalidad {interval} no soportada.")
            sec = tf_map[interval]
            end = time.time()
            candles = iq.get_candles(symbol, sec, limit, end)
            df = pd.DataFrame(candles)
            df.rename(columns={"from": "timestamp"}, inplace=True)
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s")
            df.rename(columns={"max": "high", "min": "low"}, inplace=True)
            return df[["timestamp", "open", "high", "low", "close", "volume"]]
        except Exception as e:
            print(f"⚠️ Error IQ Option ({symbol}, {interval}): {e}")

    # --- MODO DEMO ---
    end = datetime.utcnow()
    times = [end - timedelta(minutes=i * int(interval[:-1])) for i in range(limit)][::-1]
    base = {"EURUSD": 1.08, "GBPJPY": 160.0}.get(symbol, 30000 + random.uniform(-2000, 2000))
    noise = np.random.normal(0, 0.0005 if symbol in ["EURUSD","GBPJPY"] else 0.002, size=limit).cumsum()
    close = base * (1 + noise)
    high = close * (1 + np.random.uniform(0.0002, 0.0015, size=limit))
    low = close * (1 - np.random.uniform(0.0002, 0.0015, size=limit))
    openp = close * (1 + np.random.uniform(-0.0008, 0.0008, size=limit))
    volume = np.random.uniform(10, 1000, size=limit)
    df = pd.DataFrame({
        'timestamp': times,
        'open': openp,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    })
    return df

# ---------------- INDICADORES ----------------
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
    return df

# ---------------- PATRONES ----------------
def detectar_patrones(df):
    patrones = []
    n = len(df)
    if n < 3:
        return patrones
    o, c, h, l = df['open'], df['close'], df['high'], df['low']
    body = abs(c.iloc[-1] - o.iloc[-1])
    lw = (o.iloc[-1] - l.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (c.iloc[-1] - l.iloc[-1])
    uw = (h.iloc[-1] - c.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (h.iloc[-1] - o.iloc[-1])
    if (lw > body * 2) and (uw < body * 0.5): patrones.append(("Martillo", "CALL"))
    if (uw > body * 2) and (lw < body * 0.5): patrones.append(("Shooting Star", "PUT"))
    if n >= 2:
        if (c.iloc[-1] > o.iloc[-1]) and (c.iloc[-2] < o.iloc[-2]) and (c.iloc[-1] > o.iloc[-2]) and (o.iloc[-1] < c.iloc[-2]):
            patrones.append(("Bullish Engulfing", "CALL"))
        if (c.iloc[-1] < o.iloc[-1]) and (c.iloc[-2] > o.iloc[-2]) and (c.iloc[-1] < o.iloc[-2]) and (o.iloc[-1] > c.iloc[-2]):
            patrones.append(("Bearish Engulfing", "PUT"))
    return patrones

# ---------------- CONFIRMACIONES ----------------
def confirmations_score(df, direction):
    score, details = 0, []
    last = df.iloc[-1]
    if direction == "CALL":
        if df['EMA9'].iloc[-1] > df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2] <= df['EMA21'].iloc[-2]:
            score += 1; details.append("EMA cross up")
    else:
        if df['EMA9'].iloc[-1] < df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2] >= df['EMA21'].iloc[-2]:
            score += 1; details.append("EMA cross down")
    if direction == "CALL":
        if df['MACD'].iloc[-2] < df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1] > df['MACD_SIG'].iloc[-1]:
            score += 1; details.append("MACD cross")
    else:
        if df['MACD'].iloc[-2] > df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1] < df['MACD_SIG'].iloc[-1]:
            score += 1; details.append("MACD cross")
    if direction == "CALL" and df['RSI'].iloc[-1] < 55 and df['RSI'].iloc[-1] > df['RSI'].iloc[-2]:
        score += 1; details.append("RSI up")
    if direction == "PUT" and df['RSI'].iloc[-1] > 45 and df['RSI'].iloc[-1] < df['RSI'].iloc[-2]:
        score += 1; details.append("RSI down")
    if df['ADX'].iloc[-1] >= 25: score += 1; details.append("ADX strong")
    if df['ATR'].iloc[-1] / df['close'].iloc[-1] > 0.0008: score += 1; details.append("ATR ok")
    if direction == "CALL" and last['close'] > df['BB_H'].iloc[-1]: score += 1; details.append("BB breakout up")
    if direction == "PUT" and last['close'] < df['BB_L'].iloc[-1]: score += 1; details.append("BB breakout down")
    return score, details

def classify_signal(score):
    if score >= 4: return "ALTA", 0.9
    elif score == 3: return "MEDIA", 0.7
    else: return "BAJA", 0.5

# ---------------- PANEL ----------------
def init_panel(symbols):
    fig, axs = plt.subplots(len(symbols), len(TIMEFRAMES), figsize=(6*len(TIMEFRAMES), 4*len(symbols)), squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    plt.subplots_adjust(hspace=0.4)
    return fig, axs

def format_ax(ax):
    ax.set_facecolor("#111111")
    ax.tick_params(colors="white")
    for s in ax.spines.values(): s.set_color("#333333")

# ---------------- LOOP ----------------
def update_once(symbols, axs):
    for i, sym in enumerate(symbols):
        for j, tf in enumerate(TIMEFRAMES):
            try:
                df = safe_get_klines(sym, tf, limit=LIMIT)
                df = add_indicators(df)
                trend = "LATERAL" if df['ADX'].iloc[-1] < 20 else ("ALCISTA" if df['EMA50'].iloc[-1] > df['EMA200'].iloc[-1] else "BAJISTA")
                patterns = detectar_patrones(df)
                sc_call, det_call = confirmations_score(df, "CALL")
                sc_put, det_put = confirmations_score(df, "PUT")
                if sc_call > sc_put: direction, score, details = "CALL", sc_call, det_call
                elif sc_put > sc_call: direction, score, details = "PUT", sc_put, det_put
                else: direction, score, details = "NONE", sc_call, det_call
                conf_label, conf_pct = classify_signal(score)
                ax = axs[i][j]
                ax.clear()
                format_ax(ax)
                ax.plot(df['timestamp'], df['close'], color="#5DA5FF", linewidth=1.2)
                ax.plot(df['timestamp'], df['EMA9'], color="#FFD700", linewidth=0.9)
                ax.plot(df['timestamp'], df['EMA21'], color="#00FFFF", linewidth=0.9)
                ax.set_title(f"{sym} {tf} | {direction} {conf_label} ({conf_pct*100:.0f}%) | Trend:{trend}",
                             color="white", fontsize=9)
                ax.grid(alpha=0.2)
                if direction in ["CALL","PUT"] and conf_label in ["ALTA","MEDIA"]:
                    print(f"[{now_utc()}] {sym} {tf} -> {direction} | {conf_label} ({conf_pct*100:.0f}%) | trend={trend}")
            except Exception as e:
                print(f"⚠️ Error {sym} {tf}: {e}")

def main():
    fig, axs = init_panel(ACTIVOS)
    print("Iniciando sistema BINARIAS IQ — activos:", ACTIVOS, "timeframes:", TIMEFRAMES)
    try:
        while True:
            update_once(ACTIVOS, axs)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("🛑 Detenido por usuario.")

if __name__ == "__main__":
    main()
