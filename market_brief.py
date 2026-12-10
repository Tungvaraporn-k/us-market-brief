"""สรุปตลาดหุ้นสหรัฐตอนเช้า

ดึงราคาปิดล่าสุดของดัชนีหลักจาก FRED คำนวณการเปลี่ยนแปลง แล้วบันทึกเป็น JSON

รัน:  python market_brief.py
เทส:  python -m pytest
"""

import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
BANGKOK = ZoneInfo("Asia/Bangkok")
NEW_YORK = ZoneInfo("America/New_York")
MARKET_CLOSE = time(16, 0)          # ตลาดสหรัฐปิด 16:00 เวลานิวยอร์ก
REPORT_TIME = time(8, 30)           # ส่งรายงาน 08:30 เวลากรุงเทพ
OUTPUT_PATH = Path("us_market_brief_result.json")

INDICES = {                         # series_id ใน FRED → ชื่อที่แสดง
    "SP500": "S&P 500",
    "NASDAQCOM": "Nasdaq Composite",
    "DJIA": "Dow Jones",
}


def last_closed_session(cutoff):
    """หาวันที่ตลาดสหรัฐปิดล่าสุด ก่อนเวลาส่งรายงาน (cutoff)"""
    ny = cutoff.astimezone(NEW_YORK)
    day = ny.date()
    if ny.time() < MARKET_CLOSE:    # ตลาดวันนี้ยังไม่ปิด → ถอย 1 วัน
        day -= timedelta(days=1)
    while day.weekday() >= 5:       # เสาร์-อาทิตย์ → ถอยต่อ
        day -= timedelta(days=1)
    return day                      # วันหยุดนักขัตฤกษ์ จัดการใน build_row (ค่า ".")


def fetch_observations(series_id, api_key, limit=10):
    """เรียก FRED API แล้วคืนรายการข้อมูลรายวัน (ทำแค่การต่อเน็ต ไม่คำนวณ)"""
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    try:
        response = requests.get(FRED_URL, params=params, timeout=20)
    except requests.RequestException as e:
        # from None = ซ่อน error เดิม เพราะข้อความเดิมมี URL ที่มี API key อยู่
        raise RuntimeError(f"cannot reach FRED ({type(e).__name__})") from None
    if response.status_code != 200:
        raise RuntimeError(f"FRED returned HTTP {response.status_code}")
    return response.json()["observations"]


def usable_closes(observations, session_date):
    """เก็บเฉพาะราคาที่ใช้ได้ (ไม่ใช่วันหยุด และไม่เลย session_date) เรียงวันล่าสุดก่อน"""
    closes = []
    for obs in observations:
        if obs["value"] == ".":                             # ไม่มีข้อมูล เช่น วันหยุด
            continue
        if date.fromisoformat(obs["date"]) > session_date:  # เลยวันที่ต้องการ
            continue
        closes.append((obs["date"], float(obs["value"])))
    closes.sort(reverse=True)                               # เรียงวันล่าสุดก่อนเสมอ
    return closes


def build_row(name, observations, session_date):
    """แปลงข้อมูลจาก FRED เป็นผลลัพธ์ 1 แถว (ไม่ต่อเน็ต จึงเทสง่าย)"""
    closes = usable_closes(observations, session_date)
    if len(closes) < 2:
        raise RuntimeError(f"only {len(closes)} price(s) up to {session_date}, need 2")
    latest_date, latest_close = closes[0]
    previous_date, previous_close = closes[1]

    change_points = latest_close - previous_close
    change_percent = change_points / previous_close * 100
    return {
        "name": name,
        "date": latest_date,
        "close": round(latest_close, 2),
        "previous_date": previous_date,
        "previous_close": round(previous_close, 2),
        "change_points": round(change_points, 2),
        "change_percent": round(change_percent, 2),
    }


def build_report(api_key, cutoff, indices=INDICES, fetch=fetch_observations):
    """ดึงทุกดัชนีแล้วสร้างรายงาน — ตัวไหนพัง จด error แล้วทำตัวต่อไป

    fetch = ฟังก์ชันที่ใช้ดึงข้อมูล ตอนเทสส่งฟังก์ชันปลอมเข้ามาแทนได้ จึงไม่ต้องต่อเน็ต
    """
    session = last_closed_session(cutoff)
    errors = []

    # 1) ดึงข้อมูลทุกดัชนีก่อน
    fetched = {}
    for series_id in indices:
        try:
            fetched[series_id] = fetch(series_id, api_key)
        except RuntimeError as e:
            errors.append(f"{series_id}: {e}")

    # 2) FRED ลงข้อมูลแต่ละดัชนีไม่พร้อมกัน → ใช้วันล่าสุดที่ "ทุกดัชนี" มีข้อมูล
    latest_dates = []
    for observations in fetched.values():
        closes = usable_closes(observations, session)
        if closes:
            latest_dates.append(closes[0][0])               # วันล่าสุดของดัชนีนี้
    report_date = date.fromisoformat(min(latest_dates)) if latest_dates else session

    # 3) สร้างแถวของทุกดัชนี ด้วยวันเดียวกัน
    rows = []
    for series_id, observations in fetched.items():
        try:
            rows.append(build_row(indices[series_id], observations, report_date))
        except RuntimeError as e:
            errors.append(f"{series_id}: {e}")

    dates = {row["date"] for row in rows}                   # กันพลาด: ทุกแถวต้องวันเดียวกัน
    if len(dates) > 1:
        errors.append(f"indices have different dates: {sorted(dates)}")

    return {
        "source": "FRED",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "expected_session": session.isoformat(),            # วันที่ตลาดปิดล่าสุดตามเวลา
        "trading_date": rows[0]["date"] if len(dates) == 1 else None,  # วันที่ใช้จริงในรายงาน
        "rows": rows,
        "errors": errors,
    }


def main():
    """จุดเริ่มโปรแกรม: อ่าน key → สร้างรายงาน → บันทึก JSON → พิมพ์สรุป"""
    load_dotenv()
    api_key = os.getenv("FRED_API_KEY")
    if not api_key:
        sys.exit("FRED_API_KEY is not set. Copy .env.example to .env and add your key.")

    cutoff = datetime.combine(datetime.now(BANGKOK).date(), REPORT_TIME, tzinfo=BANGKOK)
    report = build_report(api_key, cutoff)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Trading date: {report['trading_date']} (latest session: {report['expected_session']})")
    for row in report["rows"]:
        print(f"{row['name']:<17} {row['close']:>10,.2f}  {row['change_percent']:+.2f}%")
    for error in report["errors"]:
        print("ERROR:", error)
    print("Saved to", OUTPUT_PATH)

    if report["errors"]:
        sys.exit(1)                 # จบแบบ "ล้มเหลว" → GitHub Actions จะแจ้งเตือน (รอบ 3)


if __name__ == "__main__":          # รันไฟล์นี้ตรงๆ เท่านั้นถึงเรียก main (ตอนเทสจะไม่เรียก)
    main()
