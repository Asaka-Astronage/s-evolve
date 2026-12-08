# Reproducing a 112-point cap in six dimensions

The saved priority function for seed 303 gives 82 points by greedy selection. With a fresh polishing seed of 303 it yields an explicit 112-point cap in the six-dimensional affine space over the field of three elements. Potechin proved in 2008 that 112 is the maximum and that all 112-point caps here are affinely equivalent. This experiment reproduces the known optimum. [Potechin, *Maximal caps in AG(6,3)*](https://doi.org/10.1007/s10623-007-9132-z)

Each line of the [certificate](capset_112.txt) is a point in lexicographic order, encoded as six ternary digits. Run the following command from the repository root with Python 3.10 or later.

```sh
python3 s_evolve/verify_capset_112.py --replay
```

The checker reads the coordinates, checks their range and distinctness, and tests all 227,920 unordered triples. None sum to zero coordinatewise modulo 3. Equivalently, no affine line contains three chosen points. Running without `--replay` performs this check alone. With `--replay`, the program also regenerates the points from the priority function and compares the two sets. A separate implementation using the original benchmark routines checked all 6,216 unordered pairs by looking up the third point on each line. Grade C computational reproduction. No separate ChatGPT research review or Lean formalization is recorded. [Verifier and construction](../s_evolve/verify_capset_112.py)

## Construction

Sort all 729 vectors by decreasing priority, breaking ties lexicographically. The score combines the residue of the cyclic quadratic form $\sum_{i=0}^5 x_i(x_i+x_{i+2})$ (indices modulo six), the Hamming weight, and the counts of the three digits. Scan the ordered vectors, accepting a point whenever it creates no collinear triple with the points already chosen. For each polishing step, shuffle the current list, discard its first quarter (rounded down), then greedily refill from a shuffled list of all 729 points. Accept a refill of at least the current size. The replay allows up to 80 steps.

The winning priority was the fifth function in the second batch of seed 303. The original run saved the function, its score and a validity flag. The search shared a random stream among several candidates and did not save its final coordinates. The certificate comes from restarting the stream for the winning function. It reproduces the reported size and gives independently checkable coordinates. The experiment's prompts suggested quadratic forms and weight profiles.

## Results by seed

| Experiment | Seed 101 | Seed 202 | Seed 303 | Median |
|---|---:|---:|---:|---:|
| CPU local search alone | 81 | 82 | 82 | 82 |
| Async CPU plus batches of five priority functions | 96 | 84 | 112 | 96 |
| Earlier single-island trial | 85 | 80 | 77 | 80 |
| Earlier three-island trial | 79 | 79 | 79 | 79 |

In the batched experiment, the 96-point set came directly from the greedy construction. The 84-point result came from the background CPU search. The 112-point set required polishing. All six runs in the first two rows passed the original pair check. The 180 seconds refer to the search budget. Elapsed times for the three batched runs were 196.03, 203.25 and 201.33 seconds, including the wait for the last request. The first two model calls for seed 303 took 44.4 and 49.9 seconds respectively. Their sum of 94.3 seconds measures model-call time only. These are three observations per arm. [96-point verifier](../s_evolve/verify_capset_96.py)

In a separate five-generation greedy-only run, the generation bests were 77, 82, 82, 82 and 82. All 15 submitted priorities ran successfully. Across 100 random orders the mean size was 71.89 and the maximum was 75. The 82-point verifier reconstructs that earlier winner. [82-point verifier](../s_evolve/verify_capset_82.py)

The benchmark uses 236 in dimension seven and 512 in dimension eight as construction lower bounds. Only dimensions four through six in its reference table have proved maxima. The dimension-six certificate concerns that dimension alone. [Edel and Bierbrauer, Theorem 5, on the Calderbank–Fishburn 236-cap](https://www.yvesedel.de/Papers/smallCaps.pdf) · [Romera-Paredes et al. on the 512-point construction](https://www.nature.com/articles/s41586-023-06924-6)
