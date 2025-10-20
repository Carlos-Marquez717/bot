import pandas as pd
import time
from datetime import datetime, timedelta
from binance.client import Client
import ta
import os
import threading
import numpy as np
from colorama import Fore, Style, init

# === CONFIGURACIÓN DE COLOR Y API ===
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
client = Client(API_KEY, API_SECRET)

# === ACTIVOS Y CONFIGURACIÓN ===
symbols = ["BTCUSDT", "ETHUSDT", "UNIUSDT", "SOLUSDT"]
CSV_FILE = "historial_ema_signales.csv"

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

# === AGREGAR INDICADORES ===
def add_ema_indicators(df):
    if df.empty: return df
    df["EMA_30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
    df["EMA_50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
    df["EMA_100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
    return df

# === DETECTAR TOQUES EN EMA30 ===
def detectar_toques(df, tolerancia=0.0015):
    """Cuenta los toques del precio a la EMA30 sin romper la EMA50"""
    toques = 0
    for i in range(-10, 0):  # últimas 10 velas
        close = df["close"].iloc[i]
        ema30 = df["EMA_30"].iloc[i]
        ema50 = df["EMA_50"].iloc[i]

        if abs(close - ema30) / ema30 <= tolerancia and close > ema50:
            toques += 1
    return toques

# === GENERAR SEÑAL ===
def generate_signal(df):
    if df.empty: 
        return "SIN DATOS", 0, 0
    
    latest = df.iloc[-1]
    toques = detectar_toques(df)
    ema30, ema50, ema100 = latest["EMA_30"], latest["EMA_50"], latest["EMA_100"]

    tendencia_alcista = ema30 > ema50 > ema100
    tendencia_bajista = ema30 < ema50 < ema100

    signal = "ESPERA"
    prob_compra = prob_venta = 0

    if toques >= 3 and toques <= 5:
        if tendencia_alcista:
            signal = "COMPRA EMA30"
            prob_compra = 80
        elif tendencia_bajista:
            signal = "VENTA EMA30"
            prob_venta = 80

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

# === LOOP DE ANÁLISIS ===
def loop_interval(interval):
    while True:
        print(f"\n=== {Fore.CYAN}Predicción {interval}{Style.RESET_ALL} === {datetime.now().strftime('%H:%M:%S')}")
        for symbol in symbols:
            try:
                df = get_data(symbol, interval)
                df = add_ema_indicators(df)
                signal, prob_compra, prob_venta = generate_signal(df)
                color = (
                    Fore.GREEN if "COMPRA" in signal 
                    else Fore.RED if "VENTA" in signal 
                    else Fore.YELLOW
                )
                print(f"{symbol} → {color}{signal:<20}{Style.RESET_ALL} | COMPRA: {prob_compra:5.2f}% | VENTA: {prob_venta:5.2f}%")
                save_signal(symbol, interval, signal, prob_compra, prob_venta)
                time.sleep(0.5)
            except Exception as e:
                print(Fore.RED + f"Error analizando {symbol} ({interval}): {e}")
        time.sleep(60)

# === EJECUCIÓN ===
if __name__ == "__main__":
    print(Fore.MAGENTA + "=== Estrategia EMA30/50/100 - Toques ===" + Style.RESET_ALL)
    intervals = ["1m", "5m", "15m"]
    for i in intervals:
        threading.Thread(target=loop_interval, args=(i,), daemon=True).start()

    while True:
        time.sleep(1)
