# -*- coding: utf-8 -*-
"""
Bot de alertas por ZONAS + CANALES (CALL/PUT)
Versión final robusta con Yahoo Finance (Forex) + Binance (Cripto)
Compatible con Windows y Pydroid 3
"""

import os, time, warnings, platform, sys, csv, urllib.parse
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
import requests
import ta
import yfinance as yf

warnings.filterwarnings("ignore")

# =========================
# CONFIGURACIÓN
# =========================
CRYPTO_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
FOREX_SYMBOLS  = ["EURUSD", "GBPJPY"]
TIMEFRAMES     = ["1m", "5m", "15m"]
HIST_LIMIT     = 300
LIVE_SLEEP     = 2
BINARY_EXPIRY_BARS = 4
LOG_TO_CSV     = True
CSV_FILE       = "alertas_zonas_canales.csv"

RSI_LEN   = 14
EMA_FAST  = 9
EMA_SLOW  = 21
PIVOT_LEFT  = 3
PIVOT_RIGHT = 3
ZONA_LOOKBACK = 80

# Claves Binance (para API pública no son necesarias)
BINANCE_API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
BINANCE_API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"

# =========================
# UTILIDADES
# =========================
def beep():
    try:
        if platform.system() == "Windows":
            import winsound
            winsound.Beep(1200, 300)
        else:
            print("\a")
    except Exception:
        pass

def fmt_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

# =========================
# DESCARGA DE DATOS
# =========================
def sanitize_ohlc(df):
    if df is None or df.empty:
        raise ValueError("DataFrame vacío")
    rename = {
        "Open":"open", "High":"high", "Low":"low", "Close":"close",
        "Adj Close":"close", "Volume":"volume",
        "o":"open", "h":"high", "l":"low", "c":"close", "v":"volume"
    }
    df = df.rename(columns=rename)
    for col in ["open","high","low","close","volume"]:
        if col not in df.columns:
            continue
        col_data = df[col]
        if isinstance(col_data, pd.DataFrame):
            col_data = col_data.iloc[:,0]
        if isinstance(col_data.values, np.ndarray) and col_data.values.ndim > 1:
            col_data = np.ravel(col_data.values)
        df[col] = pd.to_numeric(col_data, errors="coerce")
    df = df.dropna(subset=["open","high","low","close"])
    if df.empty:
        raise ValueError("Sin datos OHLC válidos")
    df.index = pd.to_datetime(df.index, utc=True)
    df = df.sort_index()
    return df

def binance_get_klines(symbol, interval, limit=300):
    base = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol.upper(), "interval": interval, "limit": min(limit, 1000)}
    r = requests.get(base, params=params, timeout=10)
    r.raise_for_status()
    raw = r.json()
    df = pd.DataFrame(raw, columns=["t","o","h","l","c","v","ct","qav","nt","tb","tq","ig"])
    df["ct"] = pd.to_datetime(df["ct"], unit="ms", utc=True)
    df.set_index("ct", inplace=True)
    df = df.rename(columns={"o":"open","h":"high","l":"low","c":"close","v":"volume"})
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return sanitize_ohlc(df).tail(limit)

def yfinance_fx_klines(pair, tf, limit=300):
    """Descarga robusta de datos Forex desde Yahoo Finance."""
    symbol_map = {"EURUSD": "EURUSD=X", "GBPJPY": "GBPJPY=X"}
    yf_symbol = symbol_map.get(pair.upper(), pair + "=X")
    interval = {"1m": "1m", "5m": "5m", "15m": "15m"}[tf]

    for _ in range(3):  # hasta 3 intentos
        data = yf.download(tickers=yf_symbol, interval=interval, period="7d", progress=False)
        if data is None or data.empty:
            time.sleep(1)
            continue
        data = sanitize_ohlc(data)
        if not data.empty:
            # si Yahoo entrega columnas vacías
            if all(col in data.columns for col in ["open","high","low","close"]):
                # Evitar datos antiguos (mercado cerrado)
                last_ts = data.index[-1]
                if (datetime.now(timezone.utc) - last_ts) > timedelta(hours=30):
                    raise ValueError(f"{pair} mercado cerrado / datos antiguos")
                return data.tail(limit)
        time.sleep(1)
    raise ValueError(f"Datos inválidos para {pair}")

def get_klines(symbol, tf, limit=HIST_LIMIT):
    if symbol.endswith("USDT"):
        return binance_get_klines(symbol, tf, limit)
    else:
        return yfinance_fx_klines(symbol, tf, limit)

# =========================
# INDICADORES Y ZONAS
# =========================
def add_indicators(df):
    out = df.copy()
    out["ema_fast"] = ta.trend.EMAIndicator(out["close"], window=EMA_FAST).ema_indicator()
    out["ema_slow"] = ta.trend.EMAIndicator(out["close"], window=EMA_SLOW).ema_indicator()
    out["rsi"] = ta.momentum.RSIIndicator(out["close"], window=RSI_LEN).rsi()
    return out

def detect_pivots(series, left=3, right=3):
    highs, lows = [], []
    for i in range(left, len(series)-right):
        window = series.iloc[i-left:i+right+1]
        if series.iloc[i] == window.max(): highs.append(series.index[i])
        if series.iloc[i] == window.min(): lows.append(series.index[i])
    return highs, lows

def zones_from_pivots(df, lookback=ZONA_LOOKBACK):
    closes = df["close"].tail(lookback)
    highs, lows = detect_pivots(closes, PIVOT_LEFT, PIVOT_RIGHT)
    zone_buy  = closes.loc[lows].tail(3).mean()  if lows else None
    zone_sell = closes.loc[highs].tail(3).mean() if highs else None
    return zone_buy, zone_sell

def channel_break_signal(df):
    ema_up   = df["ema_fast"].iloc[-2] <= df["ema_slow"].iloc[-2] and df["ema_fast"].iloc[-1] > df["ema_slow"].iloc[-1]
    ema_down = df["ema_fast"].iloc[-2] >= df["ema_slow"].iloc[-2] and df["ema_fast"].iloc[-1] < df["ema_slow"].iloc[-1]
    if ema_up: return "up"
    if ema_down: return "down"
    return None

def timeframe_trend(df):
    if df["ema_fast"].iloc[-1] > df["ema_slow"].iloc[-1]: return "up"
    if df["ema_fast"].iloc[-1] < df["ema_slow"].iloc[-1]: return "down"
    return "flat"

# =========================
# SEÑALES
# =========================
def generate_signal(df):
    df = add_indicators(df)
    zone_buy, zone_sell = zones_from_pivots(df)
    last = df["close"].iloc[-1]
    in_buy  = zone_buy and last <= zone_buy * 1.003
    in_sell = zone_sell and last >= zone_sell * 0.997
    break_dir = channel_break_signal(df)
    if in_buy and break_dir == "up":
        return "CALL", zone_buy, zone_sell
    if in_sell and break_dir == "down":
        return "PUT", zone_buy, zone_sell
    return None, zone_buy, zone_sell

# =========================
# ALERTAS
# =========================
def print_alert(symbol, signal, zb, zs):
    msg = f"⚡ ALERTA {symbol}: {signal} | zona_compra={zb} | zona_venta={zs} | ⏰ {BINARY_EXPIRY_BARS} velas"
    print(msg)
    beep()
    if LOG_TO_CSV:
        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if f.tell() == 0:
                w.writerow(["time", "symbol", "signal", "zona_compra", "zona_venta"])
            w.writerow([fmt_now(), symbol, signal, zb, zs])

# =========================
# LOOP PRINCIPAL
# =========================
def main():
    print(f"Iniciando ALERTAS [{', '.join(TIMEFRAMES)}] en {', '.join(CRYPTO_SYMBOLS + FOREX_SYMBOLS)} | {fmt_now()}Z")
    while True:
        for sym in CRYPTO_SYMBOLS + FOREX_SYMBOLS:
            try:
                for tf in TIMEFRAMES:
                    df = get_klines(sym, tf)
                    sig, zb, zs = generate_signal(df)
                    if sig:
                        print_alert(f"{sym} [{tf}]", sig, zb, zs)
            except Exception as e:
                print(f"[{sym}] Error datos: {e}")
            time.sleep(LIVE_SLEEP)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Detenido por usuario.")
        sys.exit(0)
