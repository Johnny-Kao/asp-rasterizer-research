# CF-01 — Materiality gate: PARK

Native source baseline: `f028d112ae32cc4643f568c136fd4e779d1f54f5`. VisionWorkbench `505d246e4141109853567f2d5d4cb627a96b1e2c`. Linux ARM64, pinned dependencies, measurement-only instrumentation. [Run 48991729490](https://github.com/Johnny-Kao/asp-rasterizer-research/actions/runs/48991729490) completed successfully, seven cases. Scripts: [cf01/](cf01/). Structured synthetic polar point cloud, 2 m input spacing; 8 m typical output and 2 m native-resolution output. No observational dataset or x86 measurement.

| Points | DEM spacing | Threads | Selection + grouping CPU (s) | Total CPU (s) | Share |
|---:|---:|---:|---:|---:|---:|
| 4,194,304 | 8 m | 1 | 0.000539 | 10.12 | 0.0053% |
| 4,194,304 | 2 m | 1 | 0.004693 | 11.15 | 0.0421% |
| 16,777,216 | 8 m | 1 | 0.005513 | 38.03 | 0.0145% |
| 16,777,216 | 2 m | 1 | 0.059978 | 41.33 | 0.1451% |
| 67,108,864 | 8 m | 1 | 0.067158 | 150.19 | 0.0447% |
| 67,108,864 | 2 m | 1 | 0.905259 | 167.14 | 0.5416% |
| 67,108,864 | 2 m | 4 | 0.900242 | 202.14 | 0.4454% |

The timer includes necessary map grouping, so this is an upper bound on removable CPU, not an index speedup prediction. Even eliminating all measured selection/grouping in the largest single-thread case yields an ideal CPU speedup of only 1.00545x. The earlier standalone R-tree microbenchmark is not material to end-to-end performance at the tested scales. No index patch; no upstream PR. Reopen only with an actual workload showing materially higher share (e.g. very large/frequently repeated queries). CF-02 is independent and unaffected. No claim about other workloads or architectures.
