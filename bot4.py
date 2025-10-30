# -*- coding: utf-8 -*-
"""
Bot de alertas por ZONAS + CANALES (CALL/PUT) con nivel de confianza
Forex con proveedor híbrido: Twelve Data (si hay API key) -> Yahoo Finance
Cripto desde Binance (público)
Compatible con Windows y Pydroid 3
"""

import os, time, warnings, platform, sys, csv
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
import requests
import ta

warnings.filterwarnings("ignore")

# =========================
# CONFIGURACIÓN
# =========================
CRYPTO_SYMBOLS = ["BTCUSDT", "ETHUSDT"]
FOREX_SYMBOLS  = ["EURUSD", "GBPJPY", "AUDUSD", "AUDJPY"]  # 🔥 nuevos activos agregados
TIMEFRAMES     = ["1m", "5m", "15m"]
HIST_LIMIT     = 300
LIVE_SLEEP     = 2
BINARY_EXPIRY_BARS = 4
LOG_TO_CSV     = True
CSV_FILE       = "alertas_zonas_canales.csv"

# Indicadores
RSI_LEN   = 14
EMA_FAST  = 9
EMA_SLOW  = 21

# Pivotes / zonas
PIVOT_LEFT  = 3
PIVOT_RIGHT = 3
ZONA_LOOKBACK = 80

# ====== PROVEEDORES Y CLAVES ======
TWELVEDATA_API_KEY = "f2ee82bf50204433b0c35df1621965ca"  # <-- Tu API Key de Twelve Data
TWELVEDATA_BASE = "https://api.twelvedata.com/time_series"
BINANCE_BASE = "https://api.binance.com/api/v3/klines"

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

def sanitize_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza columnas open/high/low/close/volume, índice UTC."""
    if df is None or df.empty:
        raise ValueError("DataFrame vacío")

    rename = {
        "Open":"open", "High":"high", "Low":"low", "Close":"close",
        "Adj Close":"close", "Volume":"volume",
        "o":"open","h":"high","l":"low","c":"close","v":"volume"
    }
    df = df.rename(columns=rename)

    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index, utc=True, errors="coerce")
    else:
        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC")
        else:
            df.index = df.index.tz_convert("UTC")

    for col in ["open","high","low","close","volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = np.nan

    df = df.dropna(subset=["open","high","low","close"]).sort_index()
    return df[["open","high","low","close","volume"]]

# =========================
# FUENTES DE DATOS
# =========================
def binance_get_klines(symbol: str, interval: str, limit: int = HIST_LIMIT) -> pd.DataFrame:
    params = {"symbol": symbol.upper(), "interval": interval, "limit": min(limit, 1000)}
    r = requests.get(BINANCE_BASE, params=params, timeout=12)
    r.raise_for_status()
    raw = r.json()
    df = pd.DataFrame(raw, columns=["t","o","h","l","c","v","ct","qav","nt","tb","tq","ig"])
    df["ct"] = pd.to_datetime(df["ct"], unit="ms", utc=True)
    df.set_index("ct", inplace=True)
    df = df.rename(columns={"o":"open","h":"high","l":"low","c":"close","v":"volume"})
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return sanitize_ohlc(df).tail(limit)

def twelvedata_fx_klines(pair: str, tf: str, limit: int = HIST_LIMIT) -> pd.DataFrame:
    """Obtiene datos Forex desde Twelve Data y maneja ausencia de volumen."""
    if not TWELVEDATA_API_KEY:
        raise RuntimeError("No Twelve Data API key")

    base, quote = pair[:3], pair[3:]
    symbol = f"{base}/{quote}"
    interval_map = {"1m":"1min","5m":"5min","15m":"15min"}
    interval = interval_map.get(tf, "1min")

    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": min(limit, 5000),
        "apikey": TWELVEDATA_API_KEY,
        "timezone": "UTC",
        "order": "ASC",
    }

    r = requests.get(TWELVEDATA_BASE, params=params, timeout=12)
    data = r.json()
    if "values" not in data:
        raise RuntimeError(f"TwelveData respuesta inválida: {data}")

    df = pd.DataFrame(data["values"])
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    df.set_index("datetime", inplace=True)

    for c in ["open","high","low","close","volume"]:
        if c not in df.columns:
            df[c] = np.nan
        df[c] = pd.to_numeric(df[c], errors="coerce")

    return sanitize_ohlc(df).tail(limit)

def yfinance_fx_klines(pair: str, tf: str, limit: int = HIST_LIMIT) -> pd.DataFrame:
    """Forex desde Yahoo Finance (respaldo si Twelve Data falla)."""
    import yfinance as yf
    yf_symbol = pair.upper() + "=X"
    interval = {"1m":"1m","5m":"5m","15m":"15m"}[tf]

    for _ in range(3):
        data = yf.download(tickers=yf_symbol, interval=interval, period="7d", progress=False)
        if not data.empty:
            try:
                return sanitize_ohlc(data).tail(limit)
            except Exception:
                pass
        time.sleep(2)
    raise RuntimeError("Yahoo Finance sin datos válidos")

def get_fx_klines(pair: str, tf: str, limit: int = HIST_LIMIT) -> pd.DataFrame:
    """Proveedor híbrido: Twelve Data -> Yahoo Finance."""
    if TWELVEDATA_API_KEY:
        try:
            return twelvedata_fx_klines(pair, tf, limit)
        except Exception as e:
            print(f"[{pair}][{tf}] TwelveData error: {e}")
    return yfinance_fx_klines(pair, tf, limit)

def get_klines(symbol: str, tf: str, limit: int = HIST_LIMIT) -> pd.DataFrame:
    if symbol.upper().endswith("USDT"):
        return binance_get_klines(symbol, tf, limit)
    else:
        return get_fx_klines(symbol, tf, limit)

# =========================
# INDICADORES Y ZONAS
# =========================
def add_indicators(df):
    df["ema_fast"] = ta.trend.EMAIndicator(df["close"], window=EMA_FAST).ema_indicator()
    df["ema_slow"] = ta.trend.EMAIndicator(df["close"], window=EMA_SLOW).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=RSI_LEN).rsi()
    return df

def detect_pivots(series, left=3, right=3):
    highs, lows = [], []
    for i in range(left, len(series)-right):
        window = series.iloc[i-left:i+right+1]
        if series.iloc[i] == window.max():
            highs.append(series.index[i])
        if series.iloc[i] == window.min():
            lows.append(series.index[i])
    return highs, lows

def zones_from_pivots(df, lookback=ZONA_LOOKBACK):
    closes = df["close"].tail(lookback)
    highs_idx, lows_idx = detect_pivots(closes)
    zone_buy = closes.loc[lows_idx].tail(3).mean() if lows_idx else None
    zone_sell = closes.loc[highs_idx].tail(3).mean() if highs_idx else None
    return zone_buy, zone_sell

def channel_break_signal(df):
    ema_up = df["ema_fast"].iloc[-2] <= df["ema_slow"].iloc[-2] and df["ema_fast"].iloc[-1] > df["ema_slow"].iloc[-1]
    ema_down = df["ema_fast"].iloc[-2] >= df["ema_slow"].iloc[-2] and df["ema_fast"].iloc[-1] < df["ema_slow"].iloc[-1]
    if ema_up: return "up"
    if ema_down: return "down"
    return None

# =========================
# SEÑALES Y ALERTAS
# =========================
def signal_confidence(df_i, zone_buy, zone_sell, direction):
    close = df_i["close"].iloc[-1]
    ema_fast = df_i["ema_fast"].iloc[-1]
    ema_slow = df_i["ema_slow"].iloc[-1]
    rsi = df_i["rsi"].iloc[-1]

    ema_sep = abs(ema_fast - ema_slow) / max(close, 1e-9)
    ema_score = np.clip(ema_sep / 0.003, 0, 1)
    slope = (df_i["ema_fast"].iloc[-1] - df_i["ema_fast"].iloc[-4]) / (3 * max(close, 1e-9)) if len(df_i) >= 4 else 0
    slope = slope if direction == "up" else -slope
    slope_score = np.clip((slope + 0.0015) / 0.003, 0, 1)

    zone_score = 0.5
    if direction == "up" and zone_buy:
        dist = abs(close - zone_buy) / close
        zone_score = np.clip(1.0 - (dist / 0.003), 0, 1)
    if direction == "down" and zone_sell:
        dist = abs(close - zone_sell) / close
        zone_score = np.clip(1.0 - (dist / 0.003), 0, 1)

    rsi_score = 1 - (abs(np.clip(rsi, 0, 100) - (55 if direction=="up" else 45)) / 55)
    rsi_score = np.clip(rsi_score, 0, 1)

    score = (0.35*ema_score + 0.25*slope_score + 0.25*zone_score + 0.15*rsi_score) * 100
    return int(round(np.clip(score, 0, 100)))

def generate_signal(df):
    df_i = add_indicators(df)
    zone_buy, zone_sell = zones_from_pivots(df_i)
    last = df_i["close"].iloc[-1]
    in_buy = zone_buy and last <= zone_buy * 1.003
    in_sell = zone_sell and last >= zone_sell * 0.997
    break_dir = channel_break_signal(df_i)

    if in_buy and break_dir == "up":
        conf = signal_confidence(df_i, zone_buy, zone_sell, "up")
        return "CALL", zone_buy, zone_sell, conf, df_i
    if in_sell and break_dir == "down":
        conf = signal_confidence(df_i, zone_buy, zone_sell, "down")
        return "PUT", zone_buy, zone_sell, conf, df_i
    return None, zone_buy, zone_sell, 0, df_i

def print_alert(symbol, tf, signal, zb, zs, conf):
    msg = f"⚡ ALERTA {symbol} [{tf}] → {'COMPRA (CALL)' if signal=='CALL' else 'VENTA (PUT)'} | confianza {conf}% | zona_compra={zb} | zona_venta={zs} | ⏰ {BINARY_EXPIRY_BARS} velas"
    print(msg)
    beep()
    if LOG_TO_CSV:
        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if f.tell() == 0:
                w.writerow(["time","symbol","timeframe","signal","conf","zona_compra","zona_venta"])
            w.writerow([fmt_now(), symbol, tf, signal, conf, zb, zs])

# =========================
# LOOP PRINCIPAL (Optimizado)
# =========================
def main():
    print(f"Iniciando ALERTAS [{', '.join(TIMEFRAMES)}] en {', '.join(CRYPTO_SYMBOLS + FOREX_SYMBOLS)} | {fmt_now()}Z")

    while True:
        for sym in CRYPTO_SYMBOLS + FOREX_SYMBOLS:
            for tf in TIMEFRAMES:
                try:
                    df = get_klines(sym, tf)
                    sig, zb, zs, conf, _dfi = generate_signal(df)
                    if sig:
                        print_alert(sym, tf, sig, zb, zs, conf)
                except Exception as e:
                    print(f"[{sym}][{tf}] Error datos: {e}")

                # Control de velocidad para evitar error 429 en Twelve Data
                if not sym.endswith("USDT"):
                    time.sleep(8)  # Forex → espera 8s
                else:
                    time.sleep(LIVE_SLEEP)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Detenido por usuario.")
        sys.exit(0)
