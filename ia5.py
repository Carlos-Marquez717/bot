# binarias_pro_panel_v5.py
import os
import time
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import ta
from binance.client import Client
import warnings
import platform

warnings.filterwarnings("ignore")
plt.style.use('dark_background')

# Para alertas sonoras
if platform.system() == "Windows":
    import winsound

# ---------------- CONFIG ----------------
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
ACTIVOS = ["BTCUSDT", "EURUSD", "ETHUSDT", "SOLUSDT", "GBPJPY"]
TIMEFRAMES = ["3m", "5m"]
LIMIT = 200
INTERVALO_ANALISIS = 20
LOG_CSV = "binary_signals_log_v5.csv"

usar_binance = False
client = None
try:
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
except Exception:
    usar_binance = False

# ---------------- UTILIDADES ----------------
def now_utc():
    return datetime.utcnow()

def safe_get_klines(symbol, interval, limit=200):
    if usar_binance:
        try:
            kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
            df = pd.DataFrame(kl, columns=[
                'ts', 'open','high','low','close','volume','close_time','quote_asset_volume',
                'num_trades','taker_base','taker_quote','ignore'
            ])
            df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
            df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
            return df[['timestamp','open','high','low','close','volume']]
        except: pass
    # DEMO
    end = datetime.utcnow()
    times = [end - timedelta(minutes=i*int(interval[:-1])) for i in range(limit)][::-1]
    base = {"EURUSD":1.08,"GBPJPY":160}.get(symbol,30000)
    noise = np.random.normal(0,0.002,size=limit).cumsum()
    close = base*(1+noise)
    high = close*(1+np.random.uniform(0.0002,0.0015,size=limit))
    low = close*(1-np.random.uniform(0.0002,0.0015,size=limit))
    openp = close*(1+np.random.uniform(-0.0008,0.0008,size=limit))
    volume = np.random.uniform(10,1000,size=limit)
    return pd.DataFrame({'timestamp':times,'open':openp,'high':high,'low':low,'close':close,'volume':volume})

# ---------------- INDICADORES ----------------
def add_indicators(df):
    df['EMA9'] = ta.trend.ema_indicator(df['close'],window=9)
    df['EMA21'] = ta.trend.ema_indicator(df['close'],window=21)
    df['EMA50'] = ta.trend.ema_indicator(df['close'],window=50)
    df['EMA200'] = ta.trend.ema_indicator(df['close'],window=200)
    df['RSI'] = ta.momentum.rsi(df['close'],window=14)
    macd = ta.trend.MACD(df['close'])
    df['MACD'] = macd.macd()
    df['MACD_SIG'] = macd.macd_signal()
    df['ADX'] = ta.trend.adx(df['high'],df['low'],df['close'],window=14)
    df['ATR'] = ta.volatility.average_true_range(df['high'],df['low'],df['close'],window=14)
    bb = ta.volatility.BollingerBands(df['close'],window=20,window_dev=2)
    df['BB_H'] = bb.bollinger_hband()
    df['BB_L'] = bb.bollinger_lband()
    return df

# ---------------- SEÑAL ESTRATEGIA ----------------
def get_signal(df):
    score_call, score_put = 0,0
    if df['EMA9'].iloc[-1]>df['EMA21'].iloc[-1]: score_call+=1
    else: score_put+=1
    if df['MACD'].iloc[-1]>df['MACD_SIG'].iloc[-1]: score_call+=1
    else: score_put+=1
    signal = "CALL" if score_call>score_put else "PUT"
    confidence = "ALTA" if max(score_call,score_put)>=2 else "MEDIA"
    return signal, confidence

# ---------------- SEÑAL OLLAMA ----------------
def obtener_senal_ollama(symbol, df):
    # Aquí podrías conectar tu modelo Ollama real
    return random.choice(['CALL','PUT','NONE'])

# ---------------- LOG ----------------
def log_signal(symbol, timeframe, start_time, end_time, strategy_signal, strategy_conf, ollama_signal, price):
    row = {"start_time":start_time,"end_time":end_time,"symbol":symbol,"timeframe":timeframe,
           "strategy_signal":strategy_signal,"strategy_conf":strategy_conf,
           "ollama_signal":ollama_signal,"price":price}
    dfrow = pd.DataFrame([row])
    header = not os.path.exists(LOG_CSV)
    dfrow.to_csv(LOG_CSV, mode='a',header=header,index=False)

# ---------------- ALERTA SONORA ----------------
def alerta_sonora():
    if platform.system() == "Windows":
        winsound.Beep(1000, 500)  # frecuencia, duración
    else:
        print("\a")  # Linux / Mac

# ---------------- PLOT ----------------
fig, axs = plt.subplots(len(ACTIVOS), len(TIMEFRAMES), figsize=(6*len(TIMEFRAMES),4*len(ACTIVOS)), squeeze=False)
for ax_row in axs: 
    for ax in ax_row: 
        ax.set_facecolor("#111111"); ax.tick_params(colors="white")
        for spine in ax.spines.values(): spine.set_color("#333333")
plt.tight_layout()

def update(frame):
    for i,sym in enumerate(ACTIVOS):
        for j,tf in enumerate(TIMEFRAMES):
            ax = axs[i][j]
            df = safe_get_klines(sym,tf,LIMIT)
            df = add_indicators(df)
            price = df['close'].iloc[-1]
            strategy_signal,strategy_conf = get_signal(df)
            ollama_signal = obtener_senal_ollama(sym,df)
            start_time = now_utc()
            end_time = start_time + timedelta(minutes=int(tf[:-1]))

            # ALERTA si coinciden señales
            if strategy_signal==ollama_signal and strategy_signal!="NONE":
                alerta_sonora()
                ax.set_facecolor("#113311")  # verde oscuro si CALL/PUT coinciden
            else:
                ax.set_facecolor("#111111")

            # PLOT
            ax.clear()
            ax.plot(df['timestamp'],df['close'],color="#5DA5FF",label="Close")
            ax.plot(df['timestamp'],df['EMA9'],color="#FFD700",label="EMA9")
            ax.plot(df['timestamp'],df['EMA21'],color="#00FFFF",label="EMA21")
            ax.set_title(f"{sym} {tf} | Estr: {strategy_signal} {strategy_conf} | Ollama: {ollama_signal} | Valida:{start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')} | {price:.4f}",color="white")
            ax.legend(loc="upper left",facecolor="#222222")
            log_signal(sym,tf,start_time,end_time,strategy_signal,strategy_conf,ollama_signal,price)

ani = FuncAnimation(fig, update, interval=INTERVALO_ANALISIS*1000)
plt.show()
