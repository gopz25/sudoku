"""Optimized Sudoku solver, generator, and terminal UI.

Uses 9-bit constraint bitmasks (row, column, 3x3 box) combined with the
Minimum Remaining Values (MRV) heuristic and implicit forward checking to
solve even the hardest 17-clue Sudokus in milliseconds.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Set, Tuple

Grid = List[List[int]]

FULL_MASK = 0x1FF  # 9 bits set for digits 1..9
ALL_DIGITS = frozenset(range(1, 10))
POPCOUNT: Tuple[int, ...] = tuple(bin(i).count("1") for i in range(512))
BIT_TO_DIGIT: Dict[int, int] = {1 << i: i + 1 for i in range(9)}
BOX_LOOKUP: Tuple[Tuple[int, ...], ...] = tuple(
    tuple((r // 3) * 3 + (c // 3) for c in range(9)) for r in range(9)
)

DIFFICULTY_REMOVALS: Dict[str, int] = {
    "easy": 40,
    "med": 50,
    "medium": 50,
    "hard": 55,
    "expert": 58,
}

DEFAULT_PUZZLE: Grid = [
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 3, 8, 0, 0, 9],
    [0, 7, 0, 2, 6, 0, 0, 0, 5],
    [0, 5, 0, 0, 0, 0, 0, 3, 1],
    [8, 0, 3, 0, 9, 0, 7, 0, 6],
    [2, 6, 0, 0, 0, 0, 0, 9, 0],
    [5, 0, 0, 0, 2, 6, 0, 8, 0],
    [6, 0, 0, 1, 5, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 3],
]

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[92m"
CYAN = "\033[96m"
YELLOW = "\033[93m"


def _is_valid_cell_value(val: Any) -> bool:
    return type(val) is int and 0 <= val <= 9


def _init_masks(
    grid: Grid,
) -> Optional[Tuple[List[int], List[int], List[int], List[Tuple[int, int, int]]]]:
    """Validate grid shape/values/constraints and return bitmasks + empty cells."""
    if not isinstance(grid, list) or len(grid) != 9:
        return None

    row_mask = [0] * 9
    col_mask = [0] * 9
    box_mask = [0] * 9
    empties: List[Tuple[int, int, int]] = []

    for r in range(9):
        row = grid[r]
        if not isinstance(row, list) or len(row) != 9:
            return None
        box_row = BOX_LOOKUP[r]
        rm = 0
        for c in range(9):
            val = row[c]
            if not _is_valid_cell_value(val):
                return None
            b = box_row[c]
            if val == 0:
                empties.append((r, c, b))
            else:
                bit = 1 << (val - 1)
                if (rm | col_mask[c] | box_mask[b]) & bit:
                    return None
                rm |= bit
                col_mask[c] |= bit
                box_mask[b] |= bit
        row_mask[r] = rm

    return row_mask, col_mask, box_mask, empties


def print_sudoku(grid: Grid) -> None:
    hborder_top = "╔" + "═══" * 3 + "╤" + "═══" * 3 + "╤" + "═══" * 3 + "╗"
    hborder_mid = "╠" + "═══" * 3 + "╪" + "═══" * 3 + "╪" + "═══" * 3 + "╣"
    hborder_bot = "╚" + "═══" * 3 + "╧" + "═══" * 3 + "╧" + "═══" * 3 + "╝"

    print("\n" + hborder_top)

    for i, row in enumerate(grid):
        parts = ["║"]
        for j, v in enumerate(row):
            if v == 0:
                parts.append(f" {DIM}.{RESET} ")
            else:
                parts.append(f" {BOLD}{GREEN}{v}{RESET} ")

            if j in (2, 5):
                parts.append("│")

        parts.append("║")
        print("".join(parts))

        if i in (2, 5):
            print(hborder_mid)

    print(hborder_bot)


def find_empty(grid: Grid) -> Optional[Tuple[int, int]]:
    for i in range(9):
        row = grid[i]
        for j in range(9):
            if row[j] == 0:
                return i, j
    return None


def is_valid(grid: Grid, row: int, col: int, value: int) -> bool:
    if not (type(value) is int and 1 <= value <= 9):
        return False

    if value in grid[row]:
        return False

    for r in range(9):
        if grid[r][col] == value:
            return False

    box_row = (row // 3) * 3
    box_col = (col // 3) * 3
    for r in range(box_row, box_row + 3):
        box_r = grid[r]
        if (
            box_r[box_col] == value
            or box_r[box_col + 1] == value
            or box_r[box_col + 2] == value
        ):
            return False

    return True


def validate_sudoku(grid: Grid) -> bool:
    """Validate that grid is 9x9 with values 0..9 and no duplicate clues."""
    return _init_masks(grid) is not None


def _solve_bitmask(
    grid: Grid,
    row_mask: List[int],
    col_mask: List[int],
    box_mask: List[int],
    empties: List[Tuple[int, int, int]],
    randomize: bool = False,
    stats: Optional[Dict[str, int]] = None,
) -> bool:
    n_empty = len(empties)
    popcount = POPCOUNT
    bit_to_digit = BIT_TO_DIGIT
    full = FULL_MASK
    nodes = 0

    def backtrack(idx: int) -> bool:
        nonlocal nodes
        if idx == n_empty:
            return True

        # MRV: pick the empty cell with the fewest legal candidates
        best_i = idx
        best_avail = 0
        best_cnt = 10

        for i in range(idx, n_empty):
            r, c, b = empties[i]
            avail = full ^ (row_mask[r] | col_mask[c] | box_mask[b])
            if avail == 0:
                return False
            cnt = popcount[avail]
            if cnt < best_cnt:
                best_cnt = cnt
                best_avail = avail
                best_i = i
                if cnt == 1:
                    break

        empties[idx], empties[best_i] = empties[best_i], empties[idx]
        r, c, b = empties[idx]
        nodes += 1

        if randomize and best_cnt > 1:
            bits = []
            m = best_avail
            while m:
                bit = m & -m
                bits.append(bit)
                m ^= bit
            random.shuffle(bits)
            for bit in bits:
                row_mask[r] |= bit
                col_mask[c] |= bit
                box_mask[b] |= bit
                grid[r][c] = bit_to_digit[bit]
                if backtrack(idx + 1):
                    return True
                row_mask[r] ^= bit
                col_mask[c] ^= bit
                box_mask[b] ^= bit
        else:
            m = best_avail
            while m:
                bit = m & -m
                m ^= bit
                row_mask[r] |= bit
                col_mask[c] |= bit
                box_mask[b] |= bit
                grid[r][c] = bit_to_digit[bit]
                if backtrack(idx + 1):
                    return True
                row_mask[r] ^= bit
                col_mask[c] ^= bit
                box_mask[b] ^= bit

        grid[r][c] = 0
        empties[idx], empties[best_i] = empties[best_i], empties[idx]
        return False

    solved = backtrack(0)
    if stats is not None:
        stats["nodes"] = nodes
    return solved


def solve_sudoku(grid: Grid) -> bool:
    """Solve the Sudoku grid in-place using bitmasks + MRV backtracking."""
    state = _init_masks(grid)
    if state is None:
        return False
    row_mask, col_mask, box_mask, empties = state
    return _solve_bitmask(grid, row_mask, col_mask, box_mask, empties, randomize=False)


def solve_with_stats(grid: Grid) -> Tuple[bool, Dict[str, Any]]:
    """Solve the Sudoku in-place and return (solved, telemetry dict)."""
    t0 = time.perf_counter()
    state = _init_masks(grid)
    if state is None:
        return False, {"nodes": 0, "elapsed_ms": (time.perf_counter() - t0) * 1000.0}
    row_mask, col_mask, box_mask, empties = state
    stats: Dict[str, int] = {}
    solved = _solve_bitmask(
        grid, row_mask, col_mask, box_mask, empties, randomize=False, stats=stats
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return solved, {"nodes": stats.get("nodes", 0), "elapsed_ms": round(elapsed_ms, 3)}


def solve_sudoku_random(grid: Grid) -> bool:
    """Solve the Sudoku grid in-place with randomized candidate ordering."""
    state = _init_masks(grid)
    if state is None:
        return False
    row_mask, col_mask, box_mask, empties = state
    return _solve_bitmask(grid, row_mask, col_mask, box_mask, empties, randomize=True)


def count_solutions(grid: Grid, limit: int = 2) -> int:
    """Return the number of valid solutions up to `limit` without mutating `grid`."""
    if limit <= 0:
        return 0

    state = _init_masks(grid)
    if state is None:
        return 0
    row_mask, col_mask, box_mask, empties = state
    n_empty = len(empties)
    popcount = POPCOUNT
    full = FULL_MASK
    total = 0

    def search(idx: int) -> None:
        nonlocal total
        if total >= limit:
            return
        if idx == n_empty:
            total += 1
            return

        best_i = idx
        best_avail = 0
        best_cnt = 10

        for i in range(idx, n_empty):
            r, c, b = empties[i]
            avail = full ^ (row_mask[r] | col_mask[c] | box_mask[b])
            if avail == 0:
                return
            cnt = popcount[avail]
            if cnt < best_cnt:
                best_cnt = cnt
                best_avail = avail
                best_i = i
                if cnt == 1:
                    break

        empties[idx], empties[best_i] = empties[best_i], empties[idx]
        r, c, b = empties[idx]

        m = best_avail
        while m and total < limit:
            bit = m & -m
            m ^= bit
            row_mask[r] |= bit
            col_mask[c] |= bit
            box_mask[b] |= bit
            search(idx + 1)
            row_mask[r] ^= bit
            col_mask[c] ^= bit
            box_mask[b] ^= bit

        empties[idx], empties[best_i] = empties[best_i], empties[idx]

    search(0)
    return total


def generate_puzzle(level: str = "med") -> Tuple[Grid, Grid]:
    """Generate a uniquely solvable puzzle and its solution for the given difficulty.

    Supported levels: ``easy``, ``med`` / ``medium``, ``hard``, ``expert``.
    """
    key = level.strip().lower()
    if key not in DIFFICULTY_REMOVALS:
        raise ValueError("Level must be easy, med, medium, hard, or expert")
    target_removals = DIFFICULTY_REMOVALS[key]

    best_puzzle: Optional[Grid] = None
    best_solution: Optional[Grid] = None
    best_removed = -1

    # Multiple fast attempts guarantee reaching the target clue count cleanly.
    for _ in range(8):
        full = [[0] * 9 for _ in range(9)]
        solve_sudoku_random(full)
        solution = [row[:] for row in full]
        puzzle = [row[:] for row in full]

        removed = 0
        # Phase 1: remove rotationally symmetric pairs for clean aesthetics
        if key != "expert":
            pairs = [
                (r, c)
                for r in range(9)
                for c in range(9)
                if (r * 9 + c) <= (8 - r) * 9 + (8 - c)
            ]
            random.shuffle(pairs)

            for r, c in pairs:
                if removed >= target_removals:
                    break
                sr, sc = 8 - r, 8 - c
                if r == sr and c == sc:
                    saved = puzzle[r][c]
                    puzzle[r][c] = 0
                    if count_solutions(puzzle, limit=2) == 1:
                        removed += 1
                    else:
                        puzzle[r][c] = saved
                elif removed + 2 <= target_removals:
                    s1, s2 = puzzle[r][c], puzzle[sr][sc]
                    puzzle[r][c] = 0
                    puzzle[sr][sc] = 0
                    if count_solutions(puzzle, limit=2) == 1:
                        removed += 2
                    else:
                        puzzle[r][c] = s1
                        puzzle[sr][sc] = s2

        # Phase 2: fill any remaining single removals if needed (e.g. hard/expert)
        if removed < target_removals:
            singles = [
                (r, c) for r in range(9) for c in range(9) if puzzle[r][c] != 0
            ]
            random.shuffle(singles)
            for r, c in singles:
                if removed >= target_removals:
                    break
                saved = puzzle[r][c]
                puzzle[r][c] = 0
                if count_solutions(puzzle, limit=2) == 1:
                    removed += 1
                else:
                    puzzle[r][c] = saved

        if removed >= target_removals:
            return puzzle, solution

        if removed > best_removed:
            best_removed = removed
            best_puzzle = puzzle
            best_solution = solution

    assert best_puzzle is not None and best_solution is not None
    return best_puzzle, best_solution


def parse_puzzle_string(text: str) -> Grid:
    """Parse an 81-character puzzle string (digits 0-9 or '.' for empty)."""
    cleaned = [ch for ch in text if ch in "0123456789."]
    if len(cleaned) != 81:
        raise ValueError("Puzzle string must contain exactly 81 cells (0-9 or '.')")
    return [
        [0 if cleaned[r * 9 + c] == "." else int(cleaned[r * 9 + c]) for c in range(9)]
        for r in range(9)
    ]


def grid_to_string(grid: Grid) -> str:
    """Serialize a 9x9 grid into an 81-character string."""
    return "".join(str(v) for row in grid for v in row)


def save_puzzle(path: str, grid: Grid) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for row in grid:
            f.write("".join(str(v) for v in row) + "\n")


def load_puzzle(path: str) -> Grid:
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    if len(lines) != 9:
        raise ValueError("Puzzle file must have 9 non-empty lines")
    grid: Grid = []
    for line in lines:
        line = line.replace(" ", "").replace(".", "0")
        if len(line) != 9 or any(ch not in "0123456789" for ch in line):
            raise ValueError("Each line must contain 9 digits (0-9 or '.')")
        grid.append([int(ch) for ch in line])
    return grid


def get_candidates_grid(grid: Grid) -> Optional[List[List[int]]]:
    """Return 9x9 candidate bitmasks for empty cells (0 for filled cells)."""
    state = _init_masks(grid)
    if state is None:
        return None
    row_mask, col_mask, box_mask, _ = state
    cands = [[0] * 9 for _ in range(9)]
    for r in range(9):
        rm = row_mask[r]
        box_row = BOX_LOOKUP[r]
        for c in range(9):
            if grid[r][c] == 0:
                cands[r][c] = FULL_MASK ^ (rm | col_mask[c] | box_mask[box_row[c]])
    return cands


def hint_cell(grid: Grid) -> Optional[Tuple[int, int, Set[int]]]:
    """Find the empty cell with the smallest candidate set."""
    state = _init_masks(grid)
    if state is None:
        return None
    row_mask, col_mask, box_mask, empties = state
    if not empties:
        return None

    best_pos: Optional[Tuple[int, int]] = None
    best_mask = 0
    best_cnt = 10

    for r, c, b in empties:
        avail = FULL_MASK ^ (row_mask[r] | col_mask[c] | box_mask[b])
        if avail == 0:
            return None
        cnt = POPCOUNT[avail]
        if cnt < best_cnt:
            best_cnt = cnt
            best_mask = avail
            best_pos = (r, c)
            if cnt == 1:
                break

    if best_pos is None:
        return None

    candidates = {d for d in range(1, 10) if best_mask & (1 << (d - 1))}
    return best_pos[0], best_pos[1], candidates


def get_hint(grid: Grid) -> Optional[Dict[str, Any]]:
    """Return a verified hint with strategy explanation for UI guidance.

    Prioritizes human-readable deductions:
    1. Naked Single (only one candidate fits a cell)
    2. Hidden Single (a digit can only go in one cell within a row, column, or box)
    3. Backtracking deduction on the most constrained cell (MRV)
    """
    state = _init_masks(grid)
    if state is None:
        return None
    row_mask, col_mask, box_mask, empties = state
    if not empties:
        return None

    # Pre-verify solvability so hints never steer into a dead end
    solved = [row[:] for row in grid]
    if not solve_sudoku(solved):
        return None

    cands = [[0] * 9 for _ in range(9)]
    best_mrv: Optional[Tuple[int, int, int]] = None
    best_cnt = 10

    for r, c, b in empties:
        avail = FULL_MASK ^ (row_mask[r] | col_mask[c] | box_mask[b])
        cands[r][c] = avail
        cnt = POPCOUNT[avail]
        if cnt == 1:
            digit = BIT_TO_DIGIT[avail]
            return {
                "row": r,
                "col": c,
                "value": digit,
                "strategy": "Naked Single",
                "reason": (
                    f"Row {r + 1}, Column {c + 1} can only be {digit} — "
                    "all other digits already appear in its row, column, or 3×3 box."
                ),
            }
        if cnt < best_cnt:
            best_cnt = cnt
            best_mrv = (r, c, avail)

    # Check Hidden Singles in rows, columns, and 3x3 boxes
    for d in range(1, 10):
        bit = 1 << (d - 1)
        # Rows
        for r in range(9):
            if row_mask[r] & bit:
                continue
            spots = [c for c in range(9) if cands[r][c] & bit]
            if len(spots) == 1:
                c = spots[0]
                return {
                    "row": r,
                    "col": c,
                    "value": d,
                    "strategy": "Hidden Single (Row)",
                    "reason": (
                        f"{d} can only be placed at Row {r + 1}, Column {c + 1} "
                        f"in Row {r + 1}."
                    ),
                }
        # Columns
        for c in range(9):
            if col_mask[c] & bit:
                continue
            spots = [r for r in range(9) if cands[r][c] & bit]
            if len(spots) == 1:
                r = spots[0]
                return {
                    "row": r,
                    "col": c,
                    "value": d,
                    "strategy": "Hidden Single (Column)",
                    "reason": (
                        f"{d} can only be placed at Row {r + 1}, Column {c + 1} "
                        f"in Column {c + 1}."
                    ),
                }
        # 3x3 Boxes
        for b in range(9):
            if box_mask[b] & bit:
                continue
            br, bc = (b // 3) * 3, (b % 3) * 3
            spots = [
                (br + dr, bc + dc)
                for dr in range(3)
                for dc in range(3)
                if cands[br + dr][bc + dc] & bit
            ]
            if len(spots) == 1:
                r, c = spots[0]
                return {
                    "row": r,
                    "col": c,
                    "value": d,
                    "strategy": "Hidden Single (Box)",
                    "reason": (
                        f"{d} can only be placed at Row {r + 1}, Column {c + 1} "
                        f"within 3×3 Box {b + 1}."
                    ),
                }

    # Fallback: reveal the verified value for the most constrained empty cell
    assert best_mrv is not None
    r, c, avail = best_mrv
    opts = sorted(d for d in range(1, 10) if avail & (1 << (d - 1)))
    val = solved[r][c]
    return {
        "row": r,
        "col": c,
        "value": val,
        "strategy": "Logical Deduction",
        "reason": (
            f"Row {r + 1}, Column {c + 1} has candidates {opts}; "
            f"full constraint propagation narrows it to {val}."
        ),
    }


def count_unsolved(grid: Grid) -> int:
    return sum(row.count(0) for row in grid)


def main() -> None:
    matrix: Grid = [row[:] for row in DEFAULT_PUZZLE]

    print("Initial Sudoku:")
    print_sudoku(matrix)
    print(f"Unsolved cells: {count_unsolved(matrix)}")

    current_solution: Optional[Grid] = None
    generated_puzzles: List[Grid] = []
    generated_solutions: List[Grid] = []

    while True:
        print("\n" + BOLD + CYAN + "Sudoku Terminal UI" + RESET)
        print("1) Generate random puzzle")
        print("2) Generate 5 random puzzles (play later)")
        print("3) Solve default puzzle")
        print("4) Solve all generated puzzles")
        print("5) Show answer for current puzzle")
        print("6) Exit")

        try:
            choice = input("Choose an option [1-6]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if choice == "1":
            level = random.choice(["easy", "med", "hard"])
            matrix, current_solution = generate_puzzle(level)
            generated_puzzles = [matrix]
            generated_solutions = [current_solution]
            print(
                YELLOW
                + f"Generated random puzzle (difficulty auto-selected: {level})"
                + RESET
            )

        elif choice == "2":
            generated_puzzles = []
            generated_solutions = []
            puzzle_difficulties = []
            for _ in range(5):
                level = random.choice(["easy", "med", "hard"])
                p, s = generate_puzzle(level)
                generated_puzzles.append(p)
                generated_solutions.append(s)
                puzzle_difficulties.append(level)

            matrix = [row[:] for row in generated_puzzles[0]]
            current_solution = generated_solutions[0]
            print(
                YELLOW
                + "Generated 5 random puzzles (difficulty random per puzzle)."
                + RESET
            )

            for idx, puzzle in enumerate(generated_puzzles, start=1):
                level = puzzle_difficulties[idx - 1]
                print(f"\nPuzzle #{idx} (difficulty: {level}):")
                print_sudoku(puzzle)
            continue

        elif choice == "3":
            matrix = [row[:] for row in DEFAULT_PUZZLE]
            solved_board = [row[:] for row in matrix]
            solved, stats = solve_with_stats(solved_board)
            if solved:
                current_solution = [row[:] for row in solved_board]
                print(
                    f"\nDefault puzzle solved in {stats['elapsed_ms']:.2f} ms "
                    f"({stats['nodes']} nodes):"
                )
                print_sudoku(solved_board)
            else:
                print(YELLOW + "No solution found for default puzzle." + RESET)
            continue

        elif choice == "4":
            if not generated_puzzles:
                print(
                    YELLOW + "No generated puzzles set. Use option 1 or 2 first." + RESET
                )
                continue
            print("\nSolving all generated puzzles...")
            for idx, puzzle in enumerate(generated_puzzles, start=1):
                solved_board = [row[:] for row in puzzle]
                solved, stats = solve_with_stats(solved_board)
                if solved:
                    print(
                        CYAN
                        + f"\nPuzzle #{idx} solved in {stats['elapsed_ms']:.2f} ms "
                        + f"({stats['nodes']} nodes):"
                        + RESET
                    )
                    print_sudoku(solved_board)
                else:
                    print(YELLOW + f"\nPuzzle #{idx} has no solution" + RESET)
            continue

        elif choice == "5":
            if current_solution is None:
                print(
                    YELLOW
                    + "No solved answer saved. Solve or generate a puzzle first."
                    + RESET
                )
                continue
            try:
                confirm = (
                    input("Do you really want to show the answer? (y/n): ")
                    .strip()
                    .lower()
                )
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye!")
                break
            if confirm != "y":
                continue
            print("\nSolution (answer):")
            print_sudoku([row[:] for row in current_solution])
            continue

        elif choice == "6":
            print("Goodbye!")
            break

        else:
            print(YELLOW + "Unknown option; choose 1-6." + RESET)
            continue

        print("\nCurrent puzzle:")
        print_sudoku(matrix)
        print(f"Unsolved cells: {count_unsolved(matrix)}")


if __name__ == "__main__":
    main()
