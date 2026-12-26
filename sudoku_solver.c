#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#define N 9
#define FULL_MASK 0x1FFu

typedef struct {
    uint8_t row;
    uint8_t col;
    uint8_t box;
} EmptyCell;

typedef struct {
    uint16_t row_mask[N];
    uint16_t col_mask[N];
    uint16_t box_mask[N];
    EmptyCell empties[N * N];
    int empty_count;
    uint64_t nodes;
} SolverState;

static uint8_t popcount_lut[512];
static uint8_t lowbit_digit_lut[512];
static bool lut_ready = false;

static void init_luts(void) {
    if (lut_ready) {
        return;
    }
    popcount_lut[0] = 0;
    lowbit_digit_lut[0] = 0;
    for (unsigned int m = 1; m < 512; ++m) {
        popcount_lut[m] = (uint8_t)(popcount_lut[m >> 1] + (m & 1u));
        unsigned int lsb = m & (~m + 1u);
        uint8_t digit = 1;
        while ((lsb >>= 1) != 0) {
            ++digit;
        }
        lowbit_digit_lut[m] = digit;
    }
    lut_ready = true;
}

static inline uint8_t box_index(int r, int c) {
    return (uint8_t)((r / 3) * 3 + (c / 3));
}

void print_sudoku(int grid[N][N]) {
    for (int i = 0; i < N; ++i) {
        if (i % 3 == 0 && i != 0) {
            puts("------+-------+------");
        }
        for (int j = 0; j < N; ++j) {
            if (j % 3 == 0 && j != 0) {
                printf("| ");
            }
            if (grid[i][j] == 0) {
                putchar('.');
            } else {
                printf("%d", grid[i][j]);
            }
            putchar(j == N - 1 ? '\n' : ' ');
        }
    }
}

static bool init_state(int grid[N][N], SolverState *st) {
    memset(st, 0, sizeof(*st));
    for (int r = 0; r < N; ++r) {
        for (int c = 0; c < N; ++c) {
            int val = grid[r][c];
            if (val < 0 || val > N) {
                return false;
            }
            uint8_t b = box_index(r, c);
            if (val == 0) {
                st->empties[st->empty_count++] = (EmptyCell){(uint8_t)r, (uint8_t)c, b};
            } else {
                uint16_t bit = (uint16_t)(1u << (val - 1));
                if ((st->row_mask[r] | st->col_mask[c] | st->box_mask[b]) & bit) {
                    return false;
                }
                st->row_mask[r] |= bit;
                st->col_mask[c] |= bit;
                st->box_mask[b] |= bit;
            }
        }
    }
    return true;
}

bool validate_sudoku(int grid[N][N]) {
    SolverState st;
    return init_state(grid, &st);
}

static bool backtrack(int grid[N][N], SolverState *st, int idx) {
    if (idx == st->empty_count) {
        return true;
    }

    int best_i = idx;
    uint16_t best_avail = 0;
    uint8_t best_cnt = 10;

    for (int i = idx; i < st->empty_count; ++i) {
        EmptyCell cell = st->empties[i];
        uint16_t avail = (uint16_t)(FULL_MASK ^ (st->row_mask[cell.row] |
                                                 st->col_mask[cell.col] |
                                                 st->box_mask[cell.box]));
        if (avail == 0) {
            return false;
        }
        uint8_t cnt = popcount_lut[avail];
        if (cnt < best_cnt) {
            best_cnt = cnt;
            best_avail = avail;
            best_i = i;
            if (cnt == 1) {
                break;
            }
        }
    }

    EmptyCell chosen = st->empties[best_i];
    st->empties[best_i] = st->empties[idx];
    st->empties[idx] = chosen;
    st->nodes++;

    uint8_t r = chosen.row;
    uint8_t c = chosen.col;
    uint8_t b = chosen.box;

    uint16_t avail = best_avail;
    while (avail != 0) {
        uint16_t bit = (uint16_t)(avail & (uint16_t)(~avail + 1u));
        uint8_t digit = lowbit_digit_lut[avail];
        avail = (uint16_t)(avail ^ bit);

        st->row_mask[r] |= bit;
        st->col_mask[c] |= bit;
        st->box_mask[b] |= bit;
        grid[r][c] = digit;

        if (backtrack(grid, st, idx + 1)) {
            return true;
        }

        st->row_mask[r] ^= bit;
        st->col_mask[c] ^= bit;
        st->box_mask[b] ^= bit;
    }

    grid[r][c] = 0;
    st->empties[idx] = st->empties[best_i];
    st->empties[best_i] = chosen;
    return false;
}

bool solve_sudoku_with_nodes(int grid[N][N], uint64_t *nodes_out) {
    init_luts();
    SolverState st;
    if (!init_state(grid, &st)) {
        if (nodes_out) {
            *nodes_out = 0;
        }
        return false;
    }
    bool solved = backtrack(grid, &st, 0);
    if (nodes_out) {
        *nodes_out = st.nodes;
    }
    return solved;
}

bool solve_sudoku(int grid[N][N]) {
    return solve_sudoku_with_nodes(grid, NULL);
}

int count_unsolved(int grid[N][N]) {
    int cnt = 0;
    for (int i = 0; i < N; ++i) {
        for (int j = 0; j < N; ++j) {
            if (grid[i][j] == 0) {
                cnt++;
            }
        }
    }
    return cnt;
}

static bool parse_puzzle_str(const char *s, int grid[N][N]) {
    int filled = 0;
    for (const char *p = s; *p != '\0' && filled < N * N; ++p) {
        if (*p >= '0' && *p <= '9') {
            grid[filled / N][filled % N] = *p - '0';
            ++filled;
        } else if (*p == '.') {
            grid[filled / N][filled % N] = 0;
            ++filled;
        }
    }
    return filled == N * N;
}

int main(int argc, char **argv) {
    int grid[N][N] = {
        {3, 0, 0, 0, 0, 0, 0, 0, 0},
        {0, 0, 0, 0, 3, 8, 0, 0, 9},
        {0, 7, 0, 2, 6, 0, 0, 0, 5},
        {0, 5, 0, 0, 0, 0, 0, 3, 1},
        {8, 0, 3, 0, 9, 0, 7, 0, 6},
        {2, 6, 0, 0, 0, 0, 0, 9, 0},
        {5, 0, 0, 0, 2, 6, 0, 8, 0},
        {6, 0, 0, 1, 5, 0, 0, 0, 0},
        {0, 0, 0, 0, 0, 0, 0, 0, 3}
    };

    if (argc > 1) {
        if (!parse_puzzle_str(argv[1], grid)) {
            fprintf(stderr, "Error: argument must contain 81 cells (digits 0-9 or '.').\n");
            return 1;
        }
    }

    puts("Initial Sudoku:");
    print_sudoku(grid);
    printf("Unsolved cells: %d\n", count_unsolved(grid));

    if (!validate_sudoku(grid)) {
        puts("Invalid initial Sudoku.");
        return 1;
    }

    struct timespec t0, t1;
    timespec_get(&t0, TIME_UTC);
    uint64_t nodes = 0;
    bool solved = solve_sudoku_with_nodes(grid, &nodes);
    timespec_get(&t1, TIME_UTC);
    double elapsed_us = (double)(t1.tv_sec - t0.tv_sec) * 1e6 +
                        (double)(t1.tv_nsec - t0.tv_nsec) / 1e3;

    puts(solved ? "\nSolved:" : "\nNo solution found");
    print_sudoku(grid);
    printf("Unsolved cells after: %d\n", count_unsolved(grid));
    printf("Time: %.1f us (nodes: %llu)\n", elapsed_us, (unsigned long long)nodes);

    return solved ? 0 : 2;
}
