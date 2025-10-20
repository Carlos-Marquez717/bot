import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from binance.client import Client
import ta
import warnings
from datetime import datetime

# === CONFIGURACIÓN ===
warnings.filterwarnings("ignore")

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
client = Client(API_KEY, API_SECRET)

ACTIVOS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

# === OBTENER DATOS DE BINANCE ===
def obtener_datos(symbol, limite=100):
    klines = client.get_klines(symbol=symbol, interval=Client.KLINE_INTERVAL_1MINUTE, limit=limite)
    df = pd.DataFrame(klines, columns=[
        "time", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "trades",
        "tb_base_volume", "tb_quote_volume", "ignore"
    ])
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    return df

# === INDICADORES ===
def calcular_indicadores(df):
    df["EMA20"] = ta.trend.ema_indicator(df["close"], window=20)
    df["EMA50"] = ta.trend.ema_indicator(df["close"], window=50)
    df["RSI"] = ta.momentum.rsi(df["close"], window=14)
    df["soporte"] = df["low"].rolling(window=10).min()
    df["resistencia"] = df["high"].rolling(window=10).max()
    return df

# === ESTRATEGIA ===
def estrategia(df):
    ult = df.iloc[-1]
    if ult["close"] > ult["EMA20"] > ult["EMA50"] and ult["RSI"] < 70:
        return "📈 COMPRA"
    elif ult["close"] < ult["EMA20"] < ult["EMA50"] and ult["RSI"] > 30:
        return "📉 VENTA"
    elif ult["close"] <= ult["soporte"]:
        return "🟢 REBOTE"
    elif ult["close"] >= ult["resistencia"]:
        return "🔴 RECHAZO"
    else:
        return "⚖️ LATERAL"

# === PREDICCIÓN GRAFICADA ===
def proyectar_prediccion(df):
    # Calcular pendiente media de las últimas 5 velas
    ultimos = df["close"].tail(5).values
    x = np.arange(len(ultimos))
    coef = np.polyfit(x, ultimos, 1)  # tendencia lineal
    pendiente = coef[0]
    prediccion = ultimos[-1] + pendiente * 5  # proyección 5 minutos adelante
    return prediccion, pendiente

# === ACTUALIZACIÓN DE GRÁFICAS ===
def actualizar(i):
    for idx, symbol in enumerate(ACTIVOS):
        ax = axs[idx]
        df = obtener_datos(symbol)
        df = calcular_indicadores(df)
        senal = estrategia(df)

        # --- Calcular proyección ---
        pred_valor, pendiente = proyectar_prediccion(df)
        precio_actual = df["close"].iloc[-1]
        color_pred = "lime" if pendiente > 0 else "red"
        texto_pred = "📈 SUBIDA 5m" if pendiente > 0 else "📉 BAJADA 5m"

        ax.clear()
        ax.plot(df["close"].values, label="Precio", color="white", linewidth=1.2)
        ax.plot(df["EMA20"].values, label="EMA20", color="orange", linewidth=1)
        ax.plot(df["EMA50"].values, label="EMA50", color="cyan", linewidth=1)
        ax.fill_between(range(len(df)), df["soporte"], df["resistencia"], color="gray", alpha=0.15)

        # === LÍNEA DE PROYECCIÓN ===
        x_inicio = len(df)
        x_fin = len(df) + 5
        ax.plot([x_inicio, x_fin], [precio_actual, pred_valor],
                linestyle="--", color=color_pred, linewidth=2, label="Predicción 5m")

        # === TEXTO DE PREDICCIÓN ===
        ax.text(x_fin, pred_valor, texto_pred, color=color_pred, fontsize=9, weight="bold")

        ax.set_title(f"{symbol} | {senal} | {precio_actual:.2f} USD", color="yellow", fontsize=10)
        ax.legend(loc="upper left")
        ax.set_facecolor("black")
        ax.grid(alpha=0.25)

    fig.suptitle(f"ACTUALIZADO: {datetime.utcnow().strftime('%H:%M:%S UTC')}", color="lime", fontsize=12)

# === CONFIGURACIÓN DE FIGURA ===
fig, axs = plt.subplots(len(ACTIVOS), 1, figsize=(10, 8))
fig.patch.set_facecolor("black")
plt.subplots_adjust(hspace=0.4)

# === ANIMACIÓN EN TIEMPO REAL ===
ani = animation.FuncAnimation(fig, actualizar, interval=5000)
plt.show()
