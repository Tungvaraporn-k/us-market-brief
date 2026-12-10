"""Test ของ market_brief.py — รันได้โดยไม่ต้องต่อเน็ตและไม่ต้องใช้ API key

แต่ละ test ส่งข้อมูลปลอมที่เรารู้คำตอบอยู่แล้วเข้าไป
แล้วตรวจ (assert) ว่าโค้ดตอบตรงกับคำตอบนั้น
"""

from datetime import date, datetime

import pytest

from market_brief import BANGKOK, build_report, build_row, last_closed_session


def bkk(month, day, hour=8, minute=30):
    """ตัวช่วย: สร้างเวลากรุงเทพ ปี 2026 (ค่าเริ่มต้น 08:30)"""
    return datetime(2026, month, day, hour, minute, tzinfo=BANGKOK)


def obs(day, value):
    """ตัวช่วย: สร้างข้อมูล 1 วัน หน้าตาเหมือนที่ FRED ส่งมา"""
    return {"date": day, "value": value}


# --- กลุ่ม 1: last_closed_session — เลือกวันซื้อขายให้ถูก ---------------------

def test_tuesday_morning_gives_monday():
    """วันธรรมดา: รายงานเช้าวันอังคาร ต้องได้ข้อมูลของวันจันทร์"""
    # อ. 08:30 กรุงเทพ = จ. 20:30 นิวยอร์ก → ตลาดวันจันทร์ปิดแล้ว
    assert last_closed_session(bkk(12, 1)) == date(2026, 11, 30)


def test_monday_morning_gives_friday():
    """ข้ามเสาร์-อาทิตย์: รายงานเช้าวันจันทร์ ต้องย้อนไปวันศุกร์"""
    # จ. 08:30 กรุงเทพ = อา. 20:30 นิวยอร์ก → ข้ามเสาร์-อาทิตย์
    assert last_closed_session(bkk(11, 30)) == date(2026, 11, 27)


def test_before_us_close_goes_back_one_day():
    """ตลาดสหรัฐยังไม่ปิด: ห้ามใช้วันนั้น ต้องถอยไปวันที่ปิดแล้ว"""
    # อ. 03:00 กรุงเทพ = จ. 15:00 นิวยอร์ก → วันจันทร์ยังไม่ปิด → ศุกร์
    assert last_closed_session(bkk(12, 1, hour=3, minute=0)) == date(2026, 11, 27)


# --- กลุ่ม 2: build_row — แปลงข้อมูล FRED เป็น 1 แถว ---------------------------

def test_change_in_points_and_percent():
    """สูตรคำนวณ: เปลี่ยนแปลงเป็นจุดและ % ถูกต้อง (หารด้วยราคาเมื่อวาน)"""
    row = build_row("Test", [obs("2026-11-25", "99"), obs("2026-11-24", "101")], date(2026, 11, 25))
    assert row["close"] == 99
    assert row["change_points"] == -2
    assert row["change_percent"] == -1.98


def test_skips_holiday_and_later_days():
    """ข้ามวันหยุด (".") และข้ามวันที่เลยวันที่ต้องการ"""
    observations = [
        obs("2026-11-27", "120"),   # เลยวันที่ต้องการ → ข้าม
        obs("2026-11-26", "."),     # วันหยุด → ข้าม
        obs("2026-11-25", "110"),
        obs("2026-11-24", "100"),
    ]
    row = build_row("Test", observations, date(2026, 11, 26))
    assert row["date"] == "2026-11-25"
    assert row["previous_date"] == "2026-11-24"
    assert row["change_percent"] == 10


def test_not_enough_prices_raises_error():
    """ราคาไม่ถึง 2 วัน: ต้องแจ้ง error ห้ามคืนผลผิดๆ ออกมาเงียบๆ"""
    with pytest.raises(RuntimeError):
        build_row("Test", [obs("2026-11-25", "100"), obs("2026-11-24", ".")], date(2026, 11, 25))


# --- กลุ่ม 3: build_report — รายงานทั้งหมด ใช้ FRED ปลอม (ไม่ต่อเน็ต) ----------

def fake_fetch(series_id, api_key):
    """FRED ปลอม: ถ้าชื่อ "BAD" จะพัง ตัวอื่นได้ราคา 2 วันเหมือนกันหมด"""
    if series_id == "BAD":
        raise RuntimeError("FRED returned HTTP 400")
    return [obs("2026-11-30", "110"), obs("2026-11-27", "100")]


def test_one_failing_index_does_not_stop_others():
    """ดัชนีหนึ่งพัง: ตัวอื่นยังทำงานต่อ และ error ถูกจดไว้"""
    indices = {"GOOD1": "Good 1", "BAD": "Bad", "GOOD2": "Good 2"}
    report = build_report("fake-key", bkk(12, 1), indices=indices, fetch=fake_fetch)

    assert [row["name"] for row in report["rows"]] == ["Good 1", "Good 2"]
    assert report["errors"] == ["BAD: FRED returned HTTP 400"]
    assert report["trading_date"] == "2026-11-30"


def test_late_index_moves_report_to_common_date():
    """FRED ลงข้อมูลไม่พร้อมกัน: ทุกดัชนีต้องใช้วันล่าสุดที่ทุกตัวมีข้อมูล"""
    def fetch_with_one_late_index(series_id, api_key):
        if series_id == "LATE":                             # ยังไม่มีข้อมูลวันที่ 30
            return [obs("2026-11-27", "100"), obs("2026-11-25", "99")]
        return [obs("2026-11-30", "110"), obs("2026-11-27", "100"), obs("2026-11-25", "90")]

    indices = {"ON_TIME": "On time", "LATE": "Late"}
    report = build_report("fake-key", bkk(12, 1), indices=indices, fetch=fetch_with_one_late_index)

    assert report["errors"] == []
    assert report["expected_session"] == "2026-11-30"
    assert report["trading_date"] == "2026-11-27"           # ถอยมาวันที่ทุกตัวมี
    assert [row["date"] for row in report["rows"]] == ["2026-11-27", "2026-11-27"]
