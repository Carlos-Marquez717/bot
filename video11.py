import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta, timezone
from binance.client import Client
import ta
import warnings
import random
import os
import platform
import time

# === CONFIGURACIÓN GENERAL ===
warnings.filterwarnings("ignore")

# 🔑 Claves Binance (vacías si solo pruebas)
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

# === ACTIVOS A MONITOREAR ===
ACTIVOS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
TIMEFRAME = "1m"
LIMIT = 100
INTERVALO_ANALISIS = 60  # segundos entre análisis

# === CLIENTE BINANCE ===
try:
    client = Client(API_KEY, API_SECRET)
    usar_binance = True
except Exception:
    usar_binance = False
    print("⚠️ No se pudo conectar con Binance. Usando datos simulados.")

# === FUNCIÓN DE ALERTA SONORA ===
def alerta_sonido():
    sistema = platform.system()
    if sistema == "Windows":
        try:
            import winsound
            winsound.Beep(1000, 500)
        except:
            print("🔔 ALERTA DE TRADING")
    else:
        print("🔔 ALERTA DE TRADING")

# === OBTENER DATOS ===
def obtener_datos(symbol="BTCUSDT", interval="1m", limit=100):
    if usar_binance:
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_asset_volume', 'number_of_trades',
            'taker_buy_base', 'taker_buy_quote', 'ignore'
        ])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df['close'] = df['close'].astype(float)
        return df[['timestamp', 'close']]
    else:
        ahora = datetime.utcnow()
        tiempos = [ahora - timedelta(minutes=i) for i in range(limit)][::-1]
        base = random.uniform(1000, 70000)
        precios = [base + random.uniform(-100, 100) for _ in range(limit)]
        return pd.DataFrame({'timestamp': tiempos, 'close': precios})

# === ESTRATEGIA DE TRADING ===
def estrategia_trading(df):
    df['EMA_9'] = ta.trend.ema_indicator(df['close'], window=9)
    df['EMA_21'] = ta.trend.ema_indicator(df['close'], window=21)
    df['RSI'] = ta.momentum.rsi(df['close'], window=14)

    if df['EMA_9'].iloc[-1] > df['EMA_21'].iloc[-1] and df['RSI'].iloc[-1] < 70:
        return "COMPRA"
    elif df['EMA_9'].iloc[-1] < df['EMA_21'].iloc[-1] and df['RSI'].iloc[-1] > 30:
        return "VENTA"
    else:
        return "ESPERAR"

# === PREDICCIÓN 5 MINUTOS ===
def predecir_movimiento(df, direccion):
    ultimo_precio = df['close'].iloc[-1]
    tiempos_futuros = [df['timestamp'].iloc[-1] + timedelta(minutes=i) for i in range(1, 6)]

    if direccion == "COMPRA":
        precios_futuros = [ultimo_precio + i * random.uniform(0.05, 0.15) for i in range(1, 6)]
    elif direccion == "VENTA":
        precios_futuros = [ultimo_precio - i * random.uniform(0.05, 0.15) for i in range(1, 6)]
    else:
        precios_futuros = [ultimo_precio for _ in range(5)]

    return pd.DataFrame({'timestamp': tiempos_futuros, 'close': precios_futuros})

# === GRÁFICA AUTOMÁTICA ===
def graficar_prediccion(df, df_pred, direccion, symbol):
    plt.figure(figsize=(9, 4))
    plt.plot(df['timestamp'], df['close'], label='Histórico', color='blue')
    plt.plot(df_pred['timestamp'], df_pred['close'], '--',
             label='Predicción 5m',
             color='green' if direccion == "COMPRA" else 'red')
    plt.title(f"{symbol} | Predicción 5 minutos ({direccion})")
    plt.xlabel("Tiempo (UTC)")
    plt.ylabel("Precio (USDT)")
    plt.legend()
    plt.grid(True)
    plt.tight_layout()
    plt.pause(2)  # muestra la gráfica 2 segundos sin bloquear
    plt.close()

# === BUCLE PRINCIPAL ===
def main():
    print("🚀 Iniciando análisis de múltiples activos con predicción a 5 minutos...\n")
    plt.ion()  # modo interactivo ON (no bloquea)
    while True:
        for symbol in ACTIVOS:
            try:
                df = obtener_datos(symbol, TIMEFRAME, LIMIT)
                direccion = estrategia_trading(df)
                precio_actual = df['close'].iloc[-1]

                print(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {symbol} → {direccion} | Precio: {precio_actual:.2f} USDT")

                if direccion in ["COMPRA", "VENTA"]:
                    alerta_sonido()
                    df_pred = predecir_movimiento(df, direccion)
                    graficar_prediccion(df, df_pred, direccion, symbol)
            except Exception as e:
                print(f"⚠️ Error analizando {symbol}: {e}")

        print("\n⏳ Esperando próximo análisis...\n")
        time.sleep(INTERVALO_ANALISIS)

# === EJECUCIÓN ===
if __name__ == "__main__":
    main()
