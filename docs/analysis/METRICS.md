# Padel Desk - Software Measurement Results

Generated 2026-12-10T08:33:01 with Python 3.13.2 on Windows-11-10.0.26300-SP0. Regenerate with `python -m quality.run_all`.

## Tests and coverage

- Tests: **133 / 133 passed** (0 failed, 0 errors) in 8.53 s
- Coverage (coverage.py 7.18.0): statements **98.31%**, branches **92.66%**, combined 97.25%
- Requirements coverage: **23 / 23** (100.0%)
- Mutation score: **14 / 14**

## Lines of code (application)

| Scope | Files | Physical | Blank | CLOC | NCLOC | LOC = NCLOC + CLOC | Comment density |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 21 | 2714 | 413 | 215 | 2086 | 2301 | 9.3% |
| CSS + JavaScript | 2 | 347 | 24 | 20 | 303 | 323 | 6.2% |
| Application total | 23 | 3061 | 437 | 235 | 2389 | 2624 | 9.0% |
| Tests (not application) | 13 | 1535 | 278 | 45 | 1212 | 1257 | 3.6% |

## Function Points

UFC = **116**, sum(Fi) = 31, TCF = 0.65 + 0.01 x 31 = **0.96**, FP = 116 x 0.96 = **111.36**

| Type | Simple | Average | Complex | Points |
|---|---:|---:|---:|---:|
| EI | 0 x 3 | 2 x 4 | 2 x 6 | 20 |
| EO | 1 x 4 | 5 x 5 | 3 x 7 | 50 |
| EQ | 1 x 3 | 2 x 4 | 0 x 6 | 11 |
| ILF | 4 x 5 | 0 x 7 | 0 x 10 | 20 |
| EIF | 0 x 7 | 0 x 10 | 1 x 15 | 15 |

## Basic COCOMO (organic)

KLOC = 2.389; E = 3.2 x 2.389^1.05 = **7.99 person-months**; TDEV = 2.5 x 7.99^0.38 = **5.51 months**; staff = **1.45**; cost = 7.99 x SAR 15,000 = **SAR 119,800** (assumed rate)

## Halstead (key functions)

| Function | n1 | n2 | N1 | N2 | n | N | V | D | E | T (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| validate_booking | 27 | 18 | 106 | 55 | 45 | 161 | 884.19 | 41.25 | 36472.77 | 2026.3 |
| find_conflicts | 17 | 14 | 31 | 21 | 31 | 52 | 257.62 | 12.75 | 3284.63 | 182.5 |
| create_booking | 27 | 41 | 104 | 84 | 68 | 188 | 1144.44 | 27.66 | 31653.62 | 1758.5 |
| process_payment | 29 | 37 | 113 | 70 | 66 | 183 | 1106.12 | 27.43 | 30343.68 | 1685.8 |
| cancel_booking | 19 | 22 | 58 | 49 | 41 | 107 | 573.26 | 21.16 | 12129.62 | 673.9 |
| refund_captured_payment | 15 | 21 | 54 | 40 | 36 | 94 | 485.97 | 14.29 | 6942.47 | 385.7 |

## Cyclomatic complexity

178 functions; mean 3.04; max 10 (bookings_list); functions above 10: 0; flowgraph and decision-count methods disagree for 0 functions.

| Function | N | E | V(G) = E - N + 2 | Decisions + 1 |
|---|---:|---:|---:|---:|
| validate_booking | 12 | 15 | 5 | 5 |
| find_conflicts | 10 | 13 | 5 | 5 |
| create_booking | 7 | 8 | 3 | 3 |
| process_payment | 14 | 19 | 7 | 7 |
| cancel_booking | 7 | 8 | 3 | 3 |
| refund_captured_payment | 5 | 5 | 2 | 2 |

## Maintainability Index

Mean MI 112.16, minimum 69.46 (courts_page); bands {'high': 161, 'moderate': 17, 'low': 0}.

## Workload (performance and reliability)

- Worst page p95: 37.39 ms; booking creation p95: 29.83 ms
- 600 concurrent operations, 0 failures, 0 server errors; integrity audit passed

## GQM

22 of 23 metrics meet their targets.

| Goal | Metric | Target | Actual | Met | Kind |
|---|---|---|---|---|---|
| G1 Functional correctness | M1.1 Test pass rate | >= 100 % | 100.0 % | yes | measured |
| G1 Functional correctness | M1.2 Requirements coverage | >= 100 % | 100.0 % | yes | classified |
| G1 Functional correctness | M1.3 Statement coverage | >= 80 % | 98.31 % | yes | measured |
| G1 Functional correctness | M1.4 Branch coverage | >= 80 % | 92.66 % | yes | measured |
| G1 Functional correctness | M1.5 Mutation score | >= 80 % | 100.0 % | yes | measured |
| G2 Reliability | M2.1 Failure rate | <= 0.1 % | 0.0 % | yes | measured |
| G2 Reliability | M2.2 Server errors (HTTP 5xx) | <= 0  | 0  | yes | measured |
| G2 Reliability | M2.3 Invalid inputs rejected | >= 100 % | 100.0 % | yes | measured |
| G3 Maintainability | M3.1 Maximum cyclomatic complexity | <= 10  | 10  | yes | measured |
| G3 Maintainability | M3.2 Mean cyclomatic complexity | <= 5  | 3.04  | yes | measured |
| G3 Maintainability | M3.3 Functions with MI >= 65 | >= 100 % | 100.0 % | yes | measured |
| G3 Maintainability | M3.4 Mean Maintainability Index | >= 85  | 112.16  | yes | measured |
| G3 Maintainability | M3.5 Comment density | >= 10 % | 8.96 % | no | measured |
| G4 Performance efficiency | M4.1 Worst page p95 response time | <= 200 ms | 37.39 ms | yes | measured |
| G4 Performance efficiency | M4.2 Booking creation p95 time | <= 200 ms | 29.83 ms | yes | measured |
| G4 Performance efficiency | M4.3 Throughput under 8 concurrent clients | >= 50 req/s | 163.1 req/s | yes | measured |
| G5 Booking integrity | M5.1 Overlapping booking pairs after workload | <= 0  | 0  | yes | measured |
| G5 Booking integrity | M5.2 Conflicting requests rejected | >= 100 % | 100.0 % | yes | measured |
| G5 Booking integrity | M5.3 Integrity test pass rate | >= 100 % | 100.0 % | yes | measured |
| G6 Payment consistency | M6.1 Bookings with duplicate captured payments | <= 0  | 0  | yes | measured |
| G6 Payment consistency | M6.2 Cancelled bookings without refund | <= 0  | 0  | yes | measured |
| G6 Payment consistency | M6.3 Refunds not matching payment | <= 0  | 0  | yes | measured |
| G6 Payment consistency | M6.4 Ledger difference | <= 0 SAR | 0 SAR | yes | measured |

## Tools

SourceMonitor 3.5.16 is installed on the development machine, but it supports only C++, C, C#, VB.NET, Delphi, Java, Visual Basic 6 and HTML (vendor README). Padel Desk is written in Python with CSS and JavaScript, so SourceMonitor could not measure it. All metrics were therefore computed with the scripts in quality/, which use Python's own tokenize and ast modules and can be re-run by anyone.

