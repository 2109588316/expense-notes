from __future__ import annotations

from decimal import Decimal

import pytest

from expense_notes import build_report, format_money, parse_expenses

EXAMPLE_TEXT = (
    "12-30 餐饮 35 午饭\n"
    "12-30 交通 6 地铁\n"
    "12-30 日用 42.5 纸巾和洗衣液\n"
    "12-31 餐饮 28 咖啡\n"
)


def test_parse_valid_lines_and_optional_note():
    text = EXAMPLE_TEXT + "12-31 其他 10\n  \n"
    result = parse_expenses(text)

    assert result.errors == ()
    assert [expense.line_number for expense in result.expenses] == [1, 2, 3, 4, 5]

    first = result.expenses[0]
    assert first.month == 12
    assert first.day == 30
    assert first.date_text == "12-30"
    assert first.category == "餐饮"
    assert first.amount == Decimal("35")
    assert first.note == "午饭"

    last = result.expenses[4]
    assert last.category == "其他"
    assert last.amount == Decimal("10")
    assert last.note == ""


def test_note_keeps_inner_spaces():
    result = parse_expenses("12-30 餐饮 35 午饭 加饮料\n")

    assert result.errors == ()
    assert result.expenses[0].note == "午饭 加饮料"


def test_single_digit_date_is_normalized():
    result = parse_expenses("1-5 餐饮 35 早饭\n01-05 交通 6\n")

    assert result.errors == ()
    assert [(expense.month, expense.day, expense.date_text) for expense in result.expenses] == [
        (1, 5, "01-05"),
        (1, 5, "01-05"),
    ]


def test_bad_lines_are_collected_without_losing_valid_lines():
    text = (
        "12-30 餐饮 35 午饭\n"
        "12-30 餐饮\n"
        "13-01 交通 6 地铁\n"
        "02-30 日用 42.5 纸巾\n"
        "12-30 娱乐 abc 电影\n"
        "12-30 娱乐 -5 电影\n"
        "12-30 娱乐 0 电影\n"
        "2026-12-30 餐饮 35 午饭\n"
        "12/30 餐饮 35 午饭\n"
        "12-31 餐饮 28 咖啡\n"
    )
    result = parse_expenses(text)

    assert [expense.line_number for expense in result.expenses] == [1, 10]
    assert [error.line_number for error in result.errors] == [2, 3, 4, 5, 6, 7, 8, 9]

    reasons = {error.line_number: error.reason for error in result.errors}
    assert "内容不足 3 段" in reasons[2]
    assert "月份应在 01-12 之间" in reasons[3]
    assert "不是有效日期" in reasons[4]
    assert "金额“abc”格式不对" in reasons[5]
    assert "金额“-5”格式不对" in reasons[6]
    assert "必须大于 0" in reasons[7]
    assert "日期“2026-12-30”格式不对" in reasons[8]
    assert "日期“12/30”格式不对" in reasons[9]
    assert result.errors[0].raw == "12-30 餐饮"


@pytest.mark.parametrize("amount", ["abc", "-5", "35.123", ".5", "35.", "1,000", "¥35"])
def test_invalid_amount_formats(amount):
    result = parse_expenses(f"12-30 娱乐 {amount} 电影\n")

    assert result.expenses == ()
    assert len(result.errors) == 1
    assert "格式不对" in result.errors[0].reason


@pytest.mark.parametrize("amount", ["0", "0.00"])
def test_zero_amount_rejected(amount):
    result = parse_expenses(f"12-30 娱乐 {amount} 电影\n")

    assert result.expenses == ()
    assert len(result.errors) == 1
    assert "必须大于 0" in result.errors[0].reason


@pytest.mark.parametrize("date_text", ["01-01", "02-29", "04-30", "12-31"])
def test_valid_dates(date_text):
    result = parse_expenses(f"{date_text} 餐饮 10 午饭\n")

    assert result.errors == ()
    assert len(result.expenses) == 1


@pytest.mark.parametrize("date_text", ["00-10", "13-01", "12-00", "02-30", "04-31", "12-32"])
def test_invalid_dates(date_text):
    result = parse_expenses(f"{date_text} 餐饮 10 午饭\n")

    assert result.expenses == ()
    assert len(result.errors) == 1
    assert "日期" in result.errors[0].reason


def test_bom_and_blank_lines_are_handled():
    result = parse_expenses("\ufeff12-30 餐饮 35 午饭\n\n12-31 餐饮 28 咖啡\n")

    assert result.errors == ()
    assert [expense.line_number for expense in result.expenses] == [1, 3]


def test_build_report_for_example():
    report = build_report(EXAMPLE_TEXT)

    assert report.errors == ()
    assert len(report.expenses) == 4
    assert report.total == Decimal("111.50")

    assert [
        (item.category, item.total, item.count, item.share)
        for item in report.categories
    ] == [
        ("餐饮", Decimal("63.00"), 2, Decimal("56.5")),
        ("日用", Decimal("42.50"), 1, Decimal("38.1")),
        ("交通", Decimal("6.00"), 1, Decimal("5.4")),
    ]
    assert report.top_category is not None
    assert report.top_category.category == "餐饮"

    assert report.largest is not None
    assert report.largest.date_text == "12-30"
    assert report.largest.category == "日用"
    assert report.largest.amount == Decimal("42.50")
    assert report.largest.note == "纸巾和洗衣液"

    assert len(report.months) == 1
    month = report.months[0]
    assert (month.month, month.count, month.total) == (12, 4, Decimal("111.50"))
    assert month.categories == report.categories
    assert month.top_category.category == "餐饮"
    assert month.largest.note == "纸巾和洗衣液"


def test_build_report_multiple_months_and_category_ordering():
    text = (
        "12-31 餐饮 30 晚餐\n"
        "12-01 交通 20 打车\n"
        "01-05 餐饮 50 聚餐\n"
        "01-06 日用 20 超市\n"
        "01-07 交通 20 地铁\n"
    )
    report = build_report(text)

    assert report.total == Decimal("140")
    assert [
        (item.category, item.total, item.count, item.share)
        for item in report.categories
    ] == [
        ("餐饮", Decimal("80"), 2, Decimal("57.1")),
        ("交通", Decimal("40"), 2, Decimal("28.6")),
        ("日用", Decimal("20"), 1, Decimal("14.3")),
    ]
    assert report.top_category is not None
    assert report.top_category.category == "餐饮"
    assert report.largest is not None
    assert (report.largest.date_text, report.largest.category) == ("01-05", "餐饮")

    assert [month.month for month in report.months] == [1, 12]

    january = report.months[0]
    assert (january.count, january.total) == (3, Decimal("90"))
    assert [
        (item.category, item.total, item.share) for item in january.categories
    ] == [
        ("餐饮", Decimal("50"), Decimal("55.6")),
        ("交通", Decimal("20"), Decimal("22.2")),
        ("日用", Decimal("20"), Decimal("22.2")),
    ]
    assert january.top_category.category == "餐饮"
    assert january.largest.date_text == "01-05"

    december = report.months[1]
    assert (december.count, december.total) == (2, Decimal("50"))
    assert [
        (item.category, item.total, item.share) for item in december.categories
    ] == [
        ("餐饮", Decimal("30"), Decimal("60.0")),
        ("交通", Decimal("20"), Decimal("40.0")),
    ]
    assert december.largest.date_text == "12-31"


def test_largest_and_top_category_tie_breaks():
    text = (
        "12-31 餐饮 20 晚饭\n"
        "12-01 交通 20 打车\n"
        "12-01 日用 20 超市\n"
    )
    report = build_report(text)

    assert report.top_category is not None
    assert report.top_category.category == "交通"
    assert report.largest is not None
    assert (report.largest.date_text, report.largest.category, report.largest.line_number) == (
        "12-01",
        "交通",
        2,
    )


def test_decimal_precision_is_preserved():
    report = build_report("12-01 餐饮 0.1 糖\n12-02 餐饮 0.2 水\n")

    assert report.total == Decimal("0.3")
    assert format_money(report.total) == "0.30"
    assert format_money(Decimal("42.5")) == "42.50"
    assert format_money(Decimal("6")) == "6.00"


def test_build_report_keeps_valid_lines_when_some_lines_are_bad():
    report = build_report("12-30 餐饮 35 午饭\n坏行\n12-31 餐饮 28 咖啡\n")

    assert len(report.expenses) == 2
    assert [error.line_number for error in report.errors] == [2]
    assert report.total == Decimal("63")
    assert report.largest is not None
    assert report.largest.amount == Decimal("35")


def test_empty_and_all_invalid_input():
    empty = build_report("")
    assert empty.expenses == ()
    assert empty.errors == ()
    assert empty.total == Decimal("0")
    assert empty.categories == ()
    assert empty.top_category is None
    assert empty.largest is None
    assert empty.months == ()

    invalid = build_report("bad line\n12-30 餐饮 0\n")
    assert invalid.expenses == ()
    assert [error.line_number for error in invalid.errors] == [1, 2]
    assert invalid.total == Decimal("0")
    assert invalid.categories == ()
    assert invalid.top_category is None
    assert invalid.largest is None
    assert invalid.months == ()
