import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import winsound  # Para alerta sonora (solo Windows)
import warnings

# === CONFIGURACIÓN ===
warnings.filterwarnings("ignore")
init(autoreset=True)

API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "UNIUSDT"]
INTERVALS = ["1m", "3m", "5m"]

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

# === FUNCIÓN: análisis EMA30/50/100 + RSI ===
def analizar(symbol, interval):
    df = get_klines(symbol, interval)
    if df is None or len(df) < 100:
        return

    try:
        df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
        df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
        df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
        df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()

        last = df.iloc[-1]

        # Condiciones de entrada
        signal = "ESPERA"
        color = Fore.YELLOW

        if last["close"] > last["ema30"] > last["ema50"] > last["ema100"] and last["rsi"] > 55:
            signal = "🔼 COMPRA (EMA30 toque confirmado)"
            color = Fore.GREEN
        elif last["close"] < last["ema30"] < last["ema50"] < last["ema100"] and last["rsi"] < 45:
            signal = "🔻 VENTA (EMA30 toque confirmado)"
            color = Fore.RED

        # Tiempo restante hasta cierre
        close_time = df.iloc[-1]["close_time"]
        current_time = datetime.now(timezone.utc)
        seconds_to_close = (close_time - current_time).total_seconds()

        # Mostrar solo una vez por vela
        if 0 < seconds_to_close <= 1:
            if "COMPRA" in signal or "VENTA" in signal:
                winsound.Beep(1200, 300)
                winsound.Beep(1500, 300)
                print(
                    f"\n{Fore.CYAN}⚠️ ALERTA: {symbol} [{interval}] → {signal}\n"
                    f"{Fore.WHITE}Hora: {datetime.now().strftime('%H:%M:%S')} "
                    f"(Entrada en {seconds_to_close:.1f}s){Style.RESET_ALL}\n"
                )
            else:
                print(f"{Fore.LIGHTBLACK_EX}{symbol} [{interval}] → Sin entrada clara en esta vela.{Style.RESET_ALL}")

    except Exception as e:
        print(Fore.RED + f"Error analizando {symbol} ({interval}): {e}")

# === FUNCIÓN PRINCIPAL ===
def main():
    print(Fore.MAGENTA + "=== Estrategia EMA30/50/100 + RSI Confirmado ===\n")
    while True:
        for symbol in SYMBOLS:
            for interval in INTERVALS:
                analizar(symbol, interval)
                time.sleep(0.3)
        # Pequeña espera para no saturar
        time.sleep(0.3)

if __name__ == "__main__":
    main()
