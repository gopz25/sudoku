"""Flask web application for the optimized Sudoku solver and interactive UI."""

from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional, Tuple

from flask import Flask, jsonify, render_template, request

from sudoku_solver import (
    DEFAULT_PUZZLE,
    DIFFICULTY_REMOVALS,
    Grid,
    count_solutions,
    count_unsolved,
    generate_puzzle,
    get_hint,
    grid_to_string,
    parse_puzzle_string,
    solve_with_stats,
    validate_sudoku,
)

app = Flask(__name__, template_folder="templates", static_folder="static")


def _parse_grid_payload(body: Any) -> Tuple[Optional[Grid], Optional[str]]:
    """Validate and extract a 9x9 integer grid (values 0..9) from a JSON body."""
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"
    grid = body.get("grid")
    if not isinstance(grid, list) or len(grid) != 9:
        return None, "Grid must be a 9x9 array"

    cleaned: Grid = []
    for row in grid:
        if not isinstance(row, list) or len(row) != 9:
            return None, "Each row in grid must be an array of length 9"
        clean_row: List[int] = []
        for val in row:
            if type(val) is not int or not (0 <= val <= 9):
                return None, "Each cell value must be an integer between 0 and 9"
            clean_row.append(val)
        cleaned.append(clean_row)
    return cleaned, None


def _find_conflicts(grid: Grid) -> List[List[int]]:
    """Return sorted [row, col] coordinates of cells violating Sudoku constraints."""
    bad = set()
    # Rows
    for r in range(9):
        seen: Dict[int, List[int]] = {}
        for c in range(9):
            v = grid[r][c]
            if v != 0:
                seen.setdefault(v, []).append(c)
        for cols in seen.values():
            if len(cols) > 1:
                for c in cols:
                    bad.add((r, c))
    # Columns
    for c in range(9):
        seen = {}
        for r in range(9):
            v = grid[r][c]
            if v != 0:
                seen.setdefault(v, []).append(r)
        for rows in seen.values():
            if len(rows) > 1:
                for r in rows:
                    bad.add((r, c))
    # 3x3 Boxes
    for br in range(0, 9, 3):
        for bc in range(0, 9, 3):
            seen_box: Dict[int, List[Tuple[int, int]]] = {}
            for r in range(br, br + 3):
                for c in range(bc, bc + 3):
                    v = grid[r][c]
                    if v != 0:
                        seen_box.setdefault(v, []).append((r, c))
            for coords in seen_box.values():
                if len(coords) > 1:
                    bad.update(coords)

    return [[r, c] for r, c in sorted(bad)]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/example", methods=["GET"])
def api_example():
    return jsonify(
        ok=True,
        puzzle=[row[:] for row in DEFAULT_PUZZLE],
        unsolved=count_unsolved(DEFAULT_PUZZLE),
        puzzle_string=grid_to_string(DEFAULT_PUZZLE),
    )


@app.route("/api/generate", methods=["POST"])
def api_generate():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify(ok=False, error="Request body must be a JSON object"), 400

    difficulty = str(body.get("difficulty", "medium")).strip().lower()
    if difficulty not in DIFFICULTY_REMOVALS:
        return (
            jsonify(
                ok=False,
                error="Difficulty must be easy, medium, hard, or expert",
            ),
            400,
        )

    t0 = time.perf_counter()
    puzzle, solution = generate_puzzle(difficulty)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    unsolved = count_unsolved(puzzle)

    return jsonify(
        ok=True,
        difficulty="medium" if difficulty == "med" else difficulty,
        puzzle=puzzle,
        solution=solution,
        clues=81 - unsolved,
        unsolved=unsolved,
        elapsed_ms=elapsed_ms,
        puzzle_string=grid_to_string(puzzle),
    )


@app.route("/api/solve", methods=["POST"])
def api_solve():
    body = request.get_json(silent=True)
    grid, err = _parse_grid_payload(body)
    if err or grid is None:
        return jsonify(ok=False, error=err or "Invalid request"), 400

    if not validate_sudoku(grid):
        return (
            jsonify(
                ok=False,
                error="Invalid Sudoku: conflicting digits found",
                conflicts=_find_conflicts(grid),
            ),
            400,
        )

    solving = [row[:] for row in grid]
    solved, stats = solve_with_stats(solving)
    if not solved:
        return jsonify(ok=False, error="No solution exists for this Sudoku"), 400

    return jsonify(
        ok=True,
        solution=solving,
        unsolved_initial=count_unsolved(grid),
        unsolved_final=count_unsolved(solving),
        elapsed_ms=stats["elapsed_ms"],
        nodes=stats["nodes"],
        solution_string=grid_to_string(solving),
    )


@app.route("/api/hint", methods=["POST"])
def api_hint():
    body = request.get_json(silent=True)
    grid, err = _parse_grid_payload(body)
    if err or grid is None:
        return jsonify(ok=False, error=err or "Invalid request"), 400

    if not validate_sudoku(grid):
        return (
            jsonify(
                ok=False,
                error="Resolve highlighted conflicts before requesting a hint",
                conflicts=_find_conflicts(grid),
            ),
            400,
        )

    if count_unsolved(grid) == 0:
        return jsonify(ok=False, error="Puzzle is already solved"), 400

    hint = get_hint(grid)
    if hint is None:
        return jsonify(ok=False, error="Current board state has no valid solution"), 400

    return jsonify(ok=True, hint=hint)


@app.route("/api/validate", methods=["POST"])
def api_validate():
    body = request.get_json(silent=True)
    grid, err = _parse_grid_payload(body)
    if err or grid is None:
        return jsonify(ok=False, error=err or "Invalid request"), 400

    conflicts = _find_conflicts(grid)
    valid = len(conflicts) == 0
    unsolved = count_unsolved(grid)
    solvable = False
    unique = False
    if valid:
        solutions = count_solutions(grid, limit=2)
        solvable = solutions >= 1
        unique = solutions == 1

    return jsonify(
        ok=True,
        valid=valid,
        conflicts=conflicts,
        unsolved=unsolved,
        solved=valid and unsolved == 0,
        solvable=solvable,
        unique=unique,
    )


@app.route("/api/import", methods=["POST"])
def api_import():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("puzzle"), str):
        return jsonify(ok=False, error="Provide a 'puzzle' string of 81 cells"), 400

    try:
        grid = parse_puzzle_string(body["puzzle"])
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400

    conflicts = _find_conflicts(grid)
    return jsonify(
        ok=True,
        puzzle=grid,
        valid=len(conflicts) == 0,
        conflicts=conflicts,
        unsolved=count_unsolved(grid),
        puzzle_string=grid_to_string(grid),
    )


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug)
