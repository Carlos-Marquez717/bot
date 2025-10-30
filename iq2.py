# binarias_pro_panel_iq_auto_v4_2.py
# Sistema profesional para opciones binarias — TA-Lib + anti-duplicado + multi-activo
# pip install iqoptionapi pandas numpy ta TA-Lib

import os, time, random, platform, warnings
from datetime import datetime, timedelta
import numpy as np, pandas as pd, ta, talib
from iqoptionapi.stable_api import IQ_Option

warnings.filterwarnings("ignore")

IQ_EMAIL = "frankokmc@gmail.com"
IQ_PASSWORD = "Ve20672182"

ACTIVOS_BASE = ["EURUSD", "GBPJPY", "BTCUSD", "ETHUSD"]
TIMEFRAMES = ["1m", "3m", "5m"]
LIMIT = 200
INTERVALO_ANALISIS = 20
ULTIMAS_ALERTAS = {}  # guarda última señal por símbolo/timeframe

# ---------- Horario ----------
def mercado_abierto_utc():
    ahora = datetime.utcnow()
    dia, hora = ahora.weekday(), ahora.hour + ahora.minute/60
    if dia == 5: return False
    if dia == 6 and hora < 22: return False
    if dia == 4 and hora >= 21: return False
    return True

def activos_auto():
    if mercado_abierto_utc():
        print("💹 Mercado REAL activo.")
        return ACTIVOS_BASE
    else:
        print("🌙 Mercado cerrado — usando OTC.")
        return [f"{a}-OTC" for a in ACTIVOS_BASE]

ACTIVOS = activos_auto()

# ---------- Conexión IQ ----------
usar_iqoption, iq = False, None
try:
    iq = IQ_Option(IQ_EMAIL, IQ_PASSWORD)
    iq.connect()
    if iq.check_connect():
        usar_iqoption = True
        iq.change_balance("PRACTICE")
        print("✅ Conectado a IQ Option (práctica).")
except Exception as e:
    print("⚠️ Error de conexión, modo DEMO:", e)

# ---------- Utilidades ----------
def now_utc(): return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def safe_get_klines(symbol, interval, limit=200):
    """Obtiene velas, con reintento si falla."""
    tf_map = {"1m":60,"3m":180,"5m":300}
    if usar_iqoption:
        for _ in range(2):
            try:
                data = iq.get_candles(symbol, tf_map.get(interval,60), limit, time.time())
                df = pd.DataFrame(data)
                if not df.empty:
                    df.rename(columns={"from":"timestamp","max":"high","min":"low"}, inplace=True)
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s")
                    return df[["timestamp","open","high","low","close","volume"]]
            except: time.sleep(1)
    # --- modo DEMO ---
    end = datetime.utcnow()
    times = [end - timedelta(minutes=i*int(interval[:-1])) for i in range(limit)][::-1]
    base = {"EURUSD":1.08,"GBPJPY":160}.get(symbol.split('-')[0],30000)
    noise = np.random.normal(0,0.0006 if "USD" in symbol else 0.002,size=limit).cumsum()
    close = base*(1+noise)
    high = close*(1+np.random.uniform(0.0002,0.0015,size=limit))
    low = close*(1-np.random.uniform(0.0002,0.0015,size=limit))
    openp = close*(1+np.random.uniform(-0.0008,0.0008,size=limit))
    volume = np.random.uniform(10,1000,size=limit)
    return pd.DataFrame({"timestamp":times,"open":openp,"high":high,"low":low,"close":close,"volume":volume})

def add_indicators(df):
    df['EMA9']=ta.trend.ema_indicator(df['close'],9)
    df['EMA21']=ta.trend.ema_indicator(df['close'],21)
    df['RSI']=ta.momentum.rsi(df['close'],14)
    macd=ta.trend.MACD(df['close'])
    df['MACD'],df['MACD_SIG']=macd.macd(),macd.macd_signal()
    df['ADX']=ta.trend.adx(df['high'],df['low'],df['close'],14)
    df['ATR']=ta.volatility.average_true_range(df['high'],df['low'],df['close'],14)
    return df

def detectar_patrones(df):
    patrones=[]
    o,h,l,c=df['open'],df['high'],df['low'],df['close']
    funcs={"Hammer":talib.CDLHAMMER,"Engulfing":talib.CDLENGULFING,
           "Doji":talib.CDLDOJI,"Morning Star":talib.CDLMORNINGSTAR,
           "Evening Star":talib.CDLEVENINGSTAR}
    for name,f in funcs.items():
        try:
            val=int(f(o,h,l,c).iloc[-1])
            if val==100: patrones.append((name,"CALL"))
            elif val==-100: patrones.append((name,"PUT"))
        except: pass
    return patrones

def confirmations_score(df, direction):
    score=0
    if direction=="CALL" and df['EMA9'].iloc[-1]>df['EMA21'].iloc[-1]: score+=1
    if direction=="PUT" and df['EMA9'].iloc[-1]<df['EMA21'].iloc[-1]: score+=1
    if direction=="CALL" and df['MACD'].iloc[-1]>df['MACD_SIG'].iloc[-1]: score+=1
    if direction=="PUT" and df['MACD'].iloc[-1]<df['MACD_SIG'].iloc[-1]: score+=1
    if direction=="CALL" and df['RSI'].iloc[-1]<65 and df['RSI'].iloc[-1]>df['RSI'].iloc[-2]: score+=1
    if direction=="PUT" and df['RSI'].iloc[-1]>35 and df['RSI'].iloc[-1]<df['RSI'].iloc[-2]: score+=1
    if df['ADX'].iloc[-1]>=15: score+=1
    if df['ATR'].iloc[-1]/df['close'].iloc[-1]>0.0003: score+=1
    return score

def classify_signal(score):
    if score>=4: return "ALTA",0.9
    elif score==3: return "MEDIA",0.7
    elif score==2: return "BAJA",0.5
    else: return "MUY_BAJA",0.3

# ---------- MAIN ----------
def main():
    global ACTIVOS
    print(f"🚀 Iniciando sistema — activos: {ACTIVOS}")
    last_timestamps={}
    try:
        while True:
            # actualiza activos cada 30 min
            if int(time.time())%1800<INTERVALO_ANALISIS:
                nuevos=activos_auto()
                if nuevos!=ACTIVOS:
                    ACTIVOS=nuevos
                    print(f"🔁 Cambio detectado: {ACTIVOS}")

            for sym in ACTIVOS:
                for tf in TIMEFRAMES:
                    try:
                        df=add_indicators(safe_get_klines(sym,tf,LIMIT))
                        if df.empty: continue
                        last_time=df['timestamp'].iloc[-1]

                        # evita analizar la misma vela
                        if last_timestamps.get((sym,tf))==last_time: 
                            continue
                        last_timestamps[(sym,tf)]=last_time

                        patterns=detectar_patrones(df)
                        sc_call,sc_put=confirmations_score(df,"CALL"),confirmations_score(df,"PUT")
                        if sc_call>sc_put: direction,score="CALL",sc_call
                        elif sc_put>sc_call: direction,score="PUT",sc_put
                        else: continue

                        if not patterns and score>=3:
                            patterns=[("Sin patrón",direction)]
                        label,conf=classify_signal(score)
                        if label not in ["ALTA","MEDIA","BAJA","MUY_BAJA"]: continue

                        key=(sym,tf)
                        current_sig=f"{direction}-{label}-{score}"
                        if ULTIMAS_ALERTAS.get(key)==current_sig:
                            continue
                        ULTIMAS_ALERTAS[key]=current_sig

                        names=[p[0] for p in patterns if p[1]==direction]
                        print(f"[{now_utc()}] ⚡ {sym} {tf} -> {direction} {label} ({conf*100:.0f}%) | Patrones: {names}")
                        if platform.system()=="Windows":
                            import winsound
                            winsound.Beep(900 if direction=="CALL" else 500,400)
                    except Exception as e:
                        print(f"⚠️ Error {sym} {tf}: {e}")
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("🛑 Detenido por usuario.")

if __name__=="__main__":
    main()
