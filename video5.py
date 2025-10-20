import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import warnings

warnings.filterwarnings("ignore")
init(autoreset=True)

# === CONFIGURACIÓN ===
# === CLAVES DE API BINANCE ===
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "UNIUSDT"]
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
        df[["open", "high", "low", "close", "volume"]] = df[["open", "high", "low", "close", "volume"]].astype(float)
        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        df["close_time"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
        return df
    except Exception as e:
        print(Fore.RED + f"Error obteniendo {symbol}: {e}")
        return None

# === FUNCIÓN: Estrategia EMA30/50/100 + RSI ===
def estrategia_ema_rsi(df):
    df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
    df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
    df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
    last = df.iloc[-1]
    if last["close"] > last["ema30"] > last["ema50"] > last["ema100"] and last["rsi"] > 55:
        return "🔼 COMPRA (EMA TOQUE)", Fore.GREEN
    elif last["close"] < last["ema30"] < last["ema50"] < last["ema100"] and last["rsi"] < 45:
        return "🔻 VENTA (EMA TOQUE)", Fore.RED
    return "ESPERA", Fore.YELLOW

# === FUNCIÓN: Estrategia Bollinger + RSI ===
def estrategia_bollinger_rsi(df):
    bb = ta.volatility.BollingerBands(df["close"], window=20, window_dev=2)
    df["bb_high"] = bb.bollinger_hband()
    df["bb_low"] = bb.bollinger_lband()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()

    last = df.iloc[-1]
    prev = df.iloc[-2]

    # Señales de reversión
    if prev["close"] < prev["bb_low"] and last["close"] > last["bb_low"] and last["rsi"] < 35:
        return "🔼 COMPRA (Reversión BB/RSI)", Fore.GREEN
    elif prev["close"] > prev["bb_high"] and last["close"] < last["bb_high"] and last["rsi"] > 65:
        return "🔻 VENTA (Reversión BB/RSI)", Fore.RED
    return "ESPERA", Fore.YELLOW

# === FUNCIÓN PRINCIPAL ===
def analizar(symbol, interval):
    df = get_klines(symbol, interval)
    if df is None or len(df) < 100:
        return

    # Estrategia 1
    signal1, color1 = estrategia_ema_rsi(df)
    # Estrategia 2
    signal2, color2 = estrategia_bollinger_rsi(df)

    print(f"{color1}{symbol} [{interval}] → {signal1}{Style.RESET_ALL}")
    print(f"{color2}{symbol} [{interval}] → {signal2}{Style.RESET_ALL}")
    print(f"{Fore.LIGHTBLACK_EX}Hora: {datetime.now().strftime('%H:%M:%S')}\n")

# === LOOP PRINCIPAL ===
def main():
    print(Fore.MAGENTA + "=== Estrategias: EMA/RSI + Bollinger/RSI ===\n")
    while True:
        for symbol in SYMBOLS:
            for interval in INTERVALS:
                analizar(symbol, interval)
                time.sleep(1)
        print(Fore.LIGHTBLACK_EX + "-" * 40)
        time.sleep(5)

if __name__ == "__main__":
    main()
