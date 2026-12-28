"""Technical indicators shared by strategies, market context, and research."""


def sma(data, n):
    if len(data) < n: return [None] * len(data)
    result = [None] * (n - 1)
    for i in range(n - 1, len(data)):
        result.append(sum(data[i-n+1:i+1]) / n)
    return result

def ema(data, n):
    if len(data) < n: return [None] * len(data)
    k = 2 / (n + 1)
    result = [None] * (n - 1)
    val = sum(data[:n]) / n
    result.append(val)
    for i in range(n, len(data)):
        val = data[i] * k + val * (1 - k)
        result.append(val)
    return result

def rsi(data, n=14):
    if len(data) < n + 1: return [None] * len(data)
    result = [None] * n
    gains, losses = [], []
    for i in range(1, len(data)):
        diff = data[i] - data[i-1]
        gains.append(max(0, diff))
        losses.append(max(0, -diff))
    if len(gains) < n: return [None] * len(data)
    avg_gain = sum(gains[:n]) / n
    avg_loss = sum(losses[:n]) / n
    if avg_loss == 0: result.append(100)
    else:
        rs = avg_gain / avg_loss
        result.append(100 - 100 / (1 + rs))
    for i in range(n, len(gains)):
        avg_gain = (avg_gain * (n-1) + gains[i]) / n
        avg_loss = (avg_loss * (n-1) + losses[i]) / n
        if avg_loss == 0: result.append(100)
        else:
            rs = avg_gain / avg_loss
            result.append(100 - 100 / (1 + rs))
    while len(result) < len(data): result.append(result[-1] if result else None)
    return result

def atr(highs, lows, closes, n=14):
    if len(closes) < 1: return []
    trs = [highs[0] - lows[0]]
    for i in range(1, len(closes)):
        tr = max(highs[i]-lows[i], abs(highs[i]-closes[i-1]), abs(lows[i]-closes[i-1]))
        trs.append(tr)
    return sma(trs, n)


def adx(highs, lows, closes, n=14):
    """
    計算 ADX（Average Directional Index）
    返回: (adx_vals, plus_di_vals, minus_di_vals) — 全部與 closes 等長
    
    ADX > 25 = 強趨勢
    ADX < 20 = 無趨勢/盤整
    +DI > -DI = 多頭主導
    -DI > +DI = 空頭主導
    """
    length = len(closes)
    if length < n + 1:
        return [None]*length, [None]*length, [None]*length
    
    # 計算 +DM, -DM, TR（從 index 1 開始）
    plus_dm = [0.0] * length
    minus_dm = [0.0] * length
    tr = [0.0] * length
    tr[0] = highs[0] - lows[0]
    
    for i in range(1, length):
        up = highs[i] - highs[i-1]
        down = lows[i-1] - lows[i]
        plus_dm[i] = up if up > down and up > 0 else 0.0
        minus_dm[i] = down if down > up and down > 0 else 0.0
        tr[i] = max(highs[i]-lows[i], abs(highs[i]-closes[i-1]), abs(lows[i]-closes[i-1]))
    
    # Wilder 平滑：前 n 期 sum，之後用遞推
    def wilder_smooth(vals, n):
        result = [None] * length
        # 前 n 期（index 0..n-1）設為 None
        s = sum(vals[1:n+1])  # index 1 到 n
        result[n] = s
        for i in range(n+1, length):
            result[i] = result[i-1] - result[i-1]/n + vals[i]
        return result
    
    smooth_tr = wilder_smooth(tr, n)
    smooth_pdm = wilder_smooth(plus_dm, n)
    smooth_mdm = wilder_smooth(minus_dm, n)
    
    # 計算 +DI, -DI, DX
    plus_di_vals = [None] * length
    minus_di_vals = [None] * length
    dx_vals = [None] * length
    
    for i in range(n, length):
        if smooth_tr[i] is None or smooth_tr[i] == 0:
            continue
        pdi = smooth_pdm[i] / smooth_tr[i] * 100 if smooth_pdm[i] is not None else None
        mdi = smooth_mdm[i] / smooth_tr[i] * 100 if smooth_mdm[i] is not None else None
        plus_di_vals[i] = pdi
        minus_di_vals[i] = mdi
        if pdi is not None and mdi is not None and (pdi + mdi) > 0:
            dx_vals[i] = abs(pdi - mdi) / (pdi + mdi) * 100
    
    # 計算 ADX = DX 的 n 期 Wilder 平滑
    adx_vals = [None] * length
    # 找第一個有效 DX
    first_dx = None
    for i in range(n, length):
        if dx_vals[i] is not None:
            first_dx = i
            break
    
    if first_dx is None:
        return adx_vals, plus_di_vals, minus_di_vals
    
    # ADX 起始點 = first_dx + n - 1（需要 n 個 DX 值）
    adx_start = first_dx + n - 1
    if adx_start >= length:
        return adx_vals, plus_di_vals, minus_di_vals
    
    # 前 n 個 DX 平均作為第一個 ADX
    dx_window = []
    for i in range(first_dx, min(first_dx + n, length)):
        if dx_vals[i] is not None:
            dx_window.append(dx_vals[i])
    
    if len(dx_window) < n:
        return adx_vals, plus_di_vals, minus_di_vals
    
    adx_vals[adx_start] = sum(dx_window) / n
    
    # 之後用 Wilder 平滑
    for i in range(adx_start + 1, length):
        if dx_vals[i] is not None:
            adx_vals[i] = (adx_vals[i-1] * (n-1) + dx_vals[i]) / n
    
    return adx_vals, plus_di_vals, minus_di_vals

def bollinger(data, n=20, mult=2):
    sma_vals = sma(data, n)
    upper, lower = [], []
    for i in range(len(data)):
        if sma_vals[i] is None: upper.append(None); lower.append(None)
        else:
            window = data[i-n+1:i+1]
            mean = sma_vals[i]
            std = (sum((x-mean)**2 for x in window)/n)**0.5
            upper.append(mean + mult*std)
            lower.append(mean - mult*std)
    return sma_vals, upper, lower
