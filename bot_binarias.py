# binarias_pro_panel_talib_v5.py
# Sistema profesional para opciones binarias — versión con TA-Lib (patrones de velas)
# Requiere: pip install python-binance pandas numpy matplotlib ta TA-Lib

import os
import time
import random
import platform
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import ta, talib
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

# ---------------- Cliente Binance ----------------
usar_binance = False
client = None
try:
    client = Client(API_KEY, API_SECRET)
    usar_binance = True
    print("✅ Conectado a Binance.")
except Exception:
    usar_binance = False
    print("⚠️ Modo DEMO activo.")

# ---------------- Utilidades ----------------
def now_utc(): return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def safe_get_klines(symbol, interval, limit=200):
    if usar_binance:
        try:
            kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
            df = pd.DataFrame(kl, columns=['ts','open','high','low','close','volume','ct','qv','nt','tb','tq','i'])
            df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
            df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
            return df[['timestamp','open','high','low','close','volume']]
        except: pass
    # DEMO
    end = datetime.utcnow()
    times = [end - timedelta(minutes=i * int(interval[:-1])) for i in range(limit)][::-1]
    base = {"EURUSD":1.08,"GBPJPY":160}.get(symbol,30000+random.uniform(-2000,2000))
    noise = np.random.normal(0,0.0005 if symbol in ["EURUSD","GBPJPY"] else 0.002,size=limit).cumsum()
    close = base*(1+noise)
    high = close*(1+np.random.uniform(0.0002,0.0015,size=limit))
    low  = close*(1-np.random.uniform(0.0002,0.0015,size=limit))
    openp= close*(1+np.random.uniform(-0.0008,0.0008,size=limit))
    volume=np.random.uniform(10,1000,size=limit)
    return pd.DataFrame({"timestamp":times,"open":openp,"high":high,"low":low,"close":close,"volume":volume})

# ---------------- Indicadores ----------------
def add_indicators(df):
    df['EMA9']  = ta.trend.ema_indicator(df['close'],9)
    df['EMA21'] = ta.trend.ema_indicator(df['close'],21)
    df['EMA50'] = ta.trend.ema_indicator(df['close'],50)
    df['EMA200']= ta.trend.ema_indicator(df['close'],200)
    macd = ta.trend.MACD(df['close'])
    df['MACD'], df['MACD_SIG'] = macd.macd(), macd.macd_signal()
    df['RSI']  = ta.momentum.rsi(df['close'],14)
    df['ADX']  = ta.trend.adx(df['high'],df['low'],df['close'],14)
    df['ATR']  = ta.volatility.average_true_range(df['high'],df['low'],df['close'],14)
    return df

# ---------------- Patrones clásicos (tu lógica original) ----------------
def detectar_patrones_basico(df):
    patrones = []
    if len(df)<3: return patrones
    o,c,h,l=df['open'],df['close'],df['high'],df['low']
    body = abs(c.iloc[-1]-o.iloc[-1])
    lw = (o.iloc[-1]-l.iloc[-1]) if c.iloc[-1]>=o.iloc[-1] else (c.iloc[-1]-l.iloc[-1])
    uw = (h.iloc[-1]-c.iloc[-1]) if c.iloc[-1]>=o.iloc[-1] else (h.iloc[-1]-o.iloc[-1])
    if (lw>body*2) and (uw<body*0.5): patrones.append(("Martillo","CALL"))
    if (uw>body*2) and (lw<body*0.5): patrones.append(("Shooting Star","PUT"))
    if len(df)>=2:
        if (c.iloc[-1]>o.iloc[-1]) and (c.iloc[-2]<o.iloc[-2]) and (c.iloc[-1]>o.iloc[-2]) and (o.iloc[-1]<c.iloc[-2]):
            patrones.append(("Bullish Engulfing","CALL"))
        if (c.iloc[-1]<o.iloc[-1]) and (c.iloc[-2]>o.iloc[-2]) and (c.iloc[-1]<o.iloc[-2]) and (o.iloc[-1]>c.iloc[-2]):
            patrones.append(("Bearish Engulfing","PUT"))
    return patrones

# ---------------- Patrones TA-Lib ----------------
def detectar_patrones_talib(df):
    patrones=[]
    o,h,l,c=df['open'],df['high'],df['low'],df['close']
    funcs={
        "Doji":talib.CDLDOJI,
        "Engulfing":talib.CDLENGULFING,
        "Hammer":talib.CDLHAMMER,
        "Shooting Star":talib.CDLSHOOTINGSTAR,
        "Morning Star":talib.CDLMORNINGSTAR,
        "Evening Star":talib.CDLEVENINGSTAR,
        "3 White Soldiers":talib.CDL3WHITESOLDIERS,
        "3 Black Crows":talib.CDL3BLACKCROWS,
    }
    for name,f in funcs.items():
        try:
            val=int(f(o,h,l,c).iloc[-1])
            if val==100: patrones.append((name,"CALL"))
            elif val==-100: patrones.append((name,"PUT"))
        except: pass
    return patrones

# ---------------- Confirmaciones ----------------
def confirmations_score(df, direction):
    score=0; last=df.iloc[-1]
    if direction=="CALL":
        if df['EMA9'].iloc[-1]>df['EMA21'].iloc[-1]: score+=1
        if df['MACD'].iloc[-1]>df['MACD_SIG'].iloc[-1]: score+=1
        if df['RSI'].iloc[-1]<65 and df['RSI'].iloc[-1]>df['RSI'].iloc[-2]: score+=1
    if direction=="PUT":
        if df['EMA9'].iloc[-1]<df['EMA21'].iloc[-1]: score+=1
        if df['MACD'].iloc[-1]<df['MACD_SIG'].iloc[-1]: score+=1
        if df['RSI'].iloc[-1]>35 and df['RSI'].iloc[-1]<df['RSI'].iloc[-2]: score+=1
    if df['ADX'].iloc[-1]>=20: score+=1
    if df['ATR'].iloc[-1]/df['close'].iloc[-1]>0.0004: score+=1
    return score

def classify_signal(score):
    if score>=4: return "ALTA",0.9
    elif score==3: return "MEDIA",0.7
    else: return "BAJA",0.5

# ---------------- Main Update ----------------
def update_once(symbols,axs):
    for i,sym in enumerate(symbols):
        for j,tf in enumerate(TIMEFRAMES):
            try:
                df = add_indicators(safe_get_klines(sym,tf,LIMIT))
                trend = "ALCISTA" if df['EMA50'].iloc[-1]>df['EMA200'].iloc[-1] else "BAJISTA"
                patrones1 = detectar_patrones_basico(df)
                patrones2 = detectar_patrones_talib(df)

                # unión de patrones (sin duplicados)
                allp = {p:k for p,k in patrones1+patrones2}
                score_call = confirmations_score(df,"CALL")
                score_put  = confirmations_score(df,"PUT")

                if score_call>score_put:
                    direction,score="CALL",score_call
                elif score_put>score_call:
                    direction,score="PUT",score_put
                else:
                    direction="NONE"

                label,conf=classify_signal(score)
                price=df['close'].iloc[-1]
                ax=axs[i][j]
                ax.clear(); ax.set_facecolor("#111111"); ax.tick_params(colors="white")
                ax.plot(df['timestamp'],df['close'],color="#5DA5FF",linewidth=1.2)
                ax.plot(df['timestamp'],df['EMA9'],color="#FFD700",linewidth=0.9)
                ax.plot(df['timestamp'],df['EMA21'],color="#00FFFF",linewidth=0.9)
                for p,k in allp.items():
                    color="lime" if k=="CALL" else "red"
                    ax.text(df['timestamp'].iloc[-1],df['close'].iloc[-1]*(1.001 if k=="CALL" else 0.999),p,color=color,fontsize=8)

                ax.set_title(f"{sym} {tf} | {direction} {label} ({conf*100:.0f}%) | {trend}",color="white",fontsize=9)
                ax.grid(alpha=0.2)

                if direction in ["CALL","PUT"] and label in ["ALTA","MEDIA"]:
                    pats=[p for p,_ in allp.items()]
                    print(f"[{now_utc()}] {sym} {tf} -> {direction} {label} ({conf*100:.0f}%) | Patrones={pats} | Trend={trend}")
            except Exception as e:
                print(f"⚠️ Error {sym} {tf}: {e}")

# ---------------- MAIN ----------------
def main():
    fig,axs=plt.subplots(len(ACTIVOS),len(TIMEFRAMES),figsize=(6*len(TIMEFRAMES),4*len(ACTIVOS)),squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    print("🚀 Iniciando sistema BINARIAS con TA-Lib...")
    try:
        while True:
            update_once(ACTIVOS,axs)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("🛑 Detenido por usuario.")

if __name__=="__main__":
    main()
