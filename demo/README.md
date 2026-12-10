# Demo: how the exact 1D is computed

One script, no data download needed (`pip install numpy pandas`):

```bash
python3 OneD.py          # exact 1D on toy_citation_network.csv (dense matrix algebra, meant to be read)
```

`toy_citation_network.csv` lists 17 citations among 10 papers (`citing,cited`; a paper cites only lower-numbered papers).

For a focal paper *F* and one of its references *r*, counted over every paper in the network (F itself never counted):
N_F = papers citing *F* but not *r*, N_B = papers citing both, N_R = papers citing *r* but not *F*;

```
1D^(r)(F) = (N_F − N_B) / (N_F + N_B + N_R)
1D(F)     = mean of 1D^(r)(F) over the references r of F with N_F + N_B + N_R > 0   (no such reference: no 1D)
```

`OneD.py` builds the citation matrix `A` and gets every count from two matrix operations, the column sums `c` (citations of
each paper) and `B = AᵀA` (papers citing both of a pair): for every pair (F, r), N_F + N_B = c[F] and N_R + N_B = c[r] − 1.

Expected output:

```
 paper  references  citations   oneD
     1           0          3    NaN
     2           0          2    NaN
     3           2          5 0.5500
     4           2          3 0.0250
     5           2          2 0.3333
     6           2          2 0.0000
     7           2          0 0.0000
     8           2          0 0.0000
     9           3          0 0.0000
    10           2          0 0.0000
```

Worked example, paper 4: it cites papers 1 and 3 and is cited by 6, 7 and 9. Against reference 1: paper 7 also cites 1,
paper 3 cites 1 only, so 1D^(1) = (2 − 1)/(2 + 1 + 1) = 0.25. Against reference 3: papers 6 and 9 also cite 3, papers 5 and 8
cite 3 only, so 1D^(3) = (1 − 2)/(1 + 2 + 2) = −0.2. Hence 1D(4) = (0.25 − 0.2)/2 = 0.025.

The production code does the same arithmetic on sparse 100 × 100 block matrices of the OpenAlex citation network
(87.6 million focal papers), one block of the citing × cited matrix at a time: `../a-computation/2026-10-26-StageJ-exact-1D.py`.
The standard disruption index it is compared with is computed by `../a-computation/2026-08-15-StageE-compute-multiwindow-disrupt.py`.
