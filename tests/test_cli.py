from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from expense_notes.cli import main

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"

EXAMPLE_TEXT = (
    "12-30 餐饮 35 午饭\n"
    "12-30 交通 6 地铁\n"
    "12-30 日用 42.5 纸巾和洗衣液\n"
    "12-31 餐饮 28 咖啡\n"
)

EXPECTED_EXAMPLE_REPORT = """\
开支汇总
有效记录：4 笔

总计：111.50 元
花费最多的类别：餐饮（63.00 元，56.5%）
最大一笔：12-30 日用 42.50 元（纸巾和洗衣液）

按类别汇总：
  餐饮：63.00 元（2 笔，56.5%）
  日用：42.50 元（1 笔，38.1%）
  交通：6.00 元（1 笔，5.4%）

按月份汇总：
  12月：共 4 笔，合计 111.50 元
    花费最多的类别：餐饮（63.00 元，56.5%）
    最大一笔：12-30 日用 42.50 元（纸巾和洗衣液）
    类别明细：
      餐饮：63.00 元（2 笔，56.5%）
      日用：42.50 元（1 笔，38.1%）
      交通：6.00 元（1 笔，5.4%）"""


def run_module(
    *args: str,
    input_text: str | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SRC_DIR), env.get("PYTHONPATH", "")) if part
    )
    kwargs: dict[str, object] = {}
    if input_text is None:
        kwargs["stdin"] = subprocess.DEVNULL
    else:
        kwargs["input"] = input_text
    return subprocess.run(
        [sys.executable, "-m", "expense_notes", *args],
        text=True,
        encoding="utf-8",
        capture_output=True,
        cwd=cwd or ROOT,
        env=env,
        check=False,
        **kwargs,
    )


def test_module_entrypoint_file_and_stdin(tmp_path):
    sample = tmp_path / "notes.txt"
    sample.write_text(EXAMPLE_TEXT, encoding="utf-8")

    file_result = run_module(str(sample))
    assert file_result.returncode == 0
    assert file_result.stderr == ""
    assert "总计：111.50 元" in file_result.stdout
    assert "花费最多的类别：餐饮（63.00 元，56.5%）" in file_result.stdout
    assert "最大一笔：12-30 日用 42.50 元（纸巾和洗衣液）" in file_result.stdout

    stdin_result = run_module(
        input_text="12-30 餐饮 35 午饭\n坏行\n12-31 餐饮 28 咖啡\n"
    )
    assert stdin_result.returncode == 0
    assert "格式提醒：发现 1 行有问题，已跳过这些行：" in stdin_result.stderr
    assert "第 2 行" in stdin_result.stderr
    assert "总计：63.00 元" in stdin_result.stdout
    assert "有效记录：2 笔" in stdin_result.stdout
    assert "格式有问题的行：1 行（已跳过，见上方提醒）" in stdin_result.stdout


def test_reads_file_and_prints_report(tmp_path, capsys):
    sample = tmp_path / "notes.txt"
    sample.write_text(EXAMPLE_TEXT, encoding="utf-8")

    exit_code = main([str(sample)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.rstrip("\n") == EXPECTED_EXAMPLE_REPORT


def test_reads_stdin_when_file_is_omitted(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(EXAMPLE_TEXT))

    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.rstrip("\n") == EXPECTED_EXAMPLE_REPORT


def test_explicit_dash_reads_stdin(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("12-30 餐饮 35 午饭\n"))

    exit_code = main(["-"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "有效记录：1 笔" in captured.out
    assert "总计：35.00 元" in captured.out


def test_bad_lines_warn_and_still_summarize(monkeypatch, capsys):
    text = (
        "12-30 餐饮 35 午饭\n"
        "12-30 餐饮\n"
        "13-01 交通 abc 地铁\n"
        "12-31 餐饮 28 咖啡\n"
    )
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))

    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "格式提醒：发现 2 行有问题，已跳过这些行：" in captured.err
    assert "第 2 行：内容不足 3 段" in captured.err
    assert "    12-30 餐饮" in captured.err
    assert "第 3 行：日期“13-01”中的月份应在 01-12 之间" in captured.err
    assert "    13-01 交通 abc 地铁" in captured.err
    assert "有效记录：2 笔" in captured.out
    assert "格式有问题的行：2 行（已跳过，见上方提醒）" in captured.out
    assert "总计：63.00 元" in captured.out
    assert "花费最多的类别：餐饮（63.00 元，100.0%）" in captured.out
    assert "最大一笔：12-30 餐饮 35.00 元（午饭）" in captured.out


def test_all_lines_invalid_returns_1(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("坏行\n12-30 餐饮 0 午饭\n"))

    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "格式提醒：发现 2 行有问题，已跳过这些行：" in captured.err
    assert "没有可统计的有效记录（有 2 行格式有问题，见上方提醒）。" in captured.out


def test_empty_input(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n   \n"))

    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out == "开支汇总\n没有可统计的记录。\n"


def test_multiple_months_are_ordered(monkeypatch, capsys):
    text = (
        "12-31 餐饮 30 晚餐\n"
        "12-01 交通 20 打车\n"
        "01-05 餐饮 50 聚餐\n"
    )
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))

    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "总计：100.00 元" in captured.out
    assert "最大一笔：01-05 餐饮 50.00 元（聚餐）" in captured.out
    assert captured.out.index("  1月：共 1 笔，合计 50.00 元") < captured.out.index(
        "  12月：共 2 笔，合计 50.00 元"
    )
    assert "  12月：共 2 笔，合计 50.00 元" in captured.out
    assert "    花费最多的类别：餐饮（30.00 元，60.0%）" in captured.out


def test_utf8_bom_is_handled(tmp_path, capsys):
    sample = tmp_path / "bom.txt"
    sample.write_bytes(EXAMPLE_TEXT.encode("utf-8-sig"))

    exit_code = main([str(sample)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "总计：111.50 元" in captured.out


def test_gbk_encoding_option(tmp_path, capsys):
    sample = tmp_path / "gbk.txt"
    sample.write_bytes(EXAMPLE_TEXT.encode("gbk"))

    assert main([str(sample)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "无法用编码 utf-8-sig 解码文件" in captured.err

    assert main(["--encoding", "gbk", str(sample)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "总计：111.50 元" in captured.out


def test_missing_file(tmp_path, capsys):
    exit_code = main(["no-such-file.txt"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "找不到文件" in captured.err


def test_directory_path(tmp_path, capsys):
    exit_code = main([str(tmp_path)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "不是文件" in captured.err


def test_unknown_encoding(tmp_path, capsys):
    sample = tmp_path / "notes.txt"
    sample.write_text(EXAMPLE_TEXT, encoding="utf-8")

    exit_code = main(["--encoding", "no-such-encoding", str(sample)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "未知编码" in captured.err


def test_help(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 0
    assert "usage: expense-notes" in captured.out
    assert "--encoding" in captured.out
