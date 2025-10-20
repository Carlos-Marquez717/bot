import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import winsound
import warnings

warnings.filterwarnings("ignore")
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVALS = ["1m", "3m"]

client = Client(API_KEY, API_SECRET)

# Diccionario para evitar repetir alertas en la misma vela
ultima_alerta = {}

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

# === Estrategias ===
def estrategia_ema_rsi(df):
    df["ema30"] = ta.trend.EMAIndicator(df["close"], 30).ema_indicator()
    df["ema50"] = ta.trend.EMAIndicator(df["close"], 50).ema_indicator()
    df["ema100"] = ta.trend.EMAIndicator(df["close"], 100).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], 14).rsi()
    last, prev = df.iloc[-1], df.iloc[-2]

    # Detección de rechazo
    rechazo = ""
    if prev["close"] > prev["ema30"] and last["close"] < last["ema30"]:
        rechazo = "🔻 Rechazo bajista (posible retroceso)"
    elif prev["close"] < prev["ema30"] and last["close"] > last["ema30"]:
        rechazo = "🔼 Rechazo alcista (posible retroceso)"

    if last["close"] > last["ema30"] > last["ema50"] > last["ema100"] and last["rsi"] > 55:
        return "COMPRA (EMA confirmada)", rechazo
    elif last["close"] < last["ema30"] < last["ema50"] < last["ema100"] and last["rsi"] < 45:
        return "VENTA (EMA confirmada)", rechazo
    return None, rechazo

def estrategia_bollinger_rsi(df):
    bb = ta.volatility.BollingerBands(df["close"], 20, 2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], 14).rsi()
    last = df.iloc[-1]

    if last["close"] < last["bb_lower"] and last["rsi"] < 30:
        return "COMPRA (Bollinger inferior)"
    elif last["close"] > last["bb_upper"] and last["rsi"] > 70:
        return "VENTA (Bollinger superior)"
    return None

def estrategia_macd_rsi(df):
    macd = ta.trend.MACD(df["close"])
    df["macd"], df["signal"] = macd.macd(), macd.macd_signal()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], 14).rsi()
    last, prev = df.iloc[-1], df.iloc[-2]

    if prev["macd"] < prev["signal"] and last["macd"] > last["signal"] and last["rsi"] > 50:
        return "COMPRA (MACD/RSI cruce alcista)"
    elif prev["macd"] > prev["signal"] and last["macd"] < last["signal"] and last["rsi"] < 50:
        return "VENTA (MACD/RSI cruce bajista)"
    return None

# === Análisis combinado ===
def analizar(symbol, interval):
    df = get_klines(symbol, interval)
    if df is None or len(df) < 100:
        return

    last_close_time = df.iloc[-1]["close_time"]

    # Evitar duplicar alertas
    if ultima_alerta.get(symbol) == last_close_time:
        return

    try:
        e1, rechazo = estrategia_ema_rsi(df)
        e2 = estrategia_bollinger_rsi(df)
        e3 = estrategia_macd_rsi(df)

        señales = [e for e in [e1, e2, e3] if e]
        if len(señales) >= 1:
            # Alerta con sonido
            winsound.Beep(1000, 200)
            winsound.Beep(1300, 200)
            winsound.Beep(1600, 200)

            hora_actual = datetime.now().strftime('%H:%M:%S')
            print(
                f"\n{Fore.CYAN}⚠️ ALERTA {symbol} [{interval}] {Style.RESET_ALL}\n"
                f"{Fore.GREEN if 'COMPRA' in señales[0] else Fore.RED}{señales[0]}\n"
                f"{Fore.YELLOW}{rechazo if rechazo else 'Sin rechazo detectado'}{Style.RESET_ALL}\n"
                f"⏰ Entrada sugerida en la vela siguiente ({hora_actual} UTC)\n"
            )

            # Registrar última alerta
            ultima_alerta[symbol] = last_close_time

    except Exception as e:
        print(Fore.RED + f"Error analizando {symbol} ({interval}): {e}")

# === Loop principal ===
def main():
    print(Fore.MAGENTA + "=== Estrategias EMA + Bollinger + MACD/RSI con Rechazo ===\n")
    while True:
        for symbol in SYMBOLS:
            for interval in INTERVALS:
                analizar(symbol, interval)
                time.sleep(0.5)
        time.sleep(5)

if __name__ == "__main__":
    main()
