import pandas as pd
import time
from datetime import datetime, timedelta
from binance.client import Client
import ta
import os
import threading
import numpy as np
from colorama import Fore, Style, init

# === CONFIGURACIÓN GENERAL ===
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
client = Client(API_KEY, API_SECRET)

symbols = ["BTCUSDT", "ETHUSDT", "UNIUSDT", "SOLUSDT"]
CSV_FILE = "historial_estrategia_ema_rsi.csv"

# === OBTENER DATOS ===
def get_data(symbol="BTCUSDT", interval="5m", limit=300):
    try:
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            "timestamp","open","high","low","close","volume",
            "close_time","qav","trades","tb_base","tb_quote","ignore"
        ])
        df[["open","high","low","close"]] = df[["open","high","low","close"]].astype(float)
        return df
    except Exception as e:
        print(Fore.RED + f"[ERROR] No se pudieron obtener datos de {symbol}: {e}")
        return pd.DataFrame()

# === INDICADORES ===
def add_indicators(df):
    if df.empty: return df
    df["EMA_30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
    df["EMA_50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
    df["EMA_100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
    df["RSI"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
    df["Momentum"] = df["close"].pct_change() * 100
    return df

# === DETECTAR TOQUES EN EMA30 ===
def detectar_toques(df, tolerancia=0.0015):
    toques = 0
    for i in range(-10, 0):
        close = df["close"].iloc[i]
        ema30 = df["EMA_30"].iloc[i]
        ema50 = df["EMA_50"].iloc[i]
        if abs(close - ema30) / ema30 <= tolerancia and (close > ema50 * 0.995):
            toques += 1
    return toques

# === CALCULAR PENDIENTE ===
def pendiente(series):
    y = np.array(series)
    x = np.arange(len(y))
    try:
        slope = np.polyfit(x, y, 1)[0]
        return slope
    except:
        return 0

# === GENERAR SEÑAL ===
def generate_signal(df):
    if df.empty: 
        return "SIN DATOS", 0, 0

    latest = df.iloc[-1]
    toques = detectar_toques(df)
    ema30, ema50, ema100 = latest["EMA_30"], latest["EMA_50"], latest["EMA_100"]
    rsi, momentum = latest["RSI"], latest["Momentum"]

    # Detectar tendencia por pendiente
    slope30 = pendiente(df["EMA_30"].tail(10))
    slope50 = pendiente(df["EMA_50"].tail(10))
    slope100 = pendiente(df["EMA_100"].tail(10))

    tendencia_alcista = ema30 > ema50 > ema100 and slope30 > 0 and slope50 > 0 and slope100 > 0
    tendencia_bajista = ema30 < ema50 < ema100 and slope30 < 0 and slope50 < 0 and slope100 < 0

    signal = "ESPERA"
    prob_compra = prob_venta = 0

    if 3 <= toques <= 5 and 40 < rsi < 60:
        if tendencia_alcista and momentum > 0:
            signal = "✅ COMPRA (toque EMA30 confirmado)"
            prob_compra = 85
        elif tendencia_bajista and momentum < 0:
            signal = "🔻 VENTA (toque EMA30 confirmado)"
            prob_venta = 85

    return signal, prob_compra, prob_venta

# === GUARDAR RESULTADOS ===
def save_signal(symbol, interval, signal, prob_compra, prob_venta):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = {
        "fecha": now,
        "symbol": symbol,
        "intervalo": interval,
        "signal": signal,
        "prob_compra": prob_compra,
        "prob_venta": prob_venta
    }
    if not os.path.isfile(CSV_FILE):
        pd.DataFrame([row]).to_csv(CSV_FILE, index=False)
    else:
        pd.DataFrame([row]).to_csv(CSV_FILE, mode="a", header=False, index=False)

# === LOOP PRINCIPAL ===
def loop_interval(interval):
    while True:
        print(f"\n=== {Fore.CYAN}Predicción {interval}{Style.RESET_ALL} === {datetime.now().strftime('%H:%M:%S')}")
        for symbol in symbols:
            try:
                df = get_data(symbol, interval)
                df = add_indicators(df)
                signal, prob_compra, prob_venta = generate_signal(df)
                color = (
                    Fore.GREEN if "COMPRA" in signal 
                    else Fore.RED if "VENTA" in signal 
                    else Fore.YELLOW
                )
                print(f"{symbol} → {color}{signal:<35}{Style.RESET_ALL} | COMPRA: {prob_compra:5.2f}% | VENTA: {prob_venta:5.2f}%")
                save_signal(symbol, interval, signal, prob_compra, prob_venta)
                time.sleep(0.5)
            except Exception as e:
                print(Fore.RED + f"Error analizando {symbol} ({interval}): {e}")
        time.sleep(60)

# === EJECUCIÓN ===
if __name__ == "__main__":
    print(Fore.MAGENTA + "=== Estrategia EMA30/50/100 + RSI Confirmado ===" + Style.RESET_ALL)
    intervals = ["1m", "5m", "15m"]
    for i in intervals:
        threading.Thread(target=loop_interval, args=(i,), daemon=True).start()

    while True:
        time.sleep(1)
