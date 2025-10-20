# binari as_pro_v2.py
# Versión optimizada para binarias (3m y 5m) - señales al cierre de vela, multi-TF y mejoras SW.
# Requisitos: pip install python-binance pandas numpy matplotlib ta colorama

import os
import time
import random
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
from colorama import Fore, Style, init
import ta

# Optional - winsound only on Windows
try:
    import winsound
except Exception:
    winsound = None

# Init
warnings_imported = False
try:
    import warnings
    warnings.filterwarnings("ignore")
    warnings_imported = True
except:
    pass

init(autoreset=True)
plt.ion()

# ---------------- CONFIG ----------------
API_KEY = "XfR2NNWH5TL4v3sFl847LM57PHQl4VlRDzOaPNYYjhQ9LwHVcVhnaizORSwuN20j"
API_SECRET = "0lDJEwHWv7LyhgVj1gwZQxddwufSmz7P6pfB1cLIvtWqAVlVUb9ZmX9JKQobWiRP"
ACTIVOS = ["BTCUSDT", "EURUSD", "ETHUSDT", "SOLUSDT", "GBPJPY"]
TIMEFRAMES = ["3m", "5m"]  # analizamos ambas temporalidades
LIMIT = 240  # velas a obtener por activo (más para indicadores estables)
INTERVALO_ANALISIS = 20  # segundos entre actualizaciones del panel
LOG_CSV = "binary_signals_log.csv"
ERROR_LOG = "errors.log"

# Strategy params (tuneable)
CONFIRM_THRESHOLD = 4     # confirmaciones mínimas por timeframe
REQUIRE_SYNC = True       # requerir confirmación en ambas TF para emitir señal
ALLOW_MEDIA = False       # si True permite señales 'MEDIA' (si no, requiere ALTA)
RSI_CALL_MAX = 55         # para CALL: RSI debe estar por debajo de este y subiendo (evita sobrecompra)
RSI_PUT_MIN = 45          # para PUT: RSI debe estar por encima de este y bajando
ADX_THRESHOLD = 20        # si adx < 20 => lateral (no operar)

# Threadpool size
MAX_WORKERS = min(8, len(ACTIVOS)*len(TIMEFRAMES))

# ---------------- logging ----------------
logging.basicConfig(filename=ERROR_LOG, level=logging.INFO,
                    format='%(asctime)s %(levelname)s: %(message)s')

# ---------------- Binance client (optional) ----------------
usar_binance = False
client = None
try:
    from binance.client import Client
    if API_KEY and API_SECRET:
        client = Client(API_KEY, API_SECRET)
        usar_binance = True
        print("Conectado a Binance.")
    else:
        print("Modo DEMO (sin API).")
except Exception as e:
    logging.info(f"Binance client no cargado o sin keys: {e}")
    usar_binance = False
    client = None
    print("Modo DEMO (binance no disponible).")

# ---------------- util ----------------
def now_utc():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

def beep_alert():
    if winsound:
        try:
            winsound.Beep(1000, 300)
        except Exception:
            print("🔔")
    else:
        print("🔔")

def rotate_csv_if_large(path, max_bytes=5_000_000):
    if os.path.exists(path) and os.path.getsize(path) > max_bytes:
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        new = f"{path}.{ts}.bak"
        os.rename(path, new)
        print(f"Rotado log {path} -> {new}")

# ---------------- data fetching (parallel) ----------------
from datetime import datetime, timedelta

def is_symbol_on_binance(sym):
    if not usar_binance:
        return False
    try:
        client.get_symbol_ticker(symbol=sym)
        return True
    except Exception:
        return False

def safe_get_klines(symbol, interval, limit=240):
    """Devuelve dataframe con timestamp, open, high, low, close, volume.
       Para decisiones usamos la vela cerrada anterior: df.iloc[-2]"""
    try:
        if usar_binance and symbol.endswith("USDT") and is_symbol_on_binance(symbol):
            kl = client.get_klines(symbol=symbol, interval=interval, limit=limit)
            df = pd.DataFrame(kl, columns=['ts','open','high','low','close','volume','close_time','qav','num_trades','tb_b','tb_q','ignore'])
            df['timestamp'] = pd.to_datetime(df['ts'], unit='ms')
            df[['open','high','low','close','volume']] = df[['open','high','low','close','volume']].astype(float)
            return df[['timestamp','open','high','low','close','volume']]
        else:
            # DEMO: synthetic series tuned for FX or crypto shape
            step = int(interval[:-1])
            end = datetime.utcnow()
            times = [end - timedelta(minutes=i*step) for i in range(limit)][::-1]
            base = {
                "EURUSD": 1.08,
                "GBPJPY": 160.0
            }.get(symbol, 30000 + random.uniform(-2000,2000))
            noise_scale = 0.0003 if symbol in ["EURUSD","GBPJPY"] else 0.0015
            noise = np.random.normal(0, noise_scale, size=limit).cumsum()
            close = base * (1 + noise)
            high = close * (1 + np.random.uniform(0.0002, 0.0012, size=limit))
            low = close * (1 - np.random.uniform(0.0002, 0.0012, size=limit))
            openp = close * (1 + np.random.uniform(-0.0006, 0.0006, size=limit))
            volume = np.random.uniform(10,1000,size=limit)
            df = pd.DataFrame({'timestamp': times,'open':openp,'high':high,'low':low,'close':close,'volume':volume})
            return df
    except Exception as e:
        logging.exception(f"safe_get_klines error {symbol} {interval}: {e}")
        raise

# ---------------- indicators ----------------
def add_indicators(df):
    df = df.copy().reset_index(drop=True)
    df['EMA9'] = ta.trend.ema_indicator(df['close'], window=9)
    df['EMA21'] = ta.trend.ema_indicator(df['close'], window=21)
    df['EMA50'] = ta.trend.ema_indicator(df['close'], window=50)
    df['EMA200'] = ta.trend.ema_indicator(df['close'], window=200)
    df['RSI'] = ta.momentum.rsi(df['close'], window=14)
    macd = ta.trend.MACD(df['close'])
    df['MACD'] = macd.macd()
    df['MACD_SIG'] = macd.macd_signal()
    df['ADX'] = ta.trend.adx(df['high'], df['low'], df['close'], window=14)
    df['ATR'] = ta.volatility.average_true_range(df['high'], df['low'], df['close'], window=14)
    bb = ta.volatility.BollingerBands(df['close'], window=20, window_dev=2)
    df['BB_H'] = bb.bollinger_hband()
    df['BB_L'] = bb.bollinger_lband()
    df['VOL_SMA20'] = df['volume'].rolling(20).mean()
    return df

# ---------------- patterns ----------------
def detectar_patrones(df):
    patrones = []
    try:
        n = len(df)
        if n < 3:
            return patrones
        o, c, h, l = df['open'], df['close'], df['high'], df['low']
        # last closed candle is df.iloc[-2]
        o2, c2, h2, l2 = o.iloc[-2], c.iloc[-2], h.iloc[-2], l.iloc[-2]
        body = abs(c2 - o2) + 1e-12
        lower_wick = (o2 - l2) if c2 >= o2 else (c2 - l2)
        upper_wick = (h2 - c2) if c2 >= o2 else (h2 - o2)
        # Hammer on closed candle
        if (lower_wick > body * 2) and (upper_wick < body * 0.6):
            patrones.append(("Martillo", "CALL"))
        if (upper_wick > body * 2) and (lower_wick < body * 0.6):
            patrones.append(("Shooting Star", "PUT"))
        # Engulfing on last two closed candles
        if n >= 3:
            o1, c1 = o.iloc[-3], c.iloc[-3]
            # bullish engulfing (previous down, last up and engulfs)
            if (c2 > o2) and (c1 < o1) and (c2 > o1) and (o2 < c1):
                patrones.append(("Bullish Engulfing", "CALL"))
            if (c2 < o2) and (c1 > o1) and (c2 < o1) and (o2 > c1):
                patrones.append(("Bearish Engulfing", "PUT"))
        # double bottom/top with distance filter
        if n >= 8:
            window = df['close'].iloc[-8:-2].values
            mid = df['close'].iloc[-3]
            if np.isclose(mid, window.min(), rtol=1e-4, atol=1e-8):
                patrones.append(("Doble Suelo", "CALL"))
            if np.isclose(mid, window.max(), rtol=1e-4, atol=1e-8):
                patrones.append(("Doble Techo", "PUT"))
    except Exception as e:
        logging.exception(f"detectar_patrones error: {e}")
    return patrones

# ---------------- confirmations & confidence ----------------
def confirmations_score(df, direction):
    """Validate on closed candle (iloc[-2]) where appropriate."""
    score = 0; details = []
    try:
        # Use closed candle values (previous) to avoid intra-vela noise
        last_idx = -2
        # EMA cross detected now (we still check last two to confirm a recent cross)
        if direction == "CALL":
            if (df['EMA9'].iloc[last_idx] > df['EMA21'].iloc[last_idx]) and (df['EMA9'].iloc[last_idx-1] <= df['EMA21'].iloc[last_idx-1]):
                score += 1; details.append("EMA cross up")
        else:
            if (df['EMA9'].iloc[last_idx] < df['EMA21'].iloc[last_idx]) and (df['EMA9'].iloc[last_idx-1] >= df['EMA21'].iloc[last_idx-1]):
                score += 1; details.append("EMA cross down")
        # MACD cross on closed candle
        if direction == "CALL":
            if (df['MACD'].iloc[last_idx-1] < df['MACD_SIG'].iloc[last_idx-1]) and (df['MACD'].iloc[last_idx] > df['MACD_SIG'].iloc[last_idx]):
                score += 1; details.append("MACD cross up")
        else:
            if (df['MACD'].iloc[last_idx-1] > df['MACD_SIG'].iloc[last_idx-1]) and (df['MACD'].iloc[last_idx] < df['MACD_SIG'].iloc[last_idx]):
                score += 1; details.append("MACD cross down")
        # RSI momentum & thresholds (stricter)
        rsi_now = df['RSI'].iloc[last_idx]
        rsi_prev = df['RSI'].iloc[last_idx-1]
        if direction == "CALL":
            if (rsi_now < RSI_CALL_MAX) and (rsi_now > rsi_prev):
                score += 1; details.append("RSI rising ok")
        else:
            if (rsi_now > RSI_PUT_MIN) and (rsi_now < rsi_prev):
                score += 1; details.append("RSI falling ok")
        # ADX should indicate trend strength (use closed)
        if df['ADX'].iloc[last_idx] >= ADX_THRESHOLD:
            score += 1; details.append("ADX strong")
        # ATR relative (volatility)
        atr_rel = df['ATR'].iloc[last_idx] / (df['close'].iloc[last_idx] + 1e-9)
        if atr_rel > 0.0007:
            score += 1; details.append("ATR ok")
        # Bollinger breakout on closed candle
        close_last = df['close'].iloc[last_idx]
        if direction == "CALL" and close_last > df['BB_H'].iloc[last_idx]:
            score += 1; details.append("BB breakout up")
        if direction == "PUT" and close_last < df['BB_L'].iloc[last_idx]:
            score += 1; details.append("BB breakout down")
        # Volume spike relative to 20 SMA
        if 'VOL_SMA20' in df.columns and not df['VOL_SMA20'].isna().all():
            vol_rel = df['volume'].iloc[last_idx] / (df['VOL_SMA20'].iloc[last_idx] + 1e-9)
            if vol_rel > 1.5:
                score += 1; details.append("Volume spike")
    except Exception as e:
        logging.exception(f"confirmations_score error: {e}")
    return score, details

def compute_confidence_pct(score, max_score=8):
    return min(100.0, (score / (max_score or 1)) * 100.0)

def classify_label(conf_pct):
    if conf_pct >= 66:
        return "ALTA"
    elif conf_pct >= 40:
        return "MEDIA"
    else:
        return "BAJA"

# ---------------- projection (EMA slope) ----------------
def project_5min_v2(df):
    try:
        # slope of EMA21 over last 6 closed candles
        if len(df) < 12:
            return None, 0
        slope = (df['EMA21'].iloc[-2] - df['EMA21'].iloc[-7]) / 5.0
        proj = float(df['close'].iloc[-2] + slope * 5)
        return proj, slope
    except Exception as e:
        logging.exception(f"project_5min_v2 error: {e}")
        return None, 0

# ---------------- logging signals ----------------
def log_signal(symbol, timeframe, timestamp, direction, conf_label, conf_pct, score, details, patterns, trend, price):
    rotate_csv_if_large(LOG_CSV, max_bytes=5_000_000)
    row = {
        "timestamp": timestamp,
        "symbol": symbol,
        "timeframe": timeframe,
        "direction": direction,
        "confidence_label": conf_label,
        "confidence_pct": round(conf_pct,1),
        "score": score,
        "details": "|".join(details),
        "patterns": "|".join([p for p,k in patterns]),
        "trend": trend,
        "price": price
    }
    try:
        dfrow = pd.DataFrame([row])
        header = not os.path.exists(LOG_CSV)
        dfrow.to_csv(LOG_CSV, mode='a', header=header, index=False)
    except Exception as e:
        logging.exception(f"log_signal error: {e}")

# ---------------- plotting candles & arrows ----------------
def plot_candles(ax, df, width=0.0009):
    df2 = df.copy()
    df2['date_num'] = mdates.date2num(df2['timestamp'])
    for idx, row in df2.iterrows():
        t = row['date_num']
        o, h, l, c = row['open'], row['high'], row['low'], row['close']
        color = "#4caf50" if c >= o else "#f44336"
        # wick
        ax.plot([t, t], [l, h], color=color, linewidth=0.6)
        # body rect
        lower = min(o,c)
        height = abs(c-o)
        if height == 0:
            height = df['close'].mean()*0.00002
        rect = Rectangle((t-width/2, lower), width, height, color=color, alpha=0.87)
        ax.add_patch(rect)
    ax.xaxis_date()
    ax.autoscale_view()

def annotate_arrow(ax, timestamp, price, direction):
    try:
        x = mdates.date2num(timestamp)
        if direction == "CALL":
            ax.annotate("▲", xy=(x, price), xytext=(0,8), textcoords="offset points",
                        ha="center", va="bottom", color="lime", fontsize=16, weight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="black", ec="none", alpha=0.6))
        else:
            ax.annotate("▼", xy=(x, price), xytext=(0,-10), textcoords="offset points",
                        ha="center", va="top", color="red", fontsize=16, weight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="black", ec="none", alpha=0.6))
    except Exception as e:
        logging.exception(f"annotate_arrow error: {e}")

# ---------------- panel init ----------------
def init_panel(symbols):
    n = len(symbols)
    fig, axs = plt.subplots(n, len(TIMEFRAMES), figsize=(6*len(TIMEFRAMES), 4*n), squeeze=False)
    fig.patch.set_facecolor("#0b0b0b")
    plt.subplots_adjust(hspace=0.5)
    return fig, axs

def format_ax(ax):
    ax.set_facecolor("#111111")
    ax.tick_params(colors="white")
    for spine in ax.spines.values():
        spine.set_color("#333333")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

# ---------------- update (parallel fetch) ----------------
def fetch_and_process(sym, tf):
    try:
        df = safe_get_klines(sym, tf, limit=LIMIT)
        df = add_indicators(df)
        proj, slope = project_5min_v2(df)
        patterns = detectar_patrones(df)
        # Trend detection using closed candle
        last_idx = -2
        if df['ADX'].iloc[last_idx] < ADX_THRESHOLD:
            trend = "LATERAL"
        else:
            trend = "ALCISTA" if df['EMA50'].iloc[last_idx] > df['EMA200'].iloc[last_idx] else "BAJISTA"
        # confirmations both sides
        score_call, det_call = confirmations_score(df, "CALL")
        score_put, det_put = confirmations_score(df, "PUT")
        # pick best
        if score_call > score_put:
            direction = "CALL"; score = score_call; details = det_call
        elif score_put > score_call:
            direction = "PUT"; score = score_put; details = det_put
        else:
            direction = "NONE"; score = max(score_call, score_put); details = det_call if score_call>=score_put else det_put
        conf_pct = compute_confidence_pct(score, max_score=8)
        conf_label = classify_label(conf_pct)
        return {
            "symbol": sym, "tf": tf, "df": df, "proj": proj, "slope": slope,
            "patterns": patterns, "trend": trend, "direction": direction,
            "score": score, "details": details, "conf_pct": conf_pct, "conf_label": conf_label
        }
    except Exception as e:
        logging.exception(f"fetch_and_process error {sym} {tf}: {e}")
        return None

def update_once(symbols, axs):
    results = {}
    futures = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as exe:
        for sym in symbols:
            for tf in TIMEFRAMES:
                futures.append(exe.submit(fetch_and_process, sym, tf))
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                sym = res['symbol']; tf = res['tf']
                results[(sym,tf)] = res
    # plotting and sync logic per symbol
    for i, sym in enumerate(symbols):
        # prepare per tf axes
        ax_3m = axs[i][0]; ax_5m = axs[i][1]
        format_ax(ax_3m); format_ax(ax_5m)
        res3 = results.get((sym, "3m"))
        res5 = results.get((sym, "5m"))
        # plot 3m
        if res3:
            df3 = res3['df']
            ax_3m.clear()
            plot_candles(ax_3m, df3.tail(120))
            ax_3m.plot(df3['timestamp'], df3['EMA9'], color="#FFD700", linewidth=0.8)
            ax_3m.plot(df3['timestamp'], df3['EMA21'], color="#00FFFF", linewidth=0.8)
            if res3['proj'] is not None:
                future_times = [df3['timestamp'].iloc[-2] + timedelta(minutes=k*3) for k in range(1,6)]
                y_future = np.linspace(df3['close'].iloc[-2], res3['proj'], num=5)
                ax_3m.plot([df3['timestamp'].iloc[-2]] + future_times, [df3['close'].iloc[-2]] + list(y_future),
                           linestyle="--", color="#7CFC00" if res3['slope']>0 else "#FF4500", linewidth=1.3)
            ax_3m.set_title(f"{sym} 3m | {res3['direction']} {res3['conf_label']}({res3['conf_pct']:.0f}%) Trend:{res3['trend']}",
                            color="white", fontsize=9)
            ax_3m.legend(loc="upper left", facecolor="#222222")
        # plot 5m
        if res5:
            df5 = res5['df']
            ax_5m.clear()
            plot_candles(ax_5m, df5.tail(120))
            ax_5m.plot(df5['timestamp'], df5['EMA9'], color="#FFD700", linewidth=0.8)
            ax_5m.plot(df5['timestamp'], df5['EMA21'], color="#00FFFF", linewidth=0.8)
            if res5['proj'] is not None:
                future_times = [df5['timestamp'].iloc[-2] + timedelta(minutes=k*5) for k in range(1,6)]
                y_future = np.linspace(df5['close'].iloc[-2], res5['proj'], num=5)
                ax_5m.plot([df5['timestamp'].iloc[-2]] + future_times, [df5['close'].iloc[-2]] + list(y_future),
                           linestyle="--", color="#7CFC00" if res5['slope']>0 else "#FF4500", linewidth=1.3)
            ax_5m.set_title(f"{sym} 5m | {res5['direction']} {res5['conf_label']}({res5['conf_pct']:.0f}%) Trend:{res5['trend']}",
                            color="white", fontsize=9)
            ax_5m.legend(loc="upper left", facecolor="#222222")
        # sync check
        if res3 and res5:
            dir3 = res3['direction']; dir5 = res5['direction']
            conf3 = res3['conf_label']; conf5 = res5['conf_label']
            score_ok = (res3['score'] >= CONFIRM_THRESHOLD) and (res5['score'] >= CONFIRM_THRESHOLD)
            same = (dir3==dir5) and dir3 in ["CALL","PUT"]
            medium_ok = (conf3 in ["ALTA","MEDIA"]) and (conf5 in ["ALTA","MEDIA"])
            if REQUIRE_SYNC:
                signal_ok = same and medium_ok and score_ok
            else:
                signal_ok = (res3['score'] >= CONFIRM_THRESHOLD) or (res5['score'] >= CONFIRM_THRESHOLD)
            if signal_ok:
                # annotate arrows on both plots (at closed candle timestamp)
                ts3 = res3['df']['timestamp'].iloc[-2]
                ts5 = res5['df']['timestamp'].iloc[-2]
                price3 = res3['df']['close'].iloc[-2]
                price5 = res5['df']['close'].iloc[-2]
                annotate_arrow(ax_3m, ts3, price3, dir3)
                annotate_arrow(ax_5m, ts5, price5, dir3)
                beep_alert()
                conf_pct_avg = (res3['conf_pct'] + res5['conf_pct'])/2.0
                label = "ALTA" if conf_pct_avg>=66 else ("MEDIA" if conf_pct_avg>=40 else "BAJA")
                print(Fore.GREEN if dir3=="CALL" else Fore.RED,
                      f"[{now_utc()}] SIGNAL {sym} -> {dir3} | {label} ({conf_pct_avg:.0f}%) score3={res3['score']} score5={res5['score']} patterns={res3['patterns']+res5['patterns']} trend={res3['trend']}")
                # log
                log_signal(sym, "3m/5m", now_utc(), dir3, label, conf_pct_avg, (res3['score']+res5['score'])//2,
                           res3['details']+res5['details'], res3['patterns']+res5['patterns'], res3['trend'], price3)
    # flush draws
    plt.draw()
    plt.pause(0.001)
    return results

# ---------------- main ----------------
def main():
    fig, axs = init_panel(ACTIVOS)
    print("Iniciando BINARIAS Pro v2 - Ctrl+C para detener.")
    try:
        while True:
            try:
                update_once(ACTIVOS, axs)
            except Exception as e:
                logging.exception(f"update loop error: {e}")
            time.sleep(INTERVALO_ANALISIS)
    except KeyboardInterrupt:
        print("Detenido por usuario.")
    except Exception as e:
        logging.exception(f"main error: {e}")

if __name__ == "__main__":
    main()
