import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from binance.client import Client
import ta
import warnings
import random
import platform
import time

# === CONFIGURACIÓN GENERAL ===
warnings.filterwarnings("ignore")
plt.ion()  # modo interactivo

# 🔑 Claves Binance (puedes dejarlas vacías para modo demo)
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

# === ACTIVOS A MONITOREAR ===
ACTIVOS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
TIMEFRAME = "1m"
LIMIT = 100
INTERVALO_ANALISIS = 30  # segundos entre actualizaciones

# === CLIENTE BINANCE ===
try:
    client = Client(API_KEY, API_SECRET)
    usar_binance = True
except Exception:
    usar_binance = False
    print("⚠️ No se pudo conectar con Binance. Se usarán datos simulados.")

# === ALERTA SONORA / VISUAL ===
def alerta_sonido(direccion, symbol, confianza, tendencia):
    print(f"🔔 ALERTA {direccion} en {symbol} | Tendencia: {tendencia} | Confianza {confianza:.1f}%")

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
        df['high'] = df['high'].astype(float)
        df['low'] = df['low'].astype(float)
        return df[['timestamp', 'open', 'high', 'low', 'close']]
    else:
        ahora = datetime.utcnow()
        tiempos = [ahora - timedelta(minutes=i) for i in range(limit)][::-1]
        base = random.uniform(1000, 70000)
        precios = [base + random.uniform(-100, 100) for _ in range(limit)]
        return pd.DataFrame({'timestamp': tiempos, 'open': precios, 'high': precios, 'low': precios, 'close': precios})

# === DETECCIÓN DE TENDENCIA ===
def detectar_tendencia(df):
    df['EMA_50'] = ta.trend.ema_indicator(df['close'], window=50)
    df['EMA_200'] = ta.trend.ema_indicator(df['close'], window=200)
    df['ADX'] = ta.trend.adx(df['high'], df['low'], df['close'], window=14)

    adx = df['ADX'].iloc[-1]
    ema50 = df['EMA_50'].iloc[-1]
    ema200 = df['EMA_200'].iloc[-1]

    if adx < 20:
        return "LATERAL"
    elif ema50 > ema200:
        return "ALCISTA"
    else:
        return "BAJISTA"

# === ESTRATEGIA + CONFIANZA ===
def estrategia_trading(df):
    df['EMA_9'] = ta.trend.ema_indicator(df['close'], window=9)
    df['EMA_21'] = ta.trend.ema_indicator(df['close'], window=21)
    df['RSI'] = ta.momentum.rsi(df['close'], window=14)
    df['ATR'] = ta.volatility.average_true_range(df['high'], df['low'], df['close'], window=14)

    ema_diff = abs(df['EMA_9'].iloc[-1] - df['EMA_21'].iloc[-1])
    ema_strength = min(1, ema_diff / (df['close'].iloc[-1] * 0.001))  # mayor separación = más confianza

    rsi = df['RSI'].iloc[-1]
    rsi_strength = 1 - abs(50 - rsi) / 50  # más lejos de 50 = más fuerte la tendencia
    rsi_strength = 1 - rsi_strength

    atr_strength = min(1, df['ATR'].iloc[-1] / (df['close'].iloc[-1] * 0.002))  # volatilidad relativa

    confianza = (0.4 * ema_strength + 0.3 * rsi_strength + 0.3 * atr_strength) * 100
    confianza = max(0, min(confianza, 100))

    if df['EMA_9'].iloc[-1] > df['EMA_21'].iloc[-1] and rsi < 70:
        return "COMPRA", confianza
    elif df['EMA_9'].iloc[-1] < df['EMA_21'].iloc[-1] and rsi > 30:
        return "VENTA", confianza
    else:
        return "ESPERAR", 0

# === PREDICCIÓN A 5 MINUTOS ===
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

# === INICIALIZAR PANEL ===
def inicializar_panel():
    fig, axs = plt.subplots(1, len(ACTIVOS), figsize=(15, 5))
    fig.suptitle("📊 Predicción 5m + Tendencia + Confianza de Señal", fontsize=14)
    return fig, axs

# === ACTUALIZAR PANEL ===
def actualizar_panel(fig, axs, datos):
    for i, symbol in enumerate(ACTIVOS):
        df, df_pred, direccion, confianza, tendencia = datos[symbol]
        axs[i].clear()
        axs[i].plot(df['timestamp'], df['close'], label='Histórico', color='blue')
        axs[i].plot(df_pred['timestamp'], df_pred['close'], '--',
                    label=f'Predicción 5m ({direccion}, {confianza:.1f}%)',
                    color='green' if direccion == "COMPRA" else 'red')
        axs[i].set_title(f"{symbol}\n{direccion} ({confianza:.1f}%)\nTendencia: {tendencia}")
        axs[i].grid(True)
        axs[i].legend()
    fig.tight_layout()
    fig.canvas.draw()
    fig.canvas.flush_events()

# === BUCLE PRINCIPAL ===
def main():
    print("🚀 Iniciando análisis múltiple con nivel de confianza y tendencia...\n")
    fig, axs = inicializar_panel()

    while True:
        datos = {}
        for symbol in ACTIVOS:
            try:
                df = obtener_datos(symbol, TIMEFRAME, LIMIT)
                direccion, confianza = estrategia_trading(df)
                tendencia = detectar_tendencia(df)
                df_pred = predecir_movimiento(df, direccion)
                datos[symbol] = (df, df_pred, direccion, confianza, tendencia)
                precio_actual = df['close'].iloc[-1]
                print(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {symbol} → {direccion} ({confianza:.1f}%) | Tendencia: {tendencia} | Precio: {precio_actual:.2f} USDT")

                if direccion in ["COMPRA", "VENTA"]:
                    alerta_sonido(direccion, symbol, confianza, tendencia)
            except Exception as e:
                print(f"⚠️ Error analizando {symbol}: {e}")

        actualizar_panel(fig, axs, datos)
        time.sleep(INTERVALO_ANALISIS)

# === EJECUCIÓN ===
if __name__ == "__main__":
    main()
