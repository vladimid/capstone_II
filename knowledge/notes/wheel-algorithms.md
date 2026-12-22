# Algorithms for building reduced wheels

## The covering design problem
Building a "t if t" wheel is the same as finding a covering design. A (v, k, t) covering design is a collection of k-element blocks from v points such that every t-element subset lies inside at least one block. For a wheel, v is the number of selected numbers, k is the numbers on a line, and t is the match guaranteed. The smallest possible number of blocks is the covering number C(v, k, t). A general "t if m" wheel is called a lotto design.

Some known covering numbers for lines of 6 with a "3 if 3" guarantee: 4 lines for 8 numbers, 7 lines for 9 numbers, 10 lines for 10 numbers, and 15 lines for 12 numbers. For many larger cases the exact minimum is unknown, and only upper and lower bounds have been published.

## Greedy algorithm
Start with no lines. Repeatedly add the line that covers the most cases not yet covered, until nothing is left. It is fast and works on large selections, but the result may use more lines than necessary. Running it several times with random tie-breaking and keeping the best result helps. This project uses it as its default method.

## Integer programming and constraint programming
Give every possible line a yes/no variable. Require each case to be covered by at least one chosen line, and minimise the number of lines. A solver such as the CP-SAT solver in Google OR-Tools can find excellent wheels, and can sometimes prove that no smaller wheel exists. The difficulty grows very quickly, so proofs are realistic only for small selections.

## Simulated annealing and local search
Start with a fixed number of random lines, then repeatedly change one line. Keep changes that improve coverage, and sometimes accept a worse one to escape a dead end. This is a common way to find record-size coverings when exact methods are too slow. It gives no proof of optimality. This project does not implement it.

## Combinatorial constructions
Some coverings come from mathematical structures such as finite geometries, or by combining smaller coverings into larger ones. These can beat general search methods, but each construction works only for particular sizes.

## Lower bounds
The Schönheim bound gives a number of lines that no covering can go below. If a wheel reaches the bound, it is optimal. The bound is not always reachable: for 10 numbers, lines of 6 and "3 if 3" it gives 7, while the true minimum is 10.

## Open-source tools for combinatorics
- Google OR-Tools: optimisation and constraint programming, used in this project.
- PyCSP3: modelling constraint problems in Python.
- Python's standard library: `itertools.combinations` and `math.comb`.
- SageMath: covering designs and other combinatorial structures.
