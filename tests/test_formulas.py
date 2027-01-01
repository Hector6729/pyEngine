import pytest

from pyengine.core import DataGrid, History
from pyengine.core.formulas import Sheet, cell_name, column_name, show, split_ref


def result(formula, **cells):
    return show(Sheet({**cells, "Z1": formula}, rows=20000, columns=26).value("Z1"))


@pytest.mark.parametrize("formula, shown", [
    ("=1+2*3", "7"), ("=(1+2)*3", "9"), ("=2^3^2", "64"), ("=-2^2", "4"), ("=--3", "3"),
    ("=SUM(A1:A3)", "6"), ("=sum(a1:a3, 4)", "10"), ("=AVERAGE(A1:A3)", "2"),
    ("=MIN(A1:A3)", "1"), ("=MAX(A1:A3)", "3"), ("=COUNT(A1:A4)", "3"),
    ("=SUM(A3:A1)", "6"), ("=A1+B9", "1"), ('=IF(A1>0,"yes",1/0)', "yes"),
    ("=ROUND(2/3,2)", "0.67"), ("=ABS(0-4)", "4"), ("=A2=2", "TRUE"),
    ("=1/0", "#DIV/0!"), ("=A4+1", "#VALUE!"), ("=NOPE(1)", "#NAME?"), ("=hello", "#NAME?"),
    ("=1+", "#ERROR!"), ("=1 2", "#ERROR!"), ("=__import__('os')", "#ERROR!"),
    ("=10^999", "#NUM!"), ("=(0-8)^(1/3)", "#NUM!"), ("=A99999", "#REF!"),
    ("=" + "(" * 200 + "1" + ")" * 200, "#ERROR!"),
])
def test_formulas(formula, shown):
    assert result(formula, A1="1", A2="2", A3="3", A4="words") == shown


def test_plain_text_and_numbers():
    sheet = Sheet({"A1": "nan", "A2": " 4 ", "A3": "hi"})
    assert [sheet.value(r) for r in ("A1", "A2", "A3", "A4")] == ["nan", 4.0, "hi", None]


def test_cycles_are_reported_and_spread():
    sheet = Sheet({"A1": "=B1", "B1": "=A1", "C1": "=C1", "D1": "=A1+1", "E1": "=SUM(E1:E3)"})
    assert {sheet.value(r) for r in ("D1", "A1", "B1", "C1", "E1")} == {"#CIRC!"}


def test_long_chain_does_not_crash():
    cells = {f"A{n}": f"=A{n - 1}+1" for n in range(2, 5001)}
    assert Sheet({**cells, "A1": "1"}).value("A5000") == 5000


def test_shared_dependency_is_not_a_cycle():
    sheet = Sheet({"A1": "=B1+C1", "B1": "=D1", "C1": "=D1", "D1": "2"})
    assert sheet.value("A1") == 4


def test_names():
    assert (column_name(0), column_name(26), cell_name(2, 1)) == ("A", "AA", "B3")
    assert split_ref("AA10") == (9, 26)
    for bad in ("a1", "A0", "1A", "AAA1", "A99999"):
        with pytest.raises(ValueError):
            split_ref(bad)


def test_datagrid_updates_and_undoes():
    grid, history, edits = DataGrid(), History(), []
    grid.edited.connect(edits.append)
    grid.set("A1", "2")
    grid.set("A2", "=A1*5")
    assert grid.value("A2") == 10
    history.set(grid, "cells", {**grid.cells, "A1": "3"})
    assert grid.value("A2") == 15
    history.undo()
    assert grid.value("A2") == 10 and edits == ["A1", "A2"]
    with pytest.raises(TypeError):
        grid.cells["A1"] = "9"
    with pytest.raises(ValueError):
        grid.set("Z1", "x")
    with pytest.raises(ValueError):
        grid.rows = 0
