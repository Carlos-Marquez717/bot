import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import winsound
import warnings

# === CONFIGURACIÓN ===
warnings.filterwarnings("ignore")
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVALS = ["1m", "3m"]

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

# === ESTRATEGIA 1: EMA30/50/100 + RSI ===
def estrategia_ema_rsi(df):
    df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
    df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
    df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
    last = df.iloc[-1]

    if last["close"] > last["ema30"] > last["ema50"] > last["ema100"] and last["rsi"] > 55:
        return "🔼 COMPRA (EMA confirmada)"
    elif last["close"] < last["ema30"] < last["ema50"] < last["ema100"] and last["rsi"] < 45:
        return "🔻 VENTA (EMA confirmada)"
    return None

# === ESTRATEGIA 2: Bollinger Bands + RSI ===
def estrategia_bollinger_rsi(df):
    bb = ta.volatility.BollingerBands(df["close"], window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
    last = df.iloc[-1]

    if last["close"] < last["bb_lower"] and last["rsi"] < 30:
        return "🔼 COMPRA (Bollinger/RSI ruptura inferior)"
    elif last["close"] > last["bb_upper"] and last["rsi"] > 70:
        return "🔻 VENTA (Bollinger/RSI ruptura superior)"
    return None

# === ESTRATEGIA 3: Cruce de MACD + RSI ===
def estrategia_macd_rsi(df):
    macd = ta.trend.MACD(df["close"])
    df["macd"] = macd.macd()
    df["signal"] = macd.macd_signal()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()

    last = df.iloc[-1]
    prev = df.iloc[-2]

    # Cruce alcista
    if prev["macd"] < prev["signal"] and last["macd"] > last["signal"] and last["rsi"] > 50:
        return "🔼 COMPRA (MACD/RSI cruce alcista)"
    # Cruce bajista
    elif prev["macd"] > prev["signal"] and last["macd"] < last["signal"] and last["rsi"] < 50:
        return "🔻 VENTA (MACD/RSI cruce bajista)"
    return None

# === FUNCIÓN: análisis combinado ===
def analizar(symbol, interval):
    df = get_klines(symbol, interval)
    if df is None or len(df) < 100:
        return

    try:
        signals = []
        for estrategia in [estrategia_ema_rsi, estrategia_bollinger_rsi, estrategia_macd_rsi]:
            s = estrategia(df)
            if s:
                signals.append(s)

        for signal in signals:
            winsound.Beep(1000, 200)
            winsound.Beep(1300, 200)
            winsound.Beep(1600, 200)
            print(
                f"\n{Fore.CYAN}⚠️ ALERTA: {symbol} [{interval}] → {signal}\n"
                f"{Fore.WHITE}Hora: {datetime.now().strftime('%H:%M:%S')} UTC\n"
            )

    except Exception as e:
        print(Fore.RED + f"Error analizando {symbol} ({interval}): {e}")

# === FUNCIÓN PRINCIPAL ===
def main():
    print(Fore.MAGENTA + "=== Estrategias EMA + Bollinger + MACD/RSI ===\n")
    while True:
        for symbol in SYMBOLS:
            for interval in INTERVALS:
                analizar(symbol, interval)
                time.sleep(0.5)
        time.sleep(1)

if __name__ == "__main__":
    main()
