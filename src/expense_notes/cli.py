"""expense-notes 命令行入口。"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .core import (
    CategorySummary,
    Expense,
    ExpenseReport,
    ParseError,
    build_report,
    format_money,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expense-notes",
        description=(
            "读取“日期 类别 金额 备注”格式的一行一笔开支文本，"
            "按月份和类别汇总，并列出花费最多的类别和最大一笔。"
        ),
    )
    parser.add_argument(
        "file",
        nargs="?",
        default="-",
        help="开支文本文件路径；省略或写 - 时从标准输入读取",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8-sig",
        help="文件编码（默认 utf-8-sig，可自动处理 UTF-8 BOM）",
    )
    return parser


def _read_input(file: str, encoding: str) -> str:
    if file == "-":
        return sys.stdin.read()
    with open(file, "r", encoding=encoding) as handle:
        return handle.read()


def _format_top_category(category: CategorySummary) -> str:
    return (
        f"{category.category}（{format_money(category.total)} 元，"
        f"{category.share:.1f}%）"
    )


def _format_largest(expense: Expense) -> str:
    base = (
        f"{expense.date_text} {expense.category} "
        f"{format_money(expense.amount)} 元"
    )
    if expense.note:
        return f"{base}（{expense.note}）"
    return base


def _format_category_line(category: CategorySummary, indent: str) -> str:
    return (
        f"{indent}{category.category}：{format_money(category.total)} 元"
        f"（{category.count} 笔，{category.share:.1f}%）"
    )


def format_errors(errors: Sequence[ParseError]) -> str:
    """把格式有问题的行整理成提醒文本。"""
    lines = [f"格式提醒：发现 {len(errors)} 行有问题，已跳过这些行："]
    for error in errors:
        lines.append(f"  第 {error.line_number} 行：{error.reason}")
        lines.append(f"    {error.raw}")
    return "\n".join(lines)


def format_report(report: ExpenseReport) -> str:
    """把汇总结果格式化为终端文本。"""
    if not report.expenses:
        lines = ["开支汇总"]
        if report.errors:
            lines.append(
                f"没有可统计的有效记录（有 {len(report.errors)} 行格式有问题，见上方提醒）。"
            )
        else:
            lines.append("没有可统计的记录。")
        return "\n".join(lines)

    lines = ["开支汇总", f"有效记录：{len(report.expenses)} 笔"]
    if report.errors:
        lines.append(f"格式有问题的行：{len(report.errors)} 行（已跳过，见上方提醒）")

    top_category = report.top_category
    largest = report.largest
    assert top_category is not None
    assert largest is not None

    lines.extend(
        [
            "",
            f"总计：{format_money(report.total)} 元",
            f"花费最多的类别：{_format_top_category(top_category)}",
            f"最大一笔：{_format_largest(largest)}",
            "",
            "按类别汇总：",
        ]
    )
    for category in report.categories:
        lines.append(_format_category_line(category, "  "))

    lines.extend(["", "按月份汇总："])
    for month_summary in report.months:
        lines.append(
            f"  {month_summary.month}月：共 {month_summary.count} 笔，"
            f"合计 {format_money(month_summary.total)} 元"
        )
        lines.append(
            f"    花费最多的类别：{_format_top_category(month_summary.top_category)}"
        )
        lines.append(f"    最大一笔：{_format_largest(month_summary.largest)}")
        lines.append("    类别明细：")
        for category in month_summary.categories:
            lines.append(_format_category_line(category, "      "))

    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        text = _read_input(args.file, args.encoding)
    except FileNotFoundError:
        print(f"错误：找不到文件：{args.file}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"错误：路径是目录，不是文件：{args.file}", file=sys.stderr)
        return 1
    except LookupError:
        print(f"错误：未知编码：{args.encoding}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(
            f"错误：无法用编码 {args.encoding} 解码文件 {args.file}，可尝试 --encoding gbk",
            file=sys.stderr,
        )
        return 1
    except OSError as exc:
        reason = exc.strerror or str(exc)
        print(f"错误：无法读取文件 {args.file}：{reason}", file=sys.stderr)
        return 1

    report = build_report(text)
    if report.errors:
        print(format_errors(report.errors), file=sys.stderr)
    print(format_report(report))

    if not report.expenses and report.errors:
        return 1
    return 0
