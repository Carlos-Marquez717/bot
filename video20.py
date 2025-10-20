# binarias_pro_panel.py
# Script profesional para opciones binarias — multiactivo (BTC, EURUSD demo, ETH, SOL, GBPJPY demo)
# Temporalidades: 3m y 5m
# Requisitos: pip install python-binance pandas numpy matplotlib ta
# Nota: si no tienes API, el script funcionará en modo demo para símbolos no soportados por Binance.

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
from binance.client import Client
import warnings

warnings.filterwarnings("ignore")
plt.ion()

# ---------------- CONFIG ----------------
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
ACTIVOS = ["BTCUSDT", "EURUSD", "ETHUSDT", "SOLUSDT", "GBPJPY"]
TIMEFRAMES = ["3m", "5m"]  # analizamos ambas temporalidades
LIMIT = 200  # velas a obtener por activo
INTERVALO_ANALISIS = 20  # segundos entre actualizaciones del panel (ajusta según necesidad)
LOG_CSV = "binary_signals_log.csv"

# ---------------- Cliente Binance (si aplica) ----------------
usar_binance = False
client = None
try:
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
        print("Conectado a Binance.")
    else:
        raise Exception("Sin claves - demo")
except Exception:
    usar_binance = False
    client = None
    print("Modo DEMO: algunos símbolos serán simulados.")

# ---------------- utilidades ----------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def is_symbol_on_binance(sym):
    # quick check: most crypto pairs like BTCUSDT, ETHUSDT, SOLUSDT are on Binance
    if not usar_binance: 
        return False
    try:
        info = client.get_symbol_ticker(symbol=sym)
        return True
    except Exception:
        return False

# ---------------- datos (Binance o demo para forex) ----------------
def safe_get_klines(symbol, interval, limit=200):
    """Devuelve dataframe con timestamp, open, high, low, close, volume"""
    # If symbol available on Binance and we have client -> fetch, else simulated demo.
    if usar_binance and is_symbol_on_binance(symbol):
        kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(kl, columns=[
            'ts', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_asset_volume', 'num_trades',
            'taker_base', 'taker_quote', 'ignore'
        ])
        df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
        df[['open', 'high', 'low', 'close', 'volume']] = df[['open','high','low','close','volume']].astype(float)
        return df[['timestamp','open','high','low','close','volume']]
    else:
        # Demo: generate synthetic series with small noise and occasional trend
        end = datetime.utcnow()
        times = [end - timedelta(minutes=i * int(interval[:-1])) for i in range(limit)][::-1]
        base = {
            "EURUSD": 1.08,
            "GBPJPY": 160.0
        }.get(symbol, 30000 + random.uniform(-2000, 2000))
        # create small trending series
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

# ---------------- indicadores ----------------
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

# ---------------- detección patrones ----------------
def detectar_patrones(df):
    patrones = []
    n = len(df)
    if n < 3:
        return patrones
    o = df['open']; c = df['close']; h = df['high']; l = df['low']

    # Martillo (última vela)
    body = abs(c.iloc[-1] - o.iloc[-1])
    lower_wick = (o.iloc[-1] - l.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (c.iloc[-1] - l.iloc[-1])
    upper_wick = (h.iloc[-1] - c.iloc[-1]) if c.iloc[-1] >= o.iloc[-1] else (h.iloc[-1] - o.iloc[-1])
    if (lower_wick > body * 2) and (upper_wick < body * 0.5):
        patrones.append(("Martillo", "CALL"))
    if (upper_wick > body * 2) and (lower_wick < body * 0.5):
        patrones.append(("Shooting Star", "PUT"))

    # Engulfing
    if n >= 2:
        if (c.iloc[-1] > o.iloc[-1]) and (c.iloc[-2] < o.iloc[-2]) and (c.iloc[-1] > o.iloc[-2]) and (o.iloc[-1] < c.iloc[-2]):
            patrones.append(("Bullish Engulfing", "CALL"))
        if (c.iloc[-1] < o.iloc[-1]) and (c.iloc[-2] > o.iloc[-2]) and (c.iloc[-1] < o.iloc[-2]) and (o.iloc[-1] > c.iloc[-2]):
            patrones.append(("Bearish Engulfing", "PUT"))

    # Double bottom/top simple
    if n >= 6:
        last5 = df['close'].iloc[-6:-1].values
        mid = df['close'].iloc[-3]
        if mid == np.min(last5):
            patrones.append(("Doble Suelo", "CALL"))
        if mid == np.max(last5):
            patrones.append(("Doble Techo", "PUT"))

    return patrones

# ---------------- confirmaciones ----------------
def confirmations_score(df, direction):
    """direction: 'CALL' or 'PUT'"""
    score = 0; details = []
    last = df.iloc[-1]
    # EMA short/short cross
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
        if df['RSI'].iloc[-1] < 55 and df['RSI'].iloc[-1] > df['RSI'].iloc[-2]:
            score += 1; details.append("RSI up")
    else:
        if df['RSI'].iloc[-1] > 45 and df['RSI'].iloc[-1] < df['RSI'].iloc[-2]:
            score += 1; details.append("RSI down")
    # ADX strong
    if df['ADX'].iloc[-1] >= 25:
        score += 1; details.append("ADX strong")
    # ATR relative
    atr_rel = df['ATR'].iloc[-1] / df['close'].iloc[-1]
    if atr_rel > 0.0008:
        score += 1; details.append("ATR ok")
    # Bollinger breakout
    if direction == "CALL" and last['close'] > df['BB_H'].iloc[-1]:
        score += 1; details.append("BB breakout up")
    if direction == "PUT" and last['close'] < df['BB_L'].iloc[-1]:
        score += 1; details.append("BB breakout down")
    # volume spike
    if 'volume' in df.columns:
        vol_rel = last['volume'] / (df['volume'].rolling(20).mean().iloc[-1] + 1e-9)
        if vol_rel > 1.5:
            score += 1; details.append("Volume spike")
    return score, details

def classify_signal(score):
    if score >= 4:
        return "ALTA", 0.9
    elif score == 3:
        return "MEDIA", 0.7
    else:
        return "BAJA", 0.5

# ---------------- proyectar 5m (simple) ----------------
def project_5min(df):
    y = df['close'].values[-30:]
    if len(y) < 6:
        return None, 0
    x = np.arange(len(y))
    coef = np.polyfit(x, y, 1)
    slope = coef[0]
    proj = y[-1] + slope * 5
    return proj, slope

# ---------------- registro ----------------
def log_signal(symbol, timeframe, timestamp, direction, confidence_label, confidence_pct, score, details, patterns, trend, price):
    row = {
        "timestamp": timestamp,
        "symbol": symbol,
        "timeframe": timeframe,
        "direction": direction,
        "confidence_label": confidence_label,
        "confidence_pct": confidence_pct,
        "score": score,
        "details": "|".join(details),
        "patterns": "|".join([p for p,k in patterns]),
        "trend": trend,
        "price": price
    }
    dfrow = pd.DataFrame([row])
    header = not os.path.exists(LOG_CSV)
    dfrow.to_csv(LOG_CSV, mode='a', header=header, index=False)

# ---------------- plotting panel ----------------
def init_panel(symbols):
    n = len(symbols)
    fig, axs = plt.subplots(n, len(TIMEFRAMES), figsize=(6*len(TIMEFRAMES), 4*n), squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    plt.subplots_adjust(hspace=0.4)
    return fig, axs

def format_ax(ax):
    ax.set_facecolor("#111111")
    ax.tick_params(colors="white")
    for spine in ax.spines.values():
        spine.set_color("#333333")

# ---------------- main update ----------------
def update_once(symbols, axs):
    bundle_results = {}
    for i, sym in enumerate(symbols):
        for j, tf in enumerate(TIMEFRAMES):
            try:
                df = safe_get_klines(sym, tf, limit=LIMIT)
                df = add_indicators(df)
                # trend/lateral
                trend = "LATERAL" if df['ADX'].iloc[-1] < 20 else ("ALCISTA" if df['EMA50'].iloc[-1] > df['EMA200'].iloc[-1] else "BAJISTA")
                # detect patterns
                patterns = detectar_patrones(df)
                # basic direction from strategy
                # for binaries we want CALL or PUT
                # compute confirmations per side
                score_call, details_call = confirmations_score(df, "CALL")
                score_put, details_put = confirmations_score(df, "PUT")
                # choose higher evidence side
                if score_call > score_put:
                    direction = "CALL"
                    score = score_call
                    details = details_call
                elif score_put > score_call:
                    direction = "PUT"
                    score = score_put
                    details = details_put
                else:
                    direction = "NONE"
                    score = max(score_call, score_put)
                    details = details_call if score_call >= score_put else details_put
                conf_label, conf_pct = classify_signal(score)
                proj, slope = project_5min(df)
                # plotting
                ax = axs[i][j]
                ax.clear()
                format_ax(ax)
                ax.plot(df['timestamp'], df['close'], color="#5DA5FF", linewidth=1.2, label="Close")
                ax.plot(df['timestamp'], df['EMA9'], color="#FFD700", linewidth=0.9, label="EMA9")
                ax.plot(df['timestamp'], df['EMA21'], color="#00FFFF", linewidth=0.9, label="EMA21")
                if proj is not None:
                    future_times = [df['timestamp'].iloc[-1] + timedelta(minutes=k) for k in range(1,6)]
                    y_future = np.linspace(df['close'].iloc[-1], proj, num=5)
                    ax.plot([df['timestamp'].iloc[-1]] + future_times, [df['close'].iloc[-1]] + list(y_future),
                            linestyle="--", color="#7CFC00" if slope>0 else "#FF4500", linewidth=1.6, label="Proyección 5m")
                    ax.annotate(f"{proj:.4f}", xy=(future_times[-1], y_future[-1]), color="white")
                # mark patterns
                for p, kind in patterns:
                    color = "lime" if kind == "CALL" else "red"
                    ax.scatter(df['timestamp'].iloc[-1], df['close'].iloc[-1], color=color, s=50)
                    ax.text(df['timestamp'].iloc[-1], df['close'].iloc[-1]*1.001, p, color=color, fontsize=8)
                price = df['close'].iloc[-1]
                ax.set_title(f"{sym} {tf} | {direction} {conf_label}({conf_pct*100:.0f}%) | Trend:{trend} | Price:{price:.4f}",
                             color="white", fontsize=9)
                ax.grid(alpha=0.2)
                ax.legend(loc="upper left", facecolor="#222222")
                # logging & alert
                if direction in ["CALL","PUT"] and conf_label in ["ALTA","MEDIA"]:
                    log_signal(sym, tf, now_utc(), direction, conf_label, conf_pct, score, details, patterns, trend, price)
                    print(f"[{now_utc()}] {sym} {tf} -> {direction} | {conf_label} {conf_pct*100:.0f}% | score={score} patterns={[p for p,_ in patterns]} trend={trend}")
                bundle_results[(sym,tf)] = {
                    "df": df, "direction": direction, "conf_label": conf_label,
                    "conf_pct": conf_pct, "score": score, "details": details,
                    "patterns": patterns, "trend": trend, "proj": proj
                }
            except Exception as e:
                print(f"⚠️ Error {sym} {tf}: {e}")
                bundle_results[(sym,tf)] = None
    return bundle_results

# ----------------- MAIN -----------------
def main():
    fig, axs = init_panel(ACTIVOS)
    print("Iniciando sistema BINARIAS pro — activos:", ACTIVOS, "timeframes:", TIMEFRAMES)
    try:
        while True:
            results = update_once(ACTIVOS, axs)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("Detenido por usuario.")
    except Exception as e:
        print("Error principal:", e)

if __name__ == "__main__":
    main()
