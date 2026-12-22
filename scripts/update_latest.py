import json
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "latest.json"
CONSTITUENTS_PATH = ROOT / "data" / "hsbio_constituents.json"

CCASS_URLS = [
    "https://gtong814.github.io/hk-ccass-alert/data/history_summary.json",
    "https://gtong814.github.io/hk-ccass-alert/history_summary.json",
]
RADAR_FLOW_URLS = [
    "https://gtong814.github.io/hk-breakout-resonance-dashboard/data/radar_flows.json",
    "https://gtong814.github.io/hk-breakout-resonance-dashboard/radar_flows.json",
]

DEFAULT_META = [
    {"code": "6160.HK", "name": "百濟神州", "weight": 13.24, "signal": "WATCH"},
    {"code": "2359.HK", "name": "藥明康德", "weight": 10.85, "signal": "WATCH"},
    {"code": "2269.HK", "name": "藥明生物", "weight": 9.87, "signal": "STRONG_BREAKOUT"},
    {"code": "1801.HK", "name": "信達生物", "weight": 9.68, "signal": "WATCH"},
    {"code": "1093.HK", "name": "石藥集團", "weight": 6.99, "signal": "WATCH"},
    {"code": "1177.HK", "name": "中國生物製藥", "weight": 6.13, "signal": "WATCH"},
    {"code": "3692.HK", "name": "翰森製藥", "weight": 5.32, "signal": "WATCH"},
    {"code": "1548.HK", "name": "金斯瑞生物科技", "weight": 4.66, "signal": "STRONG_BREAKOUT"},
    {"code": "9926.HK", "name": "康方生物", "weight": 4.45, "signal": "WATCH"},
    {"code": "6990.HK", "name": "科倫博泰生物", "weight": 3.38, "signal": "WATCH"},
    {"code": "1530.HK", "name": "三生製藥", "weight": 2.87, "signal": "WATCH"},
    {"code": "2268.HK", "name": "藥明合聯", "weight": 2.74, "signal": "WATCH"},
    {"code": "9688.HK", "name": "再鼎醫藥", "weight": 2.20, "signal": "WATCH"},
    {"code": "6618.HK", "name": "京東健康", "weight": 2.06, "signal": "WATCH"},
    {"code": "2228.HK", "name": "晶泰控股", "weight": 1.82, "signal": "STRONG_BREAKOUT"},
    {"code": "3696.HK", "name": "英矽智能", "weight": 1.60, "signal": "WATCH"},
    {"code": "9969.HK", "name": "諾誠健華", "weight": 1.37, "signal": "WATCH"},
    {"code": "0867.HK", "name": "康哲藥業", "weight": 1.22, "signal": "WATCH"},
    {"code": "1099.HK", "name": "國藥控股", "weight": 1.15, "signal": "WATCH"},
    {"code": "2252.HK", "name": "微創機器人-B", "weight": 0.99, "signal": "WATCH"},
    {"code": "2096.HK", "name": "先聲藥業", "weight": 0.94, "signal": "WATCH"},
    {"code": "6855.HK", "name": "亞盛醫藥", "weight": 0.94, "signal": "WATCH"},
    {"code": "0241.HK", "name": "阿里健康", "weight": 0.89, "signal": "WATCH"},
    {"code": "3320.HK", "name": "華潤醫藥", "weight": 0.85, "signal": "WATCH"},
    {"code": "3933.HK", "name": "聯邦制藥", "weight": 0.83, "signal": "WATCH"},
    {"code": "0853.HK", "name": "微創醫療", "weight": 0.77, "signal": "WATCH"},
    {"code": "1066.HK", "name": "威高股份", "weight": 0.76, "signal": "STRONG_BREAKOUT"},
    {"code": "9606.HK", "name": "映恩生物-B", "weight": 0.70, "signal": "WATCH"},
    {"code": "0512.HK", "name": "遠大醫藥", "weight": 0.66, "signal": "WATCH"},
    {"code": "2526.HK", "name": "德適-B", "weight": 0.07, "signal": "WATCH"},
]

FOREIGN_FLOW_KEYS = ("c00019_flow", "c00010_flow")
FOREIGN_SHARE_KEYS = ("c00019_shares", "c00010_shares")


def norm_code(raw_code: str) -> str:
    s = str(raw_code).strip().upper().replace(".HK", "")
    digits = "".join(ch for ch in s if ch.isdigit())
    if not digits:
        return s
    return f"{int(digits):04d}.HK"


def fetch_json_first(urls):
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    print(f"[INFO] Loaded external JSON: {url}")
                    return data
        except Exception as exc:
            print(f"[WARN] Skip {url}: {exc}")
    return None


def extract_ccass_flows(data):
    """抽取北水 (sb_5d / sb_20d) 及外資 (C00019 + C00010) 淨流；缺 flow 時用 shares 差值後備"""
    result = {}
    if not isinstance(data, dict):
        return result
    tickers = data.get("tickers")
    if not isinstance(tickers, dict):
        return result

    for raw_code, info in tickers.items():
        if not isinstance(info, dict):
            continue
        code = norm_code(raw_code)
        entry = {}

        sb5 = info.get("sb_5d")
        sb20 = info.get("sb_20d")
        if sb5 is not None:
            try:
                entry["flow5"] = round(float(sb5) / 1_000_000, 2)
            except (TypeError, ValueError):
                pass
        if sb20 is not None:
            try:
                entry["flow20"] = round(float(sb20) / 1_000_000, 2)
            except (TypeError, ValueError):
                pass

        series = info.get("series")
        if isinstance(series, list) and series:
            # 1. 先試用每日 *_flow
            valid_daily = []
            for day in series:
                if not isinstance(day, dict):
                    continue
                day_sum = 0.0
                has_any = False
                for fk in FOREIGN_FLOW_KEYS:
                    val = day.get(fk)
                    if val is not None:
                        try:
                            day_sum += float(val)
                            has_any = True
                        except (TypeError, ValueError):
                            pass
                if has_any:
                    valid_daily.append(day_sum)

            if valid_daily:
                entry["foreign_flow1"] = round(valid_daily[-1] / 1_000_000, 2)
                entry["foreign_flow5"] = round(sum(valid_daily[-5:]) / 1_000_000, 2)
                entry["foreign_src"] = "flow"
            else:
                # 2. 後備：用連續有效日嘅 *_shares 差值推算
                share_pts = []
                for day in series:
                    if not isinstance(day, dict):
                        continue
                    s_sum = 0.0
                    has_share = False
                    for sk in FOREIGN_SHARE_KEYS:
                        val = day.get(sk)
                        if val is not None:
                            try:
                                s_sum += float(val)
                                has_share = True
                            except (TypeError, ValueError):
                                pass
                    if has_share:
                        share_pts.append(s_sum)

                if len(share_pts) >= 2:
                    entry["foreign_flow1"] = round((share_pts[-1] - share_pts[-2]) / 1_000_000, 2)
                    base_idx = -6 if len(share_pts) >= 6 else 0
                    entry["foreign_flow5"] = round((share_pts[-1] - share_pts[base_idx]) / 1_000_000, 2)
                    entry["foreign_src"] = "shares_diff"

        if entry:
            result[code] = entry
    return result


def extract_radar_flows(data):
    result = {}
    if not data:
        return result
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for key in ("stocks", "items", "data", "summary", "records"):
            if isinstance(data.get(key), list):
                items = data[key]
                break
        if not items:
            for k, v in data.items():
                if isinstance(v, dict):
                    tmp = dict(v)
                    tmp.setdefault("code", k)
                    items.append(tmp)

    for it in items:
        if not isinstance(it, dict):
            continue
        raw_code = it.get("yf_ticker") or it.get("code") or it.get("ticker") or it.get("symbol")
        if not raw_code:
            continue
        code = norm_code(raw_code)
        f5 = it.get("flow5") if it.get("flow5") is not None else it.get("flow_5d")
        f20 = it.get("flow20") if it.get("flow20") is not None else it.get("flow_20d")
        entry = {}
        try:
            if f5 is not None:
                entry["flow5"] = round(float(f5), 2)
        except (TypeError, ValueError):
            pass
        try:
            if f20 is not None:
                entry["flow20"] = round(float(f20), 2)
        except (TypeError, ValueError):
            pass
        if entry:
            result[code] = entry
    return result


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
    if DATA_PATH.exists():
        raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        for item in raw.get("stocks", []):
            existing[norm_code(item["code"])] = item

    ccass_flows = extract_ccass_flows(fetch_json_first(CCASS_URLS))
    radar_flows = extract_radar_flows(fetch_json_first(RADAR_FLOW_URLS))

    if CONSTITUENTS_PATH.exists():
        c_raw = json.loads(CONSTITUENTS_PATH.read_text(encoding="utf-8"))
        universe = [
            {
                "code": norm_code(c["yf_ticker"]),
                "name": c["name"],
                "weight": c.get("weight_pct", 0.0),
                "signal": existing.get(norm_code(c["yf_ticker"]), {}).get("signal", "WATCH"),
            }
            for c in c_raw.get("constituents", [])
        ]
    else:
        universe = DEFAULT_META

    codes = [u["code"] for u in universe]
    tickers = yf.Tickers(" ".join(codes))
    updated_stocks = []
    merged_count = 0
    foreign_count = 0

    for meta in universe:
        code = meta["code"]
        prev = existing.get(code, {})
        ext = {}
        ext.update(radar_flows.get(code, {}))
        ext.update(ccass_flows.get(code, {}))
        if ext:
            merged_count += 1
        if "foreign_flow5" in ext:
            foreign_count += 1

        row = {
            "code": code,
            "name": meta["name"],
            "bo20": prev.get("bo20", False),
            "weight": meta["weight"],
            "price": prev.get("price", 0.0),
            "chg1d": prev.get("chg1d", 0.0),
            "chg5d": prev.get("chg5d", 0.0),
            "chg20d": prev.get("chg20d", 0.0),
            "ma20_bias": prev.get("ma20_bias", 0.0),
            "vol_ratio": prev.get("vol_ratio", 0.0),
            "sata": prev.get("sata", 0.0),
            "flow5": ext.get("flow5", prev.get("flow5")),
            "flow20": ext.get("flow20", prev.get("flow20")),
            "foreign_flow1": ext.get("foreign_flow1", prev.get("foreign_flow1")),
            "foreign_flow5": ext.get("foreign_flow5", prev.get("foreign_flow5")),
            "foreign_src": ext.get("foreign_src", prev.get("foreign_src", "")),
            "signal": prev.get("signal", meta.get("signal", "WATCH")),
            "note": prev.get("note", ""),
        }

        try:
            hist = tickers.tickers[code].history(period="3mo", auto_adjust=False)
            if hist is not None and len(hist) >= 22:
                close = hist["Close"].dropna()
                vol = hist["Volume"].dropna()

                last_close = round(float(close.iloc[-1]), 2)
                ma20 = float(close.tail(20).mean())
                avg_vol20 = (
                    float(vol.tail(21).iloc[:-1].mean())
                    if len(vol) >= 21
                    else float(vol.mean())
                )

                row["price"] = last_close

                c1 = pct_change(close, 1)
                c5 = pct_change(close, 5)
                c20 = pct_change(close, 20)
                if c1 is not None:
                    row["chg1d"] = c1
                if c5 is not None:
                    row["chg5d"] = c5
                if c20 is not None:
                    row["chg20d"] = c20

                if ma20 > 0:
                    row["ma20_bias"] = round((float(close.iloc[-1]) / ma20 - 1) * 100, 2)
                if avg_vol20 > 0:
                    row["vol_ratio"] = round(float(vol.iloc[-1]) / avg_vol20, 2)

                prev_20_high = float(close.tail(21).iloc[:-1].max())
                row["bo20"] = float(close.iloc[-1]) >= prev_20_high
        except Exception as exc:
            print(f"[WARN] {code} fetch failed: {exc}")

        updated_stocks.append(row)

    hkt = timezone(timedelta(hours=8))
    now_hkt = datetime.now(hkt).strftime("%Y-%m-%d %H:%M HKT")

    payload = {
        "updated_at": now_hkt,
        "source": "HSBIO 30 成分股 + CCASS北水/外資(flow優先, shares差值後備) + yfinance",
        "stocks": updated_stocks,
    }

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Updated {DATA_PATH} with {len(updated_stocks)} stocks (merged flows: {merged_count}, foreign: {foreign_count}) at {now_hkt}")


if __name__ == "__main__":
    main()
