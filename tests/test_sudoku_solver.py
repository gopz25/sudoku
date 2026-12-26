import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from sudoku_solver import (
    DEFAULT_PUZZLE,
    count_solutions,
    count_unsolved,
    generate_puzzle,
    get_hint,
    grid_to_string,
    hint_cell,
    load_puzzle,
    parse_puzzle_string,
    save_puzzle,
    solve_sudoku,
    solve_with_stats,
    validate_sudoku,
)

VALID_GRID = [
    [5, 3, 0, 0, 7, 0, 0, 0, 0],
    [6, 0, 0, 1, 9, 5, 0, 0, 0],
    [0, 9, 8, 0, 0, 0, 0, 6, 0],
    [8, 0, 0, 0, 6, 0, 0, 0, 3],
    [4, 0, 0, 8, 0, 3, 0, 0, 1],
    [7, 0, 0, 0, 2, 0, 0, 0, 6],
    [0, 6, 0, 0, 0, 0, 2, 8, 0],
    [0, 0, 0, 4, 1, 9, 0, 0, 5],
    [0, 0, 0, 0, 8, 0, 0, 7, 9],
]

EXPECTED_SOLVED = [
    [5, 3, 4, 6, 7, 8, 9, 1, 2],
    [6, 7, 2, 1, 9, 5, 3, 4, 8],
    [1, 9, 8, 3, 4, 2, 5, 6, 7],
    [8, 5, 9, 7, 6, 1, 4, 2, 3],
    [4, 2, 6, 8, 5, 3, 7, 9, 1],
    [7, 1, 3, 9, 2, 4, 8, 5, 6],
    [9, 6, 1, 5, 3, 7, 2, 8, 4],
    [2, 8, 7, 4, 1, 9, 6, 3, 5],
    [3, 4, 5, 2, 8, 6, 1, 7, 9],
]

# Arto Inkala's famous "World's Hardest Sudoku" (2012)
HARDEST_GRID = [
    [8, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 3, 6, 0, 0, 0, 0, 0],
    [0, 7, 0, 0, 9, 0, 2, 0, 0],
    [0, 5, 0, 0, 0, 7, 0, 0, 0],
    [0, 0, 0, 0, 4, 5, 7, 0, 0],
    [0, 0, 0, 1, 0, 0, 0, 3, 0],
    [0, 0, 1, 0, 0, 0, 0, 6, 8],
    [0, 0, 8, 5, 0, 0, 0, 1, 0],
    [0, 9, 0, 0, 0, 0, 4, 0, 0],
]

INVALID_ROW = [[5, 5, 1, 0, 0, 0, 0, 0, 0]] + [[0] * 9 for _ in range(8)]

INVALID_COL = [
    [5, 0, 0, 0, 0, 0, 0, 0, 0],
    [5, 0, 0, 0, 0, 0, 0, 0, 0],
] + [[0] * 9 for _ in range(7)]

INVALID_BOX = [
    [1, 2, 3, 0, 0, 0, 0, 0, 0],
    [4, 1, 6, 0, 0, 0, 0, 0, 0],
    [7, 8, 9, 0, 0, 0, 0, 0, 0],
] + [[0] * 9 for _ in range(6)]

# Locally valid (no duplicate clues), but cell (0, 8) has 0 candidates (1-8 in row 0, 9 in col 8)
UNSOLVABLE_GRID = [
    [1, 2, 3, 4, 5, 6, 7, 8, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 9],
] + [[0] * 9 for _ in range(7)]


def test_validate_sudoku_valid():
    assert validate_sudoku(VALID_GRID)


def test_validate_sudoku_invalid_row():
    assert not validate_sudoku(INVALID_ROW)


def test_validate_sudoku_invalid_col():
    assert not validate_sudoku(INVALID_COL)


def test_validate_sudoku_invalid_box():
    assert not validate_sudoku(INVALID_BOX)


def test_validate_sudoku_rejects_bad_shape_and_values():
    assert not validate_sudoku([[0] * 8 for _ in range(9)])
    bad_val = [r[:] for r in VALID_GRID]
    bad_val[0][2] = 10
    assert not validate_sudoku(bad_val)
    bad_neg = [r[:] for r in VALID_GRID]
    bad_neg[0][2] = -1
    assert not validate_sudoku(bad_neg)
    bad_bool = [r[:] for r in VALID_GRID]
    bad_bool[0][2] = True  # type: ignore[assignment]
    assert not validate_sudoku(bad_bool)


def test_solve_sudoku_completes_with_valid_solution():
    grid = [row.copy() for row in VALID_GRID]
    assert solve_sudoku(grid)
    assert grid == EXPECTED_SOLVED


def test_solve_sudoku_hardest_puzzle():
    grid = [row.copy() for row in HARDEST_GRID]
    solved, stats = solve_with_stats(grid)
    assert solved
    assert validate_sudoku(grid)
    assert count_unsolved(grid) == 0
    assert stats["nodes"] > 0
    assert stats["elapsed_ms"] >= 0


def test_solve_sudoku_rejects_invalid_and_unsolvable():
    bad = [row.copy() for row in INVALID_ROW]
    assert not solve_sudoku(bad)
    unsolvable = [row.copy() for row in UNSOLVABLE_GRID]
    assert not solve_sudoku(unsolvable)


def test_count_solutions_non_mutating():
    snap = [row.copy() for row in VALID_GRID]
    assert count_solutions(snap, limit=2) == 1
    assert snap == VALID_GRID

    empty = [[0] * 9 for _ in range(9)]
    assert count_solutions(empty, limit=2) == 2
    assert count_solutions(INVALID_ROW, limit=2) == 0


@pytest.mark.parametrize("level,expected_min", [("easy", 40), ("med", 50), ("hard", 55)])
def test_generate_puzzle_unique_and_matches_solution(level, expected_min):
    puzzle, solution = generate_puzzle(level)
    assert validate_sudoku(puzzle)
    assert validate_sudoku(solution)
    assert count_unsolved(solution) == 0
    assert count_unsolved(puzzle) >= expected_min - 2
    assert count_solutions(puzzle, limit=2) == 1

    solved = [row[:] for row in puzzle]
    assert solve_sudoku(solved)
    assert solved == solution


def test_generate_puzzle_invalid_level():
    with pytest.raises(ValueError):
        generate_puzzle("impossible")


def test_hint_cell_and_get_hint():
    hint_basic = hint_cell(VALID_GRID)
    assert hint_basic is not None
    r, c, cands = hint_basic
    assert VALID_GRID[r][c] == 0
    assert EXPECTED_SOLVED[r][c] in cands

    hint = get_hint(VALID_GRID)
    assert hint is not None
    assert hint["value"] == EXPECTED_SOLVED[hint["row"]][hint["col"]]
    assert hint["strategy"] in {
        "Naked Single",
        "Hidden Single (Row)",
        "Hidden Single (Column)",
        "Hidden Single (Box)",
        "Logical Deduction",
    }
    assert get_hint(EXPECTED_SOLVED) is None


def test_puzzle_string_and_file_roundtrip(tmp_path: Path):
    encoded = grid_to_string(DEFAULT_PUZZLE)
    assert len(encoded) == 81
    assert parse_puzzle_string(encoded) == DEFAULT_PUZZLE
    assert parse_puzzle_string(encoded.replace("0", ".")) == DEFAULT_PUZZLE

    file_path = tmp_path / "puzzle.txt"
    save_puzzle(str(file_path), DEFAULT_PUZZLE)
    assert load_puzzle(str(file_path)) == DEFAULT_PUZZLE


def test_count_unsolved():
    assert count_unsolved(VALID_GRID) == 51


def test_c_solver_compiles_and_solves():
    if shutil.which("gcc") is None:
        pytest.skip("gcc not available")
    repo_root = Path(__file__).resolve().parent.parent
    c_file = repo_root / "sudoku_solver.c"
    with tempfile.TemporaryDirectory() as tmpdir:
        exe = Path(tmpdir) / "sudoku_solver"
        subprocess.run(
            ["gcc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(exe)],
            check=True,
        )
        res = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
        assert "Solved:" in res.stdout
        assert "Unsolved cells after: 0" in res.stdout

        inkala_str = grid_to_string(HARDEST_GRID)
        res2 = subprocess.run([str(exe), inkala_str], check=True, capture_output=True, text=True)
        assert "Solved:" in res2.stdout
        assert "Unsolved cells after: 0" in res2.stdout


def test_web_api_endpoints():
    flask = pytest.importorskip("flask")
    assert flask is not None
    from sudoku_web import app

    client = app.test_client()

    # Home page serves HTML
    home = client.get("/")
    assert home.status_code == 200
    assert b"Sudoku Studio" in home.data

    # Solve endpoint
    resp = client.post("/api/solve", json={"grid": VALID_GRID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["solution"] == EXPECTED_SOLVED
    assert "elapsed_ms" in data and "nodes" in data

    # Malformed payloads rejected cleanly (non-list rows, bad types, out of range)
    assert client.post("/api/solve", json={"grid": [1, 2, 3, 4, 5, 6, 7, 8, 9]}).status_code == 400
    assert client.post("/api/solve", json={"grid": INVALID_ROW}).status_code == 400
    assert client.post("/api/solve", data="not json", content_type="application/json").status_code == 400

    # Generate endpoint
    gen = client.post("/api/generate", json={"difficulty": "easy"})
    assert gen.status_code == 200
    gen_data = gen.get_json()
    assert gen_data["ok"] is True
    assert validate_sudoku(gen_data["puzzle"])

    # Hint endpoint
    hint_resp = client.post("/api/hint", json={"grid": VALID_GRID})
    assert hint_resp.status_code == 200
    hint_data = hint_resp.get_json()
    assert hint_data["ok"] is True
    assert hint_data["hint"]["value"] == EXPECTED_SOLVED[hint_data["hint"]["row"]][hint_data["hint"]["col"]]

    # Validate endpoint
    val_resp = client.post("/api/validate", json={"grid": INVALID_ROW})
    assert val_resp.status_code == 200
    val_data = val_resp.get_json()
    assert val_data["valid"] is False
    assert [0, 0] in val_data["conflicts"] and [0, 1] in val_data["conflicts"]

    # Import endpoint
    imp_resp = client.post("/api/import", json={"puzzle": grid_to_string(DEFAULT_PUZZLE)})
    assert imp_resp.status_code == 200
    assert imp_resp.get_json()["puzzle"] == DEFAULT_PUZZLE
