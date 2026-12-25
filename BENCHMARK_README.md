## Synthetic Linux benchmark

CheckBudget runs checks sequentially to reduce overlapping resource demand; it is not a hard RAM limiter. A reproducible benchmark uses three independent Python children, each touching 64 MiB and keeping it resident for 0.45 seconds. On Linux/Python 3.12, four rotated measurements per mode yielded these medians:

| Mode | Wall time | Peak sampled tree RSS | Simultaneous observed processes |
|---|---:|---:|---:|
| Initial release sequential | 1.734s | 81.40 MiB | 2 |
| 0.2 sequential | 1.664s | 81.53 MiB | 2 |
| Separate parallel wrapper | 0.679s | 224.51 MiB | 4 |

The sequential run used roughly 64% less aggregate sampled RSS than this deliberately concurrent comparison, taking about 2.45× as long. This is a memory/concurrency trade-off, **not a speedup claim** against the initial release or a guarantee for other workloads. The parallel wrapper executes the same checks but does not produce CheckBudget reports. Measurements include parent/descendant RSS sampled every 10ms; shared pages can be double-counted and short peaks missed. The first invocation and subsequent warm repetitions were retained; the OS cache was not flushed. Separate 1 MiB/32 MiB streaming-output checks with and without logs showed sampled runner RSS around 11.6–11.7 MiB. Raw results were retained privately, not included in the package.

Measured source versions: initial release commit [a59cd9a](https://github.com/MayankGupta2310/CheckBudget/commit/a59cd9a7b150b825d3c5808634d0a8610427b06b), CLI SHA-256 `438edcc5fa7b9814c13422122701b7b08082a170ac8f5bea0bf8516c11c158f2`; 0.2.0 candidate CLI SHA-256 `5023f3875d4d8aa397066607d9bc3d213c72374ebe8008d6805b7a16a170af3f`.

To reproduce on Linux with readable procfs and Python 3.11+, pass **trusted local Python CLI source files only** (both will be executed):

```sh
python3 benchmarks/benchmark.py --baseline /path/to/older/checkbudget.py \
  --candidate /path/to/newer/checkbudget.py --output benchmark-results.json
```

Use a fresh output file; existing paths are refused. The script generates only the fixed synthetic workload, bounds repetitions (3–10, default 4), and uses a 30-second direct-runner watchdog. It does not enforce a hard system RAM cap or guarantee that every descendant stops on cancellation; the synthetic workers have finite workloads. No real project data is needed. No publishing or network access is performed.
