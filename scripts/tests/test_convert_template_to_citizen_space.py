"""Tests for convert_template_to_citizen_space.py against the bundled template."""

import csv

import openpyxl
import pytest

import convert_template_to_citizen_space as conv


def test_converts_bundled_template(tmp_path):
    out = tmp_path / "out.csv"
    written, unmapped = conv.convert(conv.DEFAULT_TEMPLATE, out)
    rows = list(csv.reader(out.open(encoding="utf-8-sig")))
    header = rows[0]

    assert written == len(rows) - 1 > 0
    assert unmapped == []
    # 3 demographics + 1 open + 1 closed + 2 hybrids x 2 halves.
    assert len(header) == 9
    assert "Do you have any other suggestions or comments?" in header
    assert f"How important is this issue, and please explain.{conv.HYBRID_OPEN_SUFFIX}" in header
    assert f"How important is this issue, and please explain.{conv.HYBRID_CLOSED_SUFFIX}" in header
    assert "respondent_id" not in header
    assert all(len(r) == len(header) for r in rows)


def test_duplicate_header_is_rejected():
    wb = openpyxl.load_workbook(conv.DEFAULT_TEMPLATE, data_only=True)
    # Point the open question at the same text as the closed one.
    wb["Open Questions"]["C2"] = wb["Multiple Choice Questions"]["C2"].value
    with pytest.raises(ValueError, match="Duplicate output header"):
        conv.build_columns(wb)


def test_unknown_column_is_rejected():
    wb = openpyxl.load_workbook(conv.DEFAULT_TEMPLATE, data_only=True)
    wb["Demographics"]["A2"] = "ZZ"
    with pytest.raises(ValueError, match="no header"):
        conv.build_columns(wb)
