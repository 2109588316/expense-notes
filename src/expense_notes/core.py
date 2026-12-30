"""一行一笔开支文本的解析与汇总逻辑。"""

from __future__ import annotations

import calendar
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

DATE_RE = re.compile(r"^([0-9]{1,2})-([0-9]{1,2})$")
AMOUNT_RE = re.compile(r"^[0-9]+(?:\.[0-9]{1,2})?$")

ZERO = Decimal("0")
HUNDRED = Decimal("100")
ONE_DECIMAL = Decimal("0.1")


@dataclass(frozen=True)
class Expense:
    """一笔有效开支。"""

    line_number: int
    month: int
    day: int
    category: str
    amount: Decimal
    note: str = ""

    @property
    def date_text(self) -> str:
        return f"{self.month:02d}-{self.day:02d}"


@dataclass(frozen=True)
class ParseError:
    """一行无法解析的开支记录。"""

    line_number: int
    raw: str
    reason: str


@dataclass(frozen=True)
class ParseResult:
    expenses: tuple[Expense, ...]
    errors: tuple[ParseError, ...]


@dataclass(frozen=True)
class CategorySummary:
    category: str
    total: Decimal
    count: int
    share: Decimal


@dataclass(frozen=True)
class MonthSummary:
    month: int
    total: Decimal
    count: int
    categories: tuple[CategorySummary, ...]
    top_category: CategorySummary
    largest: Expense


@dataclass(frozen=True)
class ExpenseReport:
    expenses: tuple[Expense, ...]
    errors: tuple[ParseError, ...]
    total: Decimal
    categories: tuple[CategorySummary, ...]
    top_category: CategorySummary | None
    largest: Expense | None
    months: tuple[MonthSummary, ...]


def format_money(amount: Decimal) -> str:
    """金额统一显示为两位小数。"""
    return f"{amount:.2f}"


def _parse_line(line: str, line_number: int) -> Expense | ParseError:
    raw = line.strip()
    parts = line.split(None, 3)
    if len(parts) < 3:
        return ParseError(
            line_number,
            raw,
            "内容不足 3 段（应为：日期 类别 金额 [备注]）",
        )

    date_text, category, amount_text = parts[0], parts[1], parts[2]
    note = parts[3].strip() if len(parts) == 4 else ""

    date_match = DATE_RE.fullmatch(date_text)
    if date_match is None:
        return ParseError(
            line_number,
            raw,
            f"日期“{date_text}”格式不对（应为 MM-DD，例如 12-30）",
        )

    month = int(date_match.group(1))
    day = int(date_match.group(2))
    if not 1 <= month <= 12:
        return ParseError(
            line_number,
            raw,
            f"日期“{date_text}”中的月份应在 01-12 之间",
        )
    max_day = calendar.monthrange(2024, month)[1]
    if not 1 <= day <= max_day:
        return ParseError(line_number, raw, f"日期“{date_text}”不是有效日期")

    if AMOUNT_RE.fullmatch(amount_text) is None:
        return ParseError(
            line_number,
            raw,
            f"金额“{amount_text}”格式不对（应为正数，最多两位小数，例如 35 或 42.5）",
        )

    amount = Decimal(amount_text)
    if amount <= ZERO:
        return ParseError(
            line_number,
            raw,
            f"金额“{amount_text}”必须大于 0",
        )

    return Expense(
        line_number=line_number,
        month=month,
        day=day,
        category=category,
        amount=amount,
        note=note,
    )


def parse_expenses(text: str) -> ParseResult:
    """逐行解析开支文本；空行跳过，格式有问题的行收集到 errors。"""
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")

    expenses: list[Expense] = []
    errors: list[ParseError] = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        parsed = _parse_line(line, line_number)
        if isinstance(parsed, ParseError):
            errors.append(parsed)
        else:
            expenses.append(parsed)

    return ParseResult(expenses=tuple(expenses), errors=tuple(errors))


def _percent(amount: Decimal, total: Decimal) -> Decimal:
    if total <= ZERO:
        return Decimal("0.0")
    return (amount / total * HUNDRED).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _summarize_categories(
    expenses: Sequence[Expense],
    total: Decimal,
) -> tuple[CategorySummary, ...]:
    totals: dict[str, Decimal] = {}
    counts: Counter[str] = Counter()

    for expense in expenses:
        totals[expense.category] = totals.get(expense.category, ZERO) + expense.amount
        counts[expense.category] += 1

    summaries = [
        CategorySummary(
            category=category,
            total=amount,
            count=counts[category],
            share=_percent(amount, total),
        )
        for category, amount in totals.items()
    ]
    summaries.sort(key=lambda item: (-item.total, item.category))
    return tuple(summaries)


def _largest_expense(expenses: Sequence[Expense]) -> Expense:
    return min(
        expenses,
        key=lambda expense: (
            -expense.amount,
            expense.month,
            expense.day,
            expense.line_number,
        ),
    )


def build_report(text: str) -> ExpenseReport:
    """解析文本并生成总计、类别汇总、月份汇总和最大一笔。"""
    parsed = parse_expenses(text)
    expenses = parsed.expenses

    if not expenses:
        return ExpenseReport(
            expenses=(),
            errors=parsed.errors,
            total=ZERO,
            categories=(),
            top_category=None,
            largest=None,
            months=(),
        )

    total = sum((expense.amount for expense in expenses), ZERO)
    categories = _summarize_categories(expenses, total)

    by_month: dict[int, list[Expense]] = {}
    for expense in expenses:
        by_month.setdefault(expense.month, []).append(expense)

    months: list[MonthSummary] = []
    for month in sorted(by_month):
        month_expenses = by_month[month]
        month_total = sum((expense.amount for expense in month_expenses), ZERO)
        month_categories = _summarize_categories(month_expenses, month_total)
        months.append(
            MonthSummary(
                month=month,
                total=month_total,
                count=len(month_expenses),
                categories=month_categories,
                top_category=month_categories[0],
                largest=_largest_expense(month_expenses),
            )
        )

    return ExpenseReport(
        expenses=expenses,
        errors=parsed.errors,
        total=total,
        categories=categories,
        top_category=categories[0],
        largest=_largest_expense(expenses),
        months=tuple(months),
    )
