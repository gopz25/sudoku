.PHONY: all python c web test clean

all: python c

python:
	python3 sudoku_solver.py

c:
	gcc -std=c11 -O3 -Wall -Wextra sudoku_solver.c -o sudoku_solver
	./sudoku_solver

web:
	python3 sudoku_web.py

test:
	pytest -q

clean:
	rm -f sudoku_solver
