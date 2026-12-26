(() => {
  "use strict";

  const INKALA_STRING =
    "800000000003600000070090200050007000000045700000100030001000068008500010090000400";

  const state = {
    mode: "play", // "play" | "solver"
    difficulty: "medium",
    theme: localStorage.getItem("sudoku_theme") || "paper",
    grid: createEmptyGrid(),
    givens: createEmptyBoolGrid(),
    solvedMask: createEmptyBoolGrid(),
    solution: null,
    notes: createEmptyNotes(),
    selected: { r: 0, c: 0 },
    notesMode: false,
    mistakes: 0,
    elapsedSec: 0,
    paused: false,
    timerHandle: null,
    undoStack: [],
    redoStack: [],
    animating: false,
    celebrated: false,
    prefs: {
      peers: true,
      same: true,
      conflicts: true,
      autoCleanNotes: true,
      timer: true,
      animate: true,
    },
  };

  // DOM References
  const boardEl = document.getElementById("sudoku-board");
  const numpadEl = document.getElementById("numpad");
  const remainingEl = document.getElementById("remaining-count");
  const mistakeEl = document.getElementById("mistake-count");
  const statMistakesEl = document.getElementById("stat-mistakes");
  const timerBtn = document.getElementById("btn-timer");
  const timerDisplay = document.getElementById("timer-display");
  const pauseOverlay = document.getElementById("pause-overlay");
  const feedbackBar = document.getElementById("feedback-bar");
  const feedbackBadge = document.getElementById("feedback-badge");
  const feedbackText = document.getElementById("feedback-text");
  const telemetryEl = document.getElementById("telemetry-readout");
  const notesBtn = document.getElementById("btn-notes");
  const settingsBtn = document.getElementById("btn-settings");
  const settingsPanel = document.getElementById("settings-panel");
  const ioDialog = document.getElementById("io-dialog");
  const ioTextarea = document.getElementById("io-textarea");

  const cellEls = [];
  const numpadBtns = [];

  function createEmptyGrid() {
    return Array.from({ length: 9 }, () => Array(9).fill(0));
  }

  function createEmptyBoolGrid() {
    return Array.from({ length: 9 }, () => Array(9).fill(false));
  }

  function createEmptyNotes() {
    return Array.from({ length: 9 }, () => Array(9).fill(0)); // 9-bit mask per cell
  }

  function cloneGrid(g) {
    return g.map((row) => row.slice());
  }

  function cloneNotes(n) {
    return n.map((row) => row.slice());
  }

  function pushUndo() {
    state.undoStack.push({
      grid: cloneGrid(state.grid),
      notes: cloneNotes(state.notes),
      solvedMask: cloneGrid(state.solvedMask),
    });
    if (state.undoStack.length > 100) state.undoStack.shift();
    state.redoStack = [];
  }

  function setFeedback(kind, badge, text) {
    feedbackBar.dataset.kind = kind;
    feedbackBadge.textContent = badge;
    feedbackText.textContent = text;
  }

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("sudoku_theme", theme);
    document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.themePick === theme);
    });
  }

  function buildBoardDOM() {
    boardEl.innerHTML = "";
    cellEls.length = 0;

    for (let r = 0; r < 9; r++) {
      const rowEls = [];
      for (let c = 0; c < 9; c++) {
        const cell = document.createElement("button");
        cell.type = "button";
        cell.className = "cell";
        cell.dataset.row = String(r);
        cell.dataset.col = String(c);
        cell.setAttribute("role", "gridcell");
        cell.setAttribute("aria-label", `Row ${r + 1}, Column ${c + 1}`);
        cell.addEventListener("click", () => selectCell(r, c));
        boardEl.appendChild(cell);
        rowEls.push(cell);
      }
      cellEls.push(rowEls);
    }
  }

  function buildNumpadDOM() {
    numpadEl.innerHTML = "";
    numpadBtns.length = 0;
    for (let d = 1; d <= 9; d++) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "num-btn";
      btn.dataset.digit = String(d);
      btn.innerHTML = `<span class="digit">${d}</span><span class="rem">9</span>`;
      btn.addEventListener("click", () => handleDigitInput(d));
      numpadEl.appendChild(btn);
      numpadBtns.push(btn);
    }
  }

  function computeConflicts(grid) {
    const conflicts = createEmptyBoolGrid();
    for (let i = 0; i < 9; i++) {
      const rowSeen = new Map();
      const colSeen = new Map();
      for (let j = 0; j < 9; j++) {
        const rv = grid[i][j];
        if (rv) {
          if (rowSeen.has(rv)) {
            conflicts[i][j] = true;
            conflicts[i][rowSeen.get(rv)] = true;
          } else {
            rowSeen.set(rv, j);
          }
        }
        const cv = grid[j][i];
        if (cv) {
          if (colSeen.has(cv)) {
            conflicts[j][i] = true;
            conflicts[colSeen.get(cv)][i] = true;
          } else {
            colSeen.set(cv, j);
          }
        }
      }
    }
    for (let br = 0; br < 9; br += 3) {
      for (let bc = 0; bc < 9; bc += 3) {
        const boxSeen = new Map();
        for (let dr = 0; dr < 3; dr++) {
          for (let dc = 0; dc < 3; dc++) {
            const r = br + dr;
            const c = bc + dc;
            const v = grid[r][c];
            if (v) {
              if (boxSeen.has(v)) {
                const [pr, pc] = boxSeen.get(v);
                conflicts[r][c] = true;
                conflicts[pr][pc] = true;
              } else {
                boxSeen.set(v, [r, c]);
              }
            }
          }
        }
      }
    }
    return conflicts;
  }

  function renderBoard(popPos = null) {
    const { r: selR, c: selC } = state.selected;
    const selVal = state.grid[selR][selC];
    const selBoxR = Math.floor(selR / 3);
    const selBoxC = Math.floor(selC / 3);
    const conflicts = state.prefs.conflicts ? computeConflicts(state.grid) : null;

    const counts = Array(10).fill(0);
    let remaining = 0;

    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const cell = cellEls[r][c];
        const v = state.grid[r][c];
        if (v) counts[v]++;
        else remaining++;

        const isSelected = r === selR && c === selC;
        const isPeer =
          state.prefs.peers &&
          !isSelected &&
          (r === selR ||
            c === selC ||
            (Math.floor(r / 3) === selBoxR && Math.floor(c / 3) === selBoxC));
        const isSame = state.prefs.same && !isSelected && selVal !== 0 && v === selVal;
        const isConflict = conflicts ? conflicts[r][c] : false;

        cell.classList.toggle("is-selected", isSelected);
        cell.classList.toggle("is-peer", isPeer);
        cell.classList.toggle("is-same", isSame);
        cell.classList.toggle("is-given", state.givens[r][c]);
        cell.classList.toggle("is-solved", state.solvedMask[r][c]);
        cell.classList.toggle("is-conflict", isConflict);

        if (popPos && popPos.r === r && popPos.c === c) {
          cell.classList.remove("pop");
          void cell.offsetWidth;
          cell.classList.add("pop");
        }

        if (v !== 0) {
          cell.textContent = String(v);
          cell.setAttribute(
            "aria-label",
            `Row ${r + 1}, Column ${c + 1}, value ${v}${state.givens[r][c] ? ", given" : ""}`
          );
        } else {
          const noteMask = state.notes[r][c];
          if (noteMask === 0) {
            cell.textContent = "";
          } else {
            let html = '<span class="notes-grid">';
            for (let d = 1; d <= 9; d++) {
              const on = (noteMask & (1 << (d - 1))) !== 0;
              const match = on && state.prefs.same && selVal === d;
              html += `<span class="note-digit${on ? " is-on" : ""}${match ? " is-match" : ""}">${d}</span>`;
            }
            html += "</span>";
            cell.innerHTML = html;
          }
          cell.setAttribute("aria-label", `Row ${r + 1}, Column ${c + 1}, empty`);
        }
      }
    }

    remainingEl.textContent = String(remaining);
    mistakeEl.textContent = String(state.mistakes);

    for (let d = 1; d <= 9; d++) {
      const btn = numpadBtns[d - 1];
      const left = Math.max(0, 9 - counts[d]);
      btn.querySelector(".rem").textContent = String(left);
      btn.classList.toggle("is-complete", left === 0);
    }
  }

  function selectCell(r, c) {
    state.selected = { r, c };
    renderBoard();
  }

  function clearPeerNotes(r, c, digit) {
    const bit = 1 << (digit - 1);
    const br = Math.floor(r / 3) * 3;
    const bc = Math.floor(c / 3) * 3;
    for (let i = 0; i < 9; i++) {
      state.notes[r][i] &= ~bit;
      state.notes[i][c] &= ~bit;
    }
    for (let dr = 0; dr < 3; dr++) {
      for (let dc = 0; dc < 3; dc++) {
        state.notes[br + dr][bc + dc] &= ~bit;
      }
    }
  }

  function handleDigitInput(digit) {
    if (state.paused || state.animating) return;
    const { r, c } = state.selected;
    if (state.mode === "play" && state.givens[r][c]) {
      setFeedback("info", "Locked", "Given clues cannot be modified in Play mode.");
      return;
    }

    pushUndo();

    if (state.notesMode && state.grid[r][c] === 0) {
      const bit = 1 << (digit - 1);
      state.notes[r][c] ^= bit;
      renderBoard();
      return;
    }

    state.grid[r][c] = digit;
    state.notes[r][c] = 0;
    state.solvedMask[r][c] = false;
    if (state.mode === "solver") {
      state.givens[r][c] = true;
    }

    if (state.prefs.autoCleanNotes) {
      clearPeerNotes(r, c, digit);
    }

    if (state.mode === "play" && state.solution && state.solution[r][c] !== digit) {
      state.mistakes += 1;
      setFeedback("error", "Check", `${digit} doesn't match the unique solution at Row ${r + 1}, Col ${c + 1}.`);
    }

    renderBoard({ r, c });
    checkCompletion();
  }

  function handleErase() {
    if (state.paused || state.animating) return;
    const { r, c } = state.selected;
    if (state.mode === "play" && state.givens[r][c]) return;
    if (state.grid[r][c] === 0 && state.notes[r][c] === 0) return;

    pushUndo();
    state.celebrated = false;
    state.grid[r][c] = 0;
    state.notes[r][c] = 0;
    state.solvedMask[r][c] = false;
    if (state.mode === "solver") {
      state.givens[r][c] = false;
    }
    renderBoard();
  }

  function isBoardSolvedLocally(grid) {
    const rowMask = Array(9).fill(0);
    const colMask = Array(9).fill(0);
    const boxMask = Array(9).fill(0);
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const v = grid[r][c];
        if (v < 1 || v > 9) return false;
        const bit = 1 << (v - 1);
        const b = Math.floor(r / 3) * 3 + Math.floor(c / 3);
        rowMask[r] |= bit;
        colMask[c] |= bit;
        boxMask[b] |= bit;
      }
    }
    for (let i = 0; i < 9; i++) {
      if (rowMask[i] !== 0x1ff || colMask[i] !== 0x1ff || boxMask[i] !== 0x1ff) {
        return false;
      }
    }
    return true;
  }

  function launchConfetti() {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const existing = document.querySelector(".confetti-canvas");
    if (existing) existing.remove();

    const canvas = document.createElement("canvas");
    canvas.className = "confetti-canvas";
    canvas.setAttribute("aria-hidden", "true");
    document.body.appendChild(canvas);

    const ctx = canvas.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const resize = () => {
      canvas.width = Math.floor(window.innerWidth * dpr);
      canvas.height = Math.floor(window.innerHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const palettes = {
      paper: ["#c62828", "#b4532a", "#2a6f4e", "#d49b27", "#22548a", "#1f2937"],
      nordic: ["#c62828", "#186a7a", "#1c7c54", "#e09f3e", "#3d5a80", "#ee6c4d"],
      kintsugi: ["#ff5c5c", "#d8ae5b", "#7cc59a", "#f4efe6", "#e07a5f", "#c99d49"],
      sage: ["#c62828", "#2d6a4f", "#d49b27", "#1c5f78", "#52b788", "#e76f51"],
    };
    const colors = palettes[state.theme] || palettes.paper;

    const w = window.innerWidth;
    const h = window.innerHeight;
    const pieces = [];
    const total = 150;

    for (let i = 0; i < total; i++) {
      const side = i % 3;
      let x, y, vx, vy;
      if (side === 0) {
        x = w * 0.08 + Math.random() * 40;
        y = h * 0.62;
        vx = 4 + Math.random() * 9;
        vy = -(9 + Math.random() * 10);
      } else if (side === 1) {
        x = w * 0.92 - Math.random() * 40;
        y = h * 0.62;
        vx = -(4 + Math.random() * 9);
        vy = -(9 + Math.random() * 10);
      } else {
        x = Math.random() * w;
        y = -12 - Math.random() * 60;
        vx = (Math.random() - 0.5) * 4;
        vy = 2 + Math.random() * 4;
      }
      pieces.push({
        x,
        y,
        vx,
        vy,
        size: 6 + Math.random() * 6,
        aspect: 0.45 + Math.random() * 0.45,
        color: colors[i % colors.length],
        rot: Math.random() * Math.PI * 2,
        vrot: (Math.random() - 0.5) * 0.24,
        tilt: Math.random() * Math.PI * 2,
        vtilt: 0.08 + Math.random() * 0.14,
        shape: i % 5 === 0 ? "circle" : "rect",
      });
    }

    const start = performance.now();
    const duration = 3100;

    const frame = (now) => {
      const elapsed = now - start;
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

      const alpha = elapsed > duration - 700 ? Math.max(0, (duration - elapsed) / 700) : 1;
      let alive = false;

      for (const p of pieces) {
        p.vy += 0.24; // gravity
        p.vx *= 0.99; // air drag
        p.x += p.vx + Math.sin(p.tilt) * 0.7;
        p.y += p.vy;
        p.rot += p.vrot;
        p.tilt += p.vtilt;

        if (p.y < window.innerHeight + 30 && alpha > 0.01) {
          alive = true;
          ctx.save();
          ctx.globalAlpha = alpha;
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.scale(1, Math.cos(p.tilt));
          ctx.fillStyle = p.color;
          if (p.shape === "circle") {
            ctx.beginPath();
            ctx.arc(0, 0, p.size * 0.45, 0, Math.PI * 2);
            ctx.fill();
          } else {
            ctx.fillRect(-p.size / 2, -(p.size * p.aspect) / 2, p.size, p.size * p.aspect);
          }
          ctx.restore();
        }
      }

      if (alive && elapsed < duration) {
        requestAnimationFrame(frame);
      } else {
        canvas.remove();
      }
    };

    requestAnimationFrame(frame);
  }

  async function verifyAndCelebrate(badge, message, forceReplay = false) {
    if (!isBoardSolvedLocally(state.grid)) return false;

    let verified = true;
    try {
      const check = await apiPost("/api/validate", { grid: state.grid });
      verified = Boolean(check && check.ok && check.valid && check.solved);
    } catch {
      // Fall back to strict local full-board bitmask verification if server is unreachable
      verified = isBoardSolvedLocally(state.grid);
    }

    if (!verified) return false;

    stopTimer();
    setFeedback("success", badge, message);
    if (!state.celebrated || forceReplay) {
      state.celebrated = true;
      launchConfetti();
    }
    return true;
  }

  async function checkCompletion() {
    if (!isBoardSolvedLocally(state.grid)) return;
    await verifyAndCelebrate(
      "Solved & Verified",
      `Solved cleanly in ${formatTime(state.elapsedSec)} with ${state.mistakes} mistake${state.mistakes === 1 ? "" : "s"}!`
    );
  }

  function fillAutoNotes() {
    if (state.paused || state.animating) return;
    pushUndo();
    const rowMask = Array(9).fill(0);
    const colMask = Array(9).fill(0);
    const boxMask = Array(9).fill(0);

    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const v = state.grid[r][c];
        if (v) {
          const bit = 1 << (v - 1);
          const b = Math.floor(r / 3) * 3 + Math.floor(c / 3);
          rowMask[r] |= bit;
          colMask[c] |= bit;
          boxMask[b] |= bit;
        }
      }
    }
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        if (state.grid[r][c] === 0) {
          const b = Math.floor(r / 3) * 3 + Math.floor(c / 3);
          state.notes[r][c] = 0x1ff ^ (rowMask[r] | colMask[c] | boxMask[b]);
        } else {
          state.notes[r][c] = 0;
        }
      }
    }
    renderBoard();
    setFeedback("info", "Auto-Notes", "Filled legal pencil candidates for all empty cells.");
  }

  function loadPuzzle(grid, solution = null, badge = "Loaded", message = "Puzzle ready.") {
    state.animating = false;
    state.celebrated = false;
    state.grid = cloneGrid(grid);
    state.givens = grid.map((row) => row.map((v) => v !== 0));
    state.solvedMask = createEmptyBoolGrid();
    state.notes = createEmptyNotes();
    state.solution = solution ? cloneGrid(solution) : null;
    state.undoStack = [];
    state.redoStack = [];
    state.mistakes = 0;
    state.paused = false;
    pauseOverlay.hidden = true;
    resetTimer();
    startTimer();
    renderBoard();
    setFeedback("info", badge, message);
  }

  // Timer
  function formatTime(totalSec) {
    const mins = Math.floor(totalSec / 60);
    const secs = totalSec % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function resetTimer() {
    stopTimer();
    state.elapsedSec = 0;
    timerDisplay.textContent = "00:00";
  }

  function startTimer() {
    if (state.timerHandle) return;
    state.timerHandle = setInterval(() => {
      if (!state.paused) {
        state.elapsedSec += 1;
        timerDisplay.textContent = formatTime(state.elapsedSec);
      }
    }, 1000);
  }

  function stopTimer() {
    if (state.timerHandle) {
      clearInterval(state.timerHandle);
      state.timerHandle = null;
    }
  }

  function togglePause() {
    state.paused = !state.paused;
    pauseOverlay.hidden = !state.paused;
  }

  // API Calls
  async function apiPost(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return res.json();
  }

  async function generateNewPuzzle(diff = state.difficulty) {
    setFeedback("info", "Generating", `Creating a unique ${diff} puzzle...`);
    try {
      const data = await apiPost("/api/generate", { difficulty: diff });
      if (!data.ok) {
        setFeedback("error", "Error", data.error || "Could not generate puzzle.");
        return;
      }
      telemetryEl.textContent = `gen ${data.elapsed_ms.toFixed(1)} ms`;
      loadPuzzle(
        data.puzzle,
        data.solution,
        diff.toUpperCase(),
        `Fresh unique ${diff} puzzle (${data.clues} clues) generated in ${data.elapsed_ms.toFixed(1)} ms.`
      );
    } catch {
      setFeedback("error", "Offline", "Could not reach backend server.");
    }
  }

  async function solveCurrentBoard() {
    if (state.animating) return;
    try {
      const data = await apiPost("/api/solve", { grid: state.grid });
      if (!data.ok) {
        setFeedback("error", "Unsolvable", data.error || "Unable to solve board.");
        return;
      }
      pushUndo();
      telemetryEl.textContent = `${data.elapsed_ms.toFixed(2)} ms · ${data.nodes} nodes`;
      const solvedGrid = data.solution;
      state.solution = cloneGrid(solvedGrid);

      const toFill = [];
      for (let r = 0; r < 9; r++) {
        for (let c = 0; c < 9; c++) {
          if (state.grid[r][c] === 0) toFill.push([r, c, solvedGrid[r][c]]);
        }
      }

      stopTimer();
      const solvedMsg = `Solved & verified in ${data.elapsed_ms.toFixed(2)} ms (${data.nodes} search nodes).`;
      if (state.prefs.animate && toFill.length > 0 && toFill.length <= 64) {
        state.animating = true;
        let idx = 0;
        const step = () => {
          if (!state.animating || idx >= toFill.length) {
            state.animating = false;
            renderBoard();
            verifyAndCelebrate("Solved & Verified", solvedMsg);
            return;
          }
          const batch = Math.max(1, Math.ceil(toFill.length / 24));
          for (let k = 0; k < batch && idx < toFill.length; k++, idx++) {
            const [r, c, v] = toFill[idx];
            state.grid[r][c] = v;
            state.notes[r][c] = 0;
            state.solvedMask[r][c] = true;
          }
          renderBoard();
          requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      } else {
        for (const [r, c, v] of toFill) {
          state.grid[r][c] = v;
          state.notes[r][c] = 0;
          state.solvedMask[r][c] = true;
        }
        renderBoard();
        verifyAndCelebrate("Solved & Verified", solvedMsg);
      }
    } catch {
      setFeedback("error", "Error", "Failed to communicate with solver API.");
    }
  }

  async function requestHint() {
    if (state.paused || state.animating) return;
    try {
      const data = await apiPost("/api/hint", { grid: state.grid });
      if (!data.ok) {
        setFeedback("error", "Hint", data.error || "No hint available.");
        return;
      }
      const { row, col, value, strategy, reason } = data.hint;
      pushUndo();
      state.grid[row][col] = value;
      state.notes[row][col] = 0;
      state.solvedMask[row][col] = true;
      if (state.prefs.autoCleanNotes) clearPeerNotes(row, col, value);
      state.selected = { r: row, c: col };
      renderBoard();
      const target = cellEls[row][col];
      target.classList.remove("is-hint");
      void target.offsetWidth;
      target.classList.add("is-hint");
      setFeedback("hint", strategy, reason);
      checkCompletion();
    } catch {
      setFeedback("error", "Error", "Could not fetch hint.");
    }
  }

  async function validateCurrentBoard() {
    try {
      const data = await apiPost("/api/validate", { grid: state.grid });
      if (!data.ok) {
        setFeedback("error", "Invalid", data.error);
        return;
      }
      if (!data.valid) {
        setFeedback("error", "Conflicts", `${data.conflicts.length} conflicting cell(s) highlighted.`);
      } else if (data.solved) {
        stopTimer();
        setFeedback("success", "Solved & Verified", "Complete and verified Sudoku solution!");
        state.celebrated = true;
        launchConfetti();
      } else if (!data.solvable) {
        setFeedback("error", "Dead End", "No duplicates yet, but this board has no valid solution.");
      } else if (data.unique) {
        setFeedback("success", "Valid", `Valid board with a unique solution (${data.unsolved} cells left).`);
      } else {
        setFeedback("info", "Multiple", `Valid and solvable, with multiple possible solutions (${data.unsolved} left).`);
      }
    } catch {
      setFeedback("error", "Error", "Could not validate board.");
    }
  }

  async function loadExample() {
    try {
      const res = await fetch("/api/example");
      const data = await res.json();
      if (data.ok) {
        loadPuzzle(data.puzzle, null, "Classic", "Loaded classic repository puzzle.");
      }
    } catch {
      setFeedback("error", "Error", "Failed to load classic puzzle.");
    }
  }

  function setMode(mode) {
    state.mode = mode;
    document.getElementById("mode-play").classList.toggle("is-active", mode === "play");
    document.getElementById("mode-play").setAttribute("aria-selected", String(mode === "play"));
    document.getElementById("mode-solver").classList.toggle("is-active", mode === "solver");
    document.getElementById("mode-solver").setAttribute("aria-selected", String(mode === "solver"));
    statMistakesEl.hidden = mode !== "play";
    if (mode === "solver") {
      setFeedback("info", "Solver Mode", "Edit any cell freely, paste a puzzle, or click Solve.");
    } else {
      setFeedback("info", "Play Mode", "Given clues are locked. Mistakes and timer are tracked.");
    }
  }

  // Event Wiring
  function bindEvents() {
    document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.themePick));
    });

    document.querySelectorAll("[data-diff]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.difficulty = btn.dataset.diff;
        document.querySelectorAll("[data-diff]").forEach((b) =>
          b.classList.toggle("is-active", b === btn)
        );
        generateNewPuzzle(state.difficulty);
      });
    });

    document.getElementById("mode-play").addEventListener("click", () => setMode("play"));
    document.getElementById("mode-solver").addEventListener("click", () => setMode("solver"));

    document.getElementById("btn-new").addEventListener("click", () => generateNewPuzzle(state.difficulty));
    document.getElementById("btn-solve").addEventListener("click", solveCurrentBoard);
    document.getElementById("btn-hint").addEventListener("click", requestHint);
    document.getElementById("btn-check").addEventListener("click", validateCurrentBoard);
    document.getElementById("btn-example").addEventListener("click", loadExample);
    document.getElementById("btn-autonotes").addEventListener("click", fillAutoNotes);
    document.getElementById("btn-erase").addEventListener("click", handleErase);
    document.getElementById("btn-timer").addEventListener("click", togglePause);
    document.getElementById("btn-resume").addEventListener("click", togglePause);

    document.getElementById("btn-clear").addEventListener("click", () => {
      loadPuzzle(createEmptyGrid(), null, "Cleared", "Board cleared — ready for custom puzzle entry.");
      setMode("solver");
    });

    notesBtn.addEventListener("click", () => {
      state.notesMode = !state.notesMode;
      notesBtn.setAttribute("aria-pressed", String(state.notesMode));
    });

    document.getElementById("btn-undo").addEventListener("click", () => {
      if (!state.undoStack.length) return;
      state.redoStack.push({
        grid: cloneGrid(state.grid),
        notes: cloneNotes(state.notes),
        solvedMask: cloneGrid(state.solvedMask),
      });
      const prev = state.undoStack.pop();
      state.grid = prev.grid;
      state.notes = prev.notes;
      state.solvedMask = prev.solvedMask;
      if (!isBoardSolvedLocally(state.grid)) state.celebrated = false;
      renderBoard();
    });

    document.getElementById("btn-redo").addEventListener("click", () => {
      if (!state.redoStack.length) return;
      state.undoStack.push({
        grid: cloneGrid(state.grid),
        notes: cloneNotes(state.notes),
        solvedMask: cloneGrid(state.solvedMask),
      });
      const next = state.redoStack.pop();
      state.grid = next.grid;
      state.notes = next.notes;
      state.solvedMask = next.solvedMask;
      if (!isBoardSolvedLocally(state.grid)) state.celebrated = false;
      renderBoard();
    });

    settingsBtn.addEventListener("click", () => {
      const open = settingsPanel.hidden;
      settingsPanel.hidden = !open;
      settingsBtn.setAttribute("aria-expanded", String(open));
    });

    const bindPref = (id, key, onChange) => {
      const el = document.getElementById(id);
      el.addEventListener("change", () => {
        state.prefs[key] = el.checked;
        if (onChange) onChange();
        renderBoard();
      });
    };
    bindPref("opt-peers", "peers");
    bindPref("opt-same", "same");
    bindPref("opt-conflicts", "conflicts");
    bindPref("opt-autonotes-clean", "autoCleanNotes");
    bindPref("opt-animate", "animate");
    bindPref("opt-timer", "timer", () => {
      timerBtn.hidden = !state.prefs.timer;
    });

    // Import/Export Dialog
    document.getElementById("btn-io").addEventListener("click", () => {
      ioTextarea.value = state.grid.flat().join("");
      ioDialog.showModal();
    });

    document.getElementById("preset-inkala").addEventListener("click", () => {
      ioTextarea.value = INKALA_STRING;
    });

    document.getElementById("btn-copy-str").addEventListener("click", async () => {
      const str = state.grid.flat().join("");
      ioTextarea.value = str;
      try {
        await navigator.clipboard.writeText(str);
        setFeedback("info", "Copied", "81-character board string copied to clipboard.");
      } catch {
        ioTextarea.select();
      }
    });

    document.getElementById("btn-import-apply").addEventListener("click", async () => {
      const data = await apiPost("/api/import", { puzzle: ioTextarea.value });
      if (!data.ok) {
        setFeedback("error", "Import", data.error);
        ioDialog.close();
        return;
      }
      ioDialog.close();
      loadPuzzle(data.puzzle, null, "Imported", `Imported puzzle (${data.unsolved} empty cells).`);
    });

    // Keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      if (ioDialog.open) return;
      if (e.target && (e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT")) return;

      const { r, c } = state.selected;
      if (e.key === "ArrowUp") {
        e.preventDefault();
        selectCell((r + 8) % 9, c);
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        selectCell((r + 1) % 9, c);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        selectCell(r, (c + 8) % 9);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        selectCell(r, (c + 1) % 9);
      } else if (e.key >= "1" && e.key <= "9") {
        handleDigitInput(Number(e.key));
      } else if (e.key === "Backspace" || e.key === "Delete" || e.key === "0") {
        handleErase();
      } else if (e.key === "n" || e.key === "N") {
        notesBtn.click();
      } else if (e.key === "h" || e.key === "H") {
        requestHint();
      } else if (e.key === "a" || e.key === "A") {
        fillAutoNotes();
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        document.getElementById("btn-undo").click();
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        document.getElementById("btn-redo").click();
      } else if (!e.metaKey && !e.ctrlKey && e.key.toLowerCase() === "z") {
        document.getElementById("btn-undo").click();
      } else if (!e.metaKey && !e.ctrlKey && e.key.toLowerCase() === "y") {
        document.getElementById("btn-redo").click();
      }
    });
  }

  // Boot
  applyTheme(state.theme);
  buildBoardDOM();
  buildNumpadDOM();
  bindEvents();
  generateNewPuzzle("medium");
})();
