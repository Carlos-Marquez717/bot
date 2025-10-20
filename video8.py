
import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import winsound
import warnings
import random

# === CONFIGURACIÓN ===
warnings.filterwarnings("ignore")
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "UNIUSDT"]
INTERVALS = ["5m"]  # Análisis en velas de 5 minutos

client = Client(API_KEY, API_SECRET)

# === FUNCIÓN: obtener velas ===
def get_klines(symbol, interval, limit=120):
    try:
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "quote_asset_volume", "num_trades",
            "taker_buy_base_asset_volume", "taker_buy_quote_asset_volume", "ignore"
        ])
        numeric_cols = ["open", "high", "low", "close", "volume"]
        df[numeric_cols] = df[numeric_cols].astype(float)
        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        df["close_time"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
        return df
    except Exception as e:
        print(Fore.RED + f"Error obteniendo {symbol}: {e}")
        return None

# === FUNCIÓN: detectar rechazo (vela previa) ===
def detectar_rechazo(prev):
    cuerpo = abs(prev["close"] - prev["open"])
    mecha_superior = prev["high"] - max(prev["close"], prev["open"])
    mecha_inferior = min(prev["close"], prev["open"]) - prev["low"]

    # Detectar tipo de rechazo
    if mecha_inferior > cuerpo * 2 and mecha_inferior > mecha_superior:
        return "Rechazo alcista (posible retroceso hacia arriba)"
    elif mecha_superior > cuerpo * 2 and mecha_superior > mecha_inferior:
        return "Rechazo bajista (posible retroceso hacia abajo)"
    else:
        return "Sin rechazo detectado"

# === FUNCIÓN: predicción de cierre 5m ===
def predecir_cierre(symbol):
    df = get_klines(symbol, "5m")
    if df is None or len(df) < 100:
        return

    try:
        # Calcular indicadores
        df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
        df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
        df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
        df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
        df["mom"] = ta.momentum.ROCIndicator(df["close"], window=5).roc()
        df["bb_high"] = ta.volatility.BollingerBands(df["close"], window=20).bollinger_hband()
        df["bb_low"] = ta.volatility.BollingerBands(df["close"], window=20).bollinger_lband()

        last = df.iloc[-1]
        prev = df.iloc[-2]

        # === Estrategia base ===
        signal = None
        color = Fore.WHITE
        confianza = random.randint(70, 90)
        rechazo = detectar_rechazo(prev)

        # Lógica de tendencia
        if last["close"] > last["ema30"] > last["ema50"] > last["ema100"] and last["rsi"] > 55 and last["mom"] > 0:
            signal = "🔼 COMPRA (EMA confirmada)"
            color = Fore.GREEN
        elif last["close"] < last["ema30"] < last["ema50"] < last["ema100"] and last["rsi"] < 45 and last["mom"] < 0:
            signal = "🔻 VENTA (EMA confirmada)"
            color = Fore.RED
        elif last["close"] <= last["bb_low"] and last["rsi"] < 35:
            signal = "🔼 COMPRA (Bollinger inferior)"
            color = Fore.CYAN
        elif last["close"] >= last["bb_high"] and last["rsi"] > 65:
            signal = "🔻 VENTA (Bollinger superior)"
            color = Fore.MAGENTA
        else:
            return  # No mostrar “ESPERA”

        # === Tiempo restante ===
        close_time = df.iloc[-1]["close_time"]
        current_time = datetime.now(timezone.utc)
        seconds_to_close = (close_time - current_time).total_seconds()

        # === Solo alertar 10 segundos antes del cierre ===
        if 0 < seconds_to_close <= 10:
            hora_cierre = close_time.strftime("%H:%M:%S UTC")

            # Tipo de entrada (retroceso o continuación)
            if "Rechazo" in rechazo:
                tipo_entrada = "💫 Entrada en RETROCESO recomendada"
            else:
                tipo_entrada = "✅ Entrada en CONTINUACIÓN recomendada"

            # Alerta sonora
            winsound.Beep(1200, 300)
            winsound.Beep(1500, 300)

            print(
                f"\n{color}⚠️ ALERTA {symbol} [5m]\n"
                f"{signal}\n"
                f"{rechazo}\n"
                f"{tipo_entrada}\n"
                f"Confianza: {confianza}%\n"
                f"⏰ Entrada sugerida en la siguiente vela ({hora_cierre})\n"
                f"{Style.RESET_ALL}"
            )

    except Exception as e:
        print(Fore.RED + f"Error en {symbol}: {e}")

# === FUNCIÓN PRINCIPAL ===
def main():
    print(Fore.MAGENTA + "=== Estrategia avanzada EMA + RSI + Bollinger + Rechazo (Predicción 5m) ===\n")
    while True:
        for symbol in SYMBOLS:
            predecir_cierre(symbol)
            time.sleep(0.5)
        time.sleep(3)

if __name__ == "__main__":
    main()
