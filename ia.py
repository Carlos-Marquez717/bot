import os, time, random
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import ta
from binance.client import Client
import warnings

warnings.filterwarnings("ignore")
plt.ion()

# ---------------- CONFIG ----------------
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
ACTIVOS = ["BTCUSDT", "EURUSD", "ETHUSDT", "SOLUSDT", "GBPJPY"]
TIMEFRAMES = ["3m", "5m"]
LIMIT = 200
INTERVALO_ANALISIS = 20
LOG_CSV = "binary_signals_log.csv"
usar_binance = False
client = None

# ---------------- Conexión Binance ----------------
try:
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
        print("Conectado a Binance.")
    else:
        raise Exception("Sin API, modo demo")
except Exception:
    usar_binance = False
    client = None
    print("Modo DEMO activado.")

# ---------------- UTILIDADES ----------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def safe_get_klines(symbol, interval, limit=200):
    if usar_binance and symbol.endswith("USDT"):
        try:
            kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
            df = pd.DataFrame(kl, columns=[
                'ts', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_asset_volume', 'num_trades',
                'taker_base', 'taker_quote', 'ignore'
            ])
            df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
            df[['open', 'high', 'low', 'close', 'volume']] = df[['open','high','low','close','volume']].astype(float)
            return df[['timestamp','open','high','low','close','volume']]
        except:
            pass
    # Demo sintética
    end = datetime.utcnow()
    times = [end - timedelta(minutes=i * int(interval[:-1])) for i in range(limit)][::-1]
    base = {"EURUSD":1.08,"GBPJPY":160}.get(symbol, 30000+random.uniform(-2000,2000))
    noise = np.random.normal(0, 0.002, size=limit).cumsum()
    close = base*(1+noise)
    high = close*(1+np.random.uniform(0.0002,0.0015,size=limit))
    low = close*(1-np.random.uniform(0.0002,0.0015,size=limit))
    openp = close*(1+np.random.uniform(-0.0008,0.0008,size=limit))
    volume = np.random.uniform(10,1000,size=limit)
    return pd.DataFrame({'timestamp':times,'open':openp,'high':high,'low':low,'close':close,'volume':volume})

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

# ---------------- PREDICCIONES (simula IA / Ollama) ----------------
def analizar_con_ollama(df, sym, tf):
    # aquí llamas a tu modelo Ollama
    # demo: lógica simple basada en EMA y RSI
    last = df.iloc[-1]
    if last['EMA9'] > last['EMA21'] and last['RSI'] < 70:
        return "CALL"
    elif last['EMA9'] < last['EMA21'] and last['RSI'] > 30:
        return "PUT"
    else:
        return "NONE"

# ---------------- PLOTTING ----------------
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

def update_once(symbols, axs, executor):
    futures = []
    for i, sym in enumerate(symbols):
        for j, tf in enumerate(TIMEFRAMES):
            df = safe_get_klines(sym, tf, LIMIT)
            df = add_indicators(df)
            future = executor.submit(analizar_con_ollama, df, sym, tf)
            futures.append((i, j, df, future))

    for i, j, df, future in futures:
        signal = future.result()
        trend = "ALCISTA" if df['EMA50'].iloc[-1] > df['EMA200'].iloc[-1] else "BAJISTA"
        ax = axs[i][j]
        ax.clear()
        format_ax(ax)
        ax.plot(df['timestamp'], df['close'], color="#5DA5FF", linewidth=1.2, label="Close")
        ax.plot(df['timestamp'], df['EMA9'], color="#FFD700", linewidth=0.9, label="EMA9")
        ax.plot(df['timestamp'], df['EMA21'], color="#00FFFF", linewidth=0.9, label="EMA21")
        ax.set_title(f"{symbols[i]} {TIMEFRAMES[j]} | Signal: {signal} | Trend:{trend}", color="white")
        ax.grid(alpha=0.2)
        ax.legend(loc="upper left", facecolor="#222222")

# ---------------- MAIN ----------------
def main():
    fig, axs = init_panel(ACTIVOS)
    executor = ThreadPoolExecutor(max_workers=5)
    print("Sistema BINARIAS pro — activos:", ACTIVOS, "timeframes:", TIMEFRAMES)
    try:
        while True:
            update_once(ACTIVOS, axs, executor)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("Detenido por usuario.")

if __name__ == "__main__":
    main()
