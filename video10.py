# === Script Avanzado de Trading con Predicción de Éxito y Alertas Anticipadas ===
# Requiere: pip install python-binance pandas ta colorama winsound
# Compatible con Windows (winsound). Para Linux/macOS cambiar la función de sonido.

import pandas as pd
import time
from datetime import datetime
from binance.client import Client
import ta
from colorama import Fore, Style, init
import winsound
import warnings

warnings.filterwarnings("ignore")
init(autoreset=True)

# === CONFIGURACIÓN ===
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
client = Client(API_KEY, API_SECRET)

ACTIVOS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]  # Criptos a monitorear
TIMEFRAME = '1m'
LIMIT = 100
CAPITAL_POR_OPERACION = 0.01

EMA_RAPIDA = 9
EMA_LENTA = 21
RSI_PERIOD = 14
ATR_PERIOD = 14
ATR_MIN_VOLATILIDAD = 0.5 / 100

CSV_FILE = "historial_senales.csv"

# Función de sonido
def alerta_sonido():
    winsound.Beep(1000, 500)

# Obtener datos históricos
def obtener_klines(symbol, interval, limit=100):
    klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
    df = pd.DataFrame(klines, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume',
        'close_time', 'quote_asset_volume', 'trades',
        'taker_buy_base', 'taker_buy_quote', 'ignore'
    ])
    df[['open', 'high', 'low', 'close']] = df[['open', 'high', 'low', 'close']].astype(float)
    return df

# Calcular indicadores
def agregar_indicadores(df):
    df['EMA_RAPIDA'] = ta.trend.EMAIndicator(df['close'], EMA_RAPIDA).ema_indicator()
    df['EMA_LENTA'] = ta.trend.EMAIndicator(df['close'], EMA_LENTA).ema_indicator()
    df['RSI'] = ta.momentum.RSIIndicator(df['close'], RSI_PERIOD).rsi()
    df['ATR'] = ta.volatility.AverageTrueRange(df['high'], df['low'], df['close'], ATR_PERIOD).average_true_range()
    # Indicadores de momentum adicional
    df['EMA_DIFF'] = df['EMA_RAPIDA'] - df['EMA_LENTA']
    df['RSI_NORM'] = df['RSI'] / 100
    return df

# Estimar probabilidad de éxito de la señal
def estimar_probabilidad(df):
    ultima = df.iloc[-1]
    prob = 0.5  # Base 50%
    # Más fuerza si EMA_DIFF grande
    prob += min(max(ultima['EMA_DIFF'] / ultima['close'], -0.25), 0.25)
    # Ajuste por RSI (sobrecompra/sobreventa)
    if ultima['RSI'] < 30:
        prob += 0.1
    elif ultima['RSI'] > 70:
        prob -= 0.1
    # Ajuste por ATR (volatilidad)
    prob += min(max(ultima['ATR'] / ultima['close'], 0), 0.15)
    return round(max(min(prob, 0.95), 0.05), 2)  # Limitar entre 5% y 95%

# Evaluar señales
def evaluar_senal(df):
    ultima = df.iloc[-1]
    anterior = df.iloc[-2]

    # COMPRA
    if (anterior['EMA_RAPIDA'] < anterior['EMA_LENTA'] and
        ultima['EMA_RAPIDA'] > ultima['EMA_LENTA'] and
        ultima['RSI'] < 70 and
        ultima['ATR'] > ATR_MIN_VOLATILIDAD):
        tipo = "COMPRA"
    # VENTA
    elif (anterior['EMA_RAPIDA'] > anterior['EMA_LENTA'] and
          ultima['EMA_RAPIDA'] < ultima['EMA_LENTA'] and
          ultima['RSI'] > 30 and
          ultima['ATR'] > ATR_MIN_VOLATILIDAD):
        tipo = "VENTA"
    else:
        tipo = None

    if tipo:
        prob = estimar_probabilidad(df)
        return tipo, prob
    return None, None

# Guardar señal en CSV
def guardar_senal(symbol, tipo, precio, prob):
    df_hist = pd.DataFrame([[datetime.utcnow(), symbol, tipo, precio, prob]],
                           columns=['timestamp', 'activo', 'tipo', 'precio', 'probabilidad'])
    try:
        df_hist.to_csv(CSV_FILE, mode='a', header=False, index=False)
    except FileNotFoundError:
        df_hist.to_csv(CSV_FILE, index=False)

# Loop principal
print("Iniciando monitoreo avanzado de señales...")
while True:
    for activo in ACTIVOS:
        df = obtener_klines(activo, TIMEFRAME, LIMIT)
        df = agregar_indicadores(df)
        senal, prob = evaluar_senal(df)
        if senal:
            precio = df['close'].iloc[-1]
            hora = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
            color = Fore.GREEN if senal == 'COMPRA' else Fore.RED
            print(f"{color}{hora} | {activo} → {senal} | Precio: {precio} | Probabilidad: {prob*100}%")
            alerta_sonido()
            guardar_senal(activo, senal, precio, prob)
        else:
            # Alerta anticipada: si EMA_DIFF indica posible cruce en siguiente vela
            ultima = df.iloc[-1]
            anterior = df.iloc[-2]
            diff_anterior = anterior['EMA_DIFF']
            diff_ultima = ultima['EMA_DIFF']
            if diff_anterior * diff_ultima < 0:  # Cambio de signo indica posible cruce
                print(f"{Fore.YELLOW}{datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')} | {activo} → CRUCE POSIBLE siguiente vela")
    time.sleep(60)
