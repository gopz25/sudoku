# Sudoku Studio

High-performance Sudoku solver, generator, and interactive multi-theme web UI in Python and C.

## Highlights

- **Bitmask + MRV Solver** (Python & C11): Tracks row, column, and 3×3 box constraints with 9-bit masks and branches on the Minimum Remaining Values (MRV) cell with implicit forward checking.
- **Unique Puzzle Generator**: Generates uniquely solvable puzzles across four difficulty tiers (`easy`, `medium`, `hard`, `expert`) with rotational symmetry.
- **Interactive Web UI** (`sudoku_web.py`):
  - **4 Curated Visual Themes**: *Editorial Paper*, *Nordic Studio*, *Kintsugi Ink* (dark), and *Botanical Sage*.
  - **Play & Solver Modes**: Timer, mistake tracking, undo/redo, pencil marks (Notes + Auto-Notes), smart hints with strategy explanations (*Naked Single*, *Hidden Single*, *Logical Deduction*), real-time conflict checking, keyboard navigation, and 81-character import/export.

## Quick Start

### Python Terminal UI

```bash
python3 sudoku_solver.py
```

### C Solver

```bash
gcc -std=c11 -O3 -Wall -Wextra sudoku_solver.c -o sudoku_solver
./sudoku_solver
# Or pass any 81-character puzzle string (0 or . for empty):
./sudoku_solver "800000000003600000070090200050007000000045700000100030001000068008500010090000400"
```

### Web UI

```bash
pip install -r requirements.txt
python3 sudoku_web.py
```

Open `http://127.0.0.1:5000` in your browser. Set `HOST`, `PORT`, or `FLASK_DEBUG=1` via environment variables as needed.

### Tests

```bash
pytest -q
```
