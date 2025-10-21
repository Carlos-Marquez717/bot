# binarias_pro_panel_v2.py
# Multiactivo (BTC, ETH, SOL, EURUSD demo, GBPJPY demo)
# Temporalidades: 3m y 5m
# Requisitos: pip install python-binance pandas numpy matplotlib ta

import os, time, random
from datetime import datetime, timedelta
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

# ---------------- Cliente Binance ----------------
usar_binance = False
client = None
try:
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
        print("Conectado a Binance.")
except Exception:
    usar_binance = False
    print("Modo DEMO activado.")

# ---------------- utilidades ----------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def safe_get_klines(symbol, interval, limit=LIMIT):
    if usar_binance:
        try:
            kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
            df = pd.DataFrame(kl, columns=['ts','open','high','low','close','volume','ct','qav','nt','tb','tq','ignore'])
            df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
            df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
            return df[['timestamp','open','high','low','close','volume']]
        except Exception:
            pass
    # Demo
    end = datetime.utcnow()
    minutes = int(interval[:-1])
    times = [end - timedelta(minutes=i*minutes) for i in range(limit)][::-1]
    base = {"EURUSD":1.08, "GBPJPY":160.0}.get(symbol, 30000+random.uniform(-2000,2000))
    noise = np.random.normal(0, 0.002 if symbol not in ["EURUSD","GBPJPY"] else 0.0005, size=limit).cumsum()
    close = base * (1 + noise)
    high = close*(1+np.random.uniform(0.0002,0.0015,size=limit))
    low = close*(1-np.random.uniform(0.0002,0.0015,size=limit))
    openp = close*(1+np.random.uniform(-0.0008,0.0008,size=limit))
    volume = np.random.uniform(10,1000,size=limit)
    return pd.DataFrame({'timestamp':times,'open':openp,'high':high,'low':low,'close':close,'volume':volume})

# ---------------- indicadores ----------------
def add_indicators(df):
    df = df.copy()
    df['EMA9'] = ta.trend.ema_indicator(df['close'],9)
    df['EMA21'] = ta.trend.ema_indicator(df['close'],21)
    df['EMA50'] = ta.trend.ema_indicator(df['close'],50)
    df['EMA200'] = ta.trend.ema_indicator(df['close'],200)
    df['RSI'] = ta.momentum.rsi(df['close'],14)
    macd = ta.trend.MACD(df['close'])
    df['MACD'] = macd.macd()
    df['MACD_SIG'] = macd.macd_signal()
    df['ADX'] = ta.trend.adx(df['high'],df['low'],df['close'],14)
    df['ATR'] = ta.volatility.average_true_range(df['high'],df['low'],df['close'],14)
    bb = ta.volatility.BollingerBands(df['close'],20,2)
    df['BB_H'] = bb.bollinger_hband()
    df['BB_L'] = bb.bollinger_lband()
    return df

# ---------------- patrones ----------------
def detectar_patrones(df):
    patrones = []
    if len(df)<3: return patrones
    o,c,h,l = df['open'],df['close'],df['high'],df['low']
    body = abs(c.iloc[-1]-o.iloc[-1])
    lower_wick = (o.iloc[-1]-l.iloc[-1]) if c.iloc[-1]>=o.iloc[-1] else (c.iloc[-1]-l.iloc[-1])
    upper_wick = (h.iloc[-1]-c.iloc[-1]) if c.iloc[-1]>=o.iloc[-1] else (h.iloc[-1]-o.iloc[-1])
    if lower_wick>body*2 and upper_wick<body*0.5: patrones.append(("Martillo","CALL"))
    if upper_wick>body*2 and lower_wick<body*0.5: patrones.append(("Shooting Star","PUT"))
    if len(df)>=2:
        if (c.iloc[-1]>o.iloc[-1] and c.iloc[-2]<o.iloc[-2] and c.iloc[-1]>o.iloc[-2] and o.iloc[-1]<c.iloc[-2]):
            patrones.append(("Bullish Engulfing","CALL"))
        if (c.iloc[-1]<o.iloc[-1] and c.iloc[-2]>o.iloc[-2] and c.iloc[-1]<o.iloc[-2] and o.iloc[-1]>c.iloc[-2]):
            patrones.append(("Bearish Engulfing","PUT"))
    return patrones

# ---------------- score ----------------
def confirmations_score(df,direction):
    score=0;details=[]
    last=df.iloc[-1]
    if direction=="CALL":
        if df['EMA9'].iloc[-1]>df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2]<=df['EMA21'].iloc[-2]:
            score+=1; details.append("EMA cross up")
        if df['MACD'].iloc[-2]<df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1]>df['MACD_SIG'].iloc[-1]:
            score+=1; details.append("MACD cross")
        if df['RSI'].iloc[-1]<55 and df['RSI'].iloc[-1]>df['RSI'].iloc[-2]: score+=1;details.append("RSI up")
        if df['ADX'].iloc[-1]>=25: score+=1;details.append("ADX strong")
        if last['close']>df['BB_H'].iloc[-1]: score+=1;details.append("BB breakout up")
    else:
        if df['EMA9'].iloc[-1]<df['EMA21'].iloc[-1] and df['EMA9'].iloc[-2]>=df['EMA21'].iloc[-2]:
            score+=1; details.append("EMA cross down")
        if df['MACD'].iloc[-2]>df['MACD_SIG'].iloc[-2] and df['MACD'].iloc[-1]<df['MACD_SIG'].iloc[-1]:
            score+=1; details.append("MACD cross")
        if df['RSI'].iloc[-1]>45 and df['RSI'].iloc[-1]<df['RSI'].iloc[-2]: score+=1;details.append("RSI down")
        if df['ADX'].iloc[-1]>=25: score+=1;details.append("ADX strong")
        if last['close']<df['BB_L'].iloc[-1]: score+=1;details.append("BB breakout down")
    return score,details

def classify_signal(score):
    if score>=4: return "ALTA",0.9
    elif score==3: return "MEDIA",0.7
    else: return "BAJA",0.5

# ---------------- log ----------------
def log_signal(symbol,tf,start,end,direction,conf_label,conf_pct,score,details,patterns,trend,price):
    row={"timestamp":start,"symbol":symbol,"timeframe":tf,"start":start,"end":end,
         "direction":direction,"confidence_label":conf_label,"confidence_pct":conf_pct,
         "score":score,"details":"|".join(details),"patterns":"|".join([p for p,_ in patterns]),
         "trend":trend,"price":price}
    dfrow=pd.DataFrame([row])
    header=not os.path.exists(LOG_CSV)
    dfrow.to_csv(LOG_CSV,mode='a',header=header,index=False)

# ---------------- panel ----------------
def init_panel(symbols):
    n=len(symbols)
    fig,axs=plt.subplots(n,len(TIMEFRAMES),figsize=(6*len(TIMEFRAMES),4*n),squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    plt.subplots_adjust(hspace=0.4)
    return fig,axs

def format_ax(ax):
    ax.set_facecolor("#111111")
    ax.tick_params(colors="white")
    for spine in ax.spines.values(): spine.set_color("#333333")

# ---------------- update ----------------
def update_once(symbols,axs):
    for i,sym in enumerate(symbols):
        for j,tf in enumerate(TIMEFRAMES):
            try:
                df=safe_get_klines(sym,tf)
                df=add_indicators(df)
                trend="LATERAL" if df['ADX'].iloc[-1]<20 else ("ALCISTA" if df['EMA50'].iloc[-1]>df['EMA200'].iloc[-1] else "BAJISTA")
                patterns=detectar_patrones(df)
                score_call,det_call=confirmations_score(df,"CALL")
                score_put,det_put=confirmations_score(df,"PUT")
                if score_call>score_put: direction="CALL";score=score_call;details=det_call
                elif score_put>score_call: direction="PUT";score=score_put;details=det_put
                else: direction="NONE";score=max(score_call,score_put);details=det_call if score_call>=score_put else det_put
                conf_label,conf_pct=classify_signal(score)
                start_time=df['timestamp'].iloc[-1]
                validez=int(tf[:-1])
                end_time=start_time+pd.Timedelta(minutes=validez)
                # plot
                ax=axs[i][j]; ax.clear(); format_ax(ax)
                ax.plot(df['timestamp'],df['close'],color="#5DA5FF",linewidth=1.2,label="Close")
                ax.plot(df['timestamp'],df['EMA9'],color="#FFD700",linewidth=0.9,label="EMA9")
                ax.plot(df['timestamp'],df['EMA21'],color="#00FFFF",linewidth=0.9,label="EMA21")
                for p,k in patterns:
                    color="lime" if k=="CALL" else "red"
                    ax.scatter(df['timestamp'].iloc[-1],df['close'].iloc[-1],color=color,s=50)
                    ax.text(df['timestamp'].iloc[-1],df['close'].iloc[-1]*1.001,p,color=color,fontsize=8)
                price=df['close'].iloc[-1]
                ax.set_title(f"{sym} {tf} | {direction} {conf_label}({conf_pct*100:.0f}%) | Trend:{trend} | Valida:{start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')} | Price:{price:.4f}",color="white",fontsize=9)
                ax.grid(alpha=0.2)
                ax.legend(loc="upper left",facecolor="#222222")
                if direction in ["CALL","PUT"] and conf_label in ["ALTA","MEDIA"]:
                    log_signal(sym,tf,start_time,end_time,direction,conf_label,conf_pct,score,details,patterns,trend,price)
                    print(f"[{now_utc()}] {sym} {tf} -> {direction} | {conf_label} {conf_pct*100:.0f}% | Valida {start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')}")
            except Exception as e:
                print(f"⚠️ Error {sym} {tf}: {e}")

# ---------------- main ----------------
def main():
    fig,axs=init_panel(ACTIVOS)
    print("Iniciando sistema BINARIAS pro v2 — activos:",ACTIVOS)
    try:
        while True:
            update_once(ACTIVOS,axs)
            plt.pause(0.1)
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("Detenido por usuario.")
    except Exception as e:
        print("Error principal:",e)

if __name__=="__main__":
    main()
