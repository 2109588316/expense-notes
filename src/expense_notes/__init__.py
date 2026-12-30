"""一行一笔的开支文本汇总命令行小工具。"""

from .core import (
    CategorySummary,
    Expense,
    ExpenseReport,
    MonthSummary,
    ParseError,
    ParseResult,
    build_report,
    format_money,
    parse_expenses,
)

__all__ = [
    "CategorySummary",
    "Expense",
    "ExpenseReport",
    "MonthSummary",
    "ParseError",
    "ParseResult",
    "build_report",
    "format_money",
    "parse_expenses",
]

__version__ = "0.1.0"
