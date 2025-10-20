import pandas as pd
import time
from datetime import datetime, timezone
from binance.client import Client
import ta
from colorama import Fore, Style, init
import warnings

# === CONFIGURACIÓN INICIAL ===
warnings.filterwarnings("ignore")
init(autoreset=True)

# === CLAVES DE API BINANCE ===
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

# === CONFIGURACIÓN DE ANÁLISIS ===
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVAL = "1m"  # Base para simular velas de 30 segundos

# === CONEXIÓN BINANCE ===
client = Client(API_KEY, API_SECRET)

# === OBTENER DATOS ===
def get_klines(symbol, interval, limit=50):
    try:
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "quote_asset_volume", "num_trades",
            "taker_buy_base_asset_volume", "taker_buy_quote_asset_volume", "ignore"
        ])
        df[["open", "high", "low", "close", "volume"]] = df[["open", "high", "low", "close", "volume"]].astype(float)
        df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
        return df
    except Exception as e:
        print(Fore.RED + f"Error obteniendo datos de {symbol}: {e}")
        return None

# === ESTRATEGIA EMA30/50/100 + RSI ===
def analizar(symbol):
    df = get_klines(symbol, INTERVAL)
    if df is None or len(df) < 100:
        return

    df["ema30"] = ta.trend.EMAIndicator(df["close"], window=30).ema_indicator()
    df["ema50"] = ta.trend.EMAIndicator(df["close"], window=50).ema_indicator()
    df["ema100"] = ta.trend.EMAIndicator(df["close"], window=100).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()

    last = df.iloc[-1]
    prev = df.iloc[-2]

    # Señales según el video
    signal = None
    if last["close"] > last["ema30"] and last["ema30"] > last["ema50"] and last["ema50"] > last["ema100"] and last["rsi"] < 70:
        signal = Fore.GREEN + "🟢 COMPRA (toque EMA30 confirmado)"
    elif last["close"] < last["ema30"] and last["ema30"] < last["ema50"] and last["ema50"] < last["ema100"] and last["rsi"] > 30:
        signal = Fore.RED + "🔻 VENTA (toque EMA30 confirmado)"

    if signal:
        hora_actual = datetime.now().strftime("%H:%M:%S")
        print(f"{Fore.CYAN}{symbol} → {signal} | {Fore.WHITE}Hora: {hora_actual}{Style.RESET_ALL}")

# === FUNCIÓN PRINCIPAL (vela de 30s) ===
def main():
    print(Fore.MAGENTA + "=== Estrategia EMA30/50/100 en velas de 30 segundos ===\n")
    tiempo_anterior = 0

    while True:
        ahora = int(time.time())
        segundos = ahora % 60

        # Si estamos en el segundo 29 → alerta 1 segundo antes del “cierre” de la vela 30s
        if segundos == 29 or segundos == 59:
            if ahora - tiempo_anterior >= 30:
                tiempo_anterior = ahora
                print(Fore.WHITE + f"\n=== Vela 30s detectada: {datetime.now().strftime('%H:%M:%S')} ===")
                for symbol in SYMBOLS:
                    analizar(symbol)
            time.sleep(1)  # espera justo al cierre simulado
        else:
            time.sleep(0.5)  # espera medio segundo entre chequeos

# === EJECUCIÓN ===
if __name__ == "__main__":
    main()
