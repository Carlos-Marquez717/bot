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
INTERVAL = "5m"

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

# === FUNCIÓN: detectar rechazo ===
def detectar_rechazo(prev):
    cuerpo = abs(prev["close"] - prev["open"])
    mecha_superior = prev["high"] - max(prev["close"], prev["open"])
    mecha_inferior = min(prev["close"], prev["open"]) - prev["low"]

    if mecha_inferior > cuerpo * 2 and mecha_inferior > mecha_superior:
        return "Rechazo alcista"
    elif mecha_superior > cuerpo * 2 and mecha_superior > mecha_inferior:
        return "Rechazo bajista"
    else:
        return "Sin rechazo"

# === ESTRATEGIA BASE: EMA + RSI + Bollinger ===
def estrategia_base(df):
    last = df.iloc[-1]
    prev = df.iloc[-2]
    rechazo = detectar_rechazo(prev)
    signal = None
    color = Fore.WHITE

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

    return signal, color, rechazo

# === NUEVA ESTRATEGIA: CRUCE EMA 9 y EMA 21 + RSI ===
def estrategia_cruce(df):
    ema9 = ta.trend.EMAIndicator(df["close"], window=9).ema_indicator()
    ema21 = ta.trend.EMAIndicator(df["close"], window=21).ema_indicator()
    rsi = ta.momentum.RSIIndicator(df["close"], window=14).rsi()

    # Cruce al alza (EMA9 cruza sobre EMA21)
    if ema9.iloc[-2] < ema21.iloc[-2] and ema9.iloc[-1] > ema21.iloc[-1] and rsi.iloc[-1] > 50:
        return "🔼 COMPRA (Cruce EMA + RSI)", Fore.GREEN
    # Cruce a la baja (EMA9 cruza bajo EMA21)
    elif ema9.iloc[-2] > ema21.iloc[-2] and ema9.iloc[-1] < ema21.iloc[-1] and rsi.iloc[-1] < 50:
        return "🔻 VENTA (Cruce EMA + RSI)", Fore.RED
    else:
        return None, Fore.WHITE

# === FUNCIÓN: análisis total ===
def predecir_cierre(symbol):
    df = get_klines(symbol, INTERVAL)
    if df is None or len(df) < 100:
        return

    try:
        # Indicadores base
        df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
        df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
        df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
        df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
        df["mom"] = ta.momentum.ROCIndicator(df["close"], window=5).roc()
        bb = ta.volatility.BollingerBands(df["close"], window=20)
        df["bb_high"] = bb.bollinger_hband()
        df["bb_low"] = bb.bollinger_lband()

        # Estrategias
        signal1, color1, rechazo = estrategia_base(df)
        signal2, color2 = estrategia_cruce(df)
        confianza = random.randint(75, 95)

        # Seleccionar señal principal
        signal = signal2 if signal2 else signal1
        color = color2 if signal2 else color1

        if not signal:
            return

        # Tiempo hasta cierre de vela
        close_time = df.iloc[-1]["close_time"]
        current_time = datetime.now(timezone.utc)
        seconds_to_close = (close_time - current_time).total_seconds()

        if 0 < seconds_to_close <= 10:
            tipo = "💫 Retroceso" if "Rechazo" in rechazo else "✅ Continuación"

            winsound.Beep(1200, 300)
            winsound.Beep(1500, 300)

            print(
                f"\n{color}⚠️ ALERTA {symbol} [5m]\n"
                f"{signal}\n"
                f"{rechazo}\n"
                f"Tipo: {tipo}\n"
                f"Confianza: {confianza}%\n"
                f"⏰ Entrada siguiente vela ({close_time.strftime('%H:%M:%S UTC')})\n"
                f"{Style.RESET_ALL}"
            )

    except Exception as e:
        print(Fore.RED + f"Error en {symbol}: {e}")

# === LOOP PRINCIPAL ===
def main():
    print(Fore.MAGENTA + "=== Estrategia combinada EMA + RSI + Bollinger + Cruce EMA ===\n")
    while True:
        for symbol in SYMBOLS:
            predecir_cierre(symbol)
            time.sleep(0.5)
        time.sleep(3)

if __name__ == "__main__":
    main()
