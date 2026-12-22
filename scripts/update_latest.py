import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "latest.json"

DEFAULT_META = [
    {"code": "1177.HK", "name": "中國生物製藥", "bo20": True, "weight": 6.13, "signal": "WATCH"},
    {"code": "1548.HK", "name": "金斯瑞生物科技", "bo20": True, "weight": 4.66, "signal": "STRONG_BREAKOUT"},
    {"code": "6160.HK", "name": "百濟神州", "bo20": False, "weight": 13.24, "signal": "WATCH"},
    {"code": "2269.HK", "name": "藥明生物", "bo20": True, "weight": 9.87, "signal": "STRONG_BREAKOUT"},
    {"code": "2228.HK", "name": "晶泰控股", "bo20": True, "weight": 1.82, "signal": "STRONG_BREAKOUT"},
    {"code": "1066.HK", "name": "威高股份", "bo20": True, "weight": 0.76, "signal": "STRONG_BREAKOUT"},
]


def pct_change(series, days: int):
    if len(series) <= days:
        return None
    prev = float(series.iloc[-(days + 1)])
    curr = float(series.iloc[-1])
    if prev == 0:
        return None
    return round((curr / prev - 1) * 100, 2)


def main():
    existing = {}
    existing_source = "HSBIO + 資金流監控快照"
    if DATA_PATH.exists():
        raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        existing_source = raw.get("source", existing_source)
        for item in raw.get("stocks", []):
            existing[item["code"]] = item

    codes = [m["code"] for m in DEFAULT_META]
    for code in existing:
        if code not in codes:
            codes.append(code)

    tickers = yf.Tickers(" ".join(codes))
    updated_stocks = []

    for meta in DEFAULT_META:
        code = meta["code"]
        prev = existing.get(code, {})
        row = {
            "code": code,
            "name": prev.get("name", meta["name"]),
            "bo20": prev.get("bo20", meta["bo20"]),
            "weight": prev.get("weight", meta["weight"]),
            "price": prev.get("price", 0.0),
            "chg1d": prev.get("chg1d", 0.0),
            "chg5d": prev.get("chg5d", 0.0),
            "chg20d": prev.get("chg20d", 0.0),
            "ma20_bias": prev.get("ma20_bias", 0.0),
            "vol_ratio": prev.get("vol_ratio", 0.0),
            "sata": prev.get("sata", 0.0),
            "flow5": prev.get("flow5"),
            "flow20": prev.get("flow20"),
            "signal": prev.get("signal", meta["signal"]),
            "note": prev.get("note", ""),
        }

        try:
            hist = tickers.tickers[code].history(period="3mo", auto_adjust=False)
            if hist is not None and len(hist) >= 22:
                close = hist["Close"].dropna()
                vol = hist["Volume"].dropna()
                last_close = round(float(close.iloc[-1]), 2)
                ma20 = float(close.tail(20).mean())
                avg_vol20 = float(vol.tail(21).iloc[:-1].mean()) if len(vol) >= 21 else float(vol.mean())

                row["price"] = last_close
                row["chg1d"] = pct_change(close, 1) ?? row["chg1d"]
                row["chg5d"] = pct_change(close, 5) ?? row["chg5d"]
                row["chg20d"] = pct_change(close, 20) ?? row["chg20d"]
                row["ma20_bias"] = round((float(close.iloc[-1]) / ma20 - 1) * 100, 2) if ma20 else row["ma20_bias"]
                row["vol_ratio"] = round(float(vol.iloc[-1]) / avg_vol20, 2) if avg_vol20 else row["vol_ratio"]
        except Exception as exc:
            print(f"[WARN] {code} fetch failed: {exc}")

        updated_stocks.append(row)

    hkt = timezone(timedelta(hours=8))
    now_hkt = datetime.now(hkt).strftime("%Y-%m-%d %H:%M HKT")

    payload = {
        "updated_at": now_hkt,
        "source": f"{existing_source} + yfinance 自動更新",
        "stocks": updated_stocks,
    }

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {DATA_PATH} with {len(updated_stocks)} stocks at {now_hkt}")


if __name__ == "__main__":
    main()
