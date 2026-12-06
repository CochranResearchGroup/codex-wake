# Serialized-launch qualification

The exact installed 1f856ce0 package passed 35 of 36 frozen checks. First-pair change CPU exceeded the +1.0 percentage-point ceiling. Every memory, remote lifecycle, outage and cleanup check passed. All four arms completed without retries or competing test work. The original limits remain unchanged.

| Pair | Phase | CPU disabled / enabled (%) | Conservative added CPU (pp) | Added RSS (bytes) |
|---|---|---|---|---|
| 1 | idle | 2.321 / 1.890 | -0.408760 | 6217728 |
| 1 | changes | 2.764 / 3.978 | +1.241295 | 4927488 |
| 1 | outage | 2.429 / 2.861 | +0.456060 | 4259840 |
| 2 | idle | 2.366 / 1.704 | -0.638347 | 6397952 |
| 2 | changes | 3.703 / 3.255 | -0.410890 | 4145152 |
| 2 | outage | 2.599 / 2.398 | -0.174872 | -4255744 |

The process gate removed the finite tmux-client overlap seen in the preceding caccdade idle-memory failure. A bounded function-cost profile follows this failed comparison to identify remaining burst CPU. This receipt remains a failure.
