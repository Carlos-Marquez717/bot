import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from binance.client import Client
import ta
import warnings
import random
import os
import platform
import time

# === CONFIGURACIÓN GENERAL ===
warnings.filterwarnings("ignore")
plt.ion()  # modo interactivo para gráficas en tiempo real

# 🔑 Claves Binance (vacías si solo pruebas)
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

# === ACTIVOS A MONITOREAR ===
ACTIVOS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
TIMEFRAME = "1m"
LIMIT = 100
INTERVALO_ANALISIS = 30  # segundos entre análisis

# === CLIENTE BINANCE ===
try:
    client = Client(API_KEY, API_SECRET)
    usar_binance = True
except Exception:
    usar_binance = False
    print("⚠️ No se pudo conectar con Binance. Usando datos simulados.")

# === ALERTA SONORA ===
def alerta_sonido():
    print("🔔 ALERTA DE TRADING 🔔")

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

# === ESTRATEGIA ===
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

# === CONFIGURAR GRÁFICAS ===
def inicializar_graficas():
    figuras = {}
    for symbol in ACTIVOS:
        fig, ax = plt.subplots()
        fig.canvas.manager.set_window_title(f"Predicción {symbol}")
        figuras[symbol] = (fig, ax)
    return figuras

# === ACTUALIZAR GRÁFICA ===
def actualizar_grafica(fig, ax, df, df_pred, direccion, symbol):
    ax.clear()
    ax.plot(df['timestamp'], df['close'], label='Histórico', color='blue')
    ax.plot(df_pred['timestamp'], df_pred['close'], '--',
            label='Predicción 5m',
            color='green' if direccion == "COMPRA" else 'red')
    ax.set_title(f"{symbol} | Predicción 5m ({direccion})")
    ax.set_xlabel("Tiempo (UTC)")
    ax.set_ylabel("Precio (USDT)")
    ax.legend()
    ax.grid(True)
    fig.tight_layout()
    fig.canvas.draw()
    fig.canvas.flush_events()

# === BUCLE PRINCIPAL ===
def main():
    print("🚀 Iniciando análisis de múltiples activos con gráficas en tiempo real...\n")
    figuras = inicializar_graficas()

    while True:
        for symbol in ACTIVOS:
            try:
                df = obtener_datos(symbol, TIMEFRAME, LIMIT)
                direccion = estrategia_trading(df)
                precio_actual = df['close'].iloc[-1]

                print(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {symbol} → {direccion} | Precio: {precio_actual:.2f} USDT")

                df_pred = predecir_movimiento(df, direccion)
                fig, ax = figuras[symbol]
                actualizar_grafica(fig, ax, df, df_pred, direccion, symbol)

                if direccion in ["COMPRA", "VENTA"]:
                    alerta_sonido()
            except Exception as e:
                print(f"⚠️ Error analizando {symbol}: {e}")

        time.sleep(INTERVALO_ANALISIS)

# === EJECUCIÓN ===
if __name__ == "__main__":
    main()
