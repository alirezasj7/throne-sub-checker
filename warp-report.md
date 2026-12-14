# WarpScout · 2026-12-14

[WarpScout v0.19.0](https://github.com/vernette/warpscout/releases/tag/v0.19.0) with local Windows interface binding. IPv4 sample, including earlier endpoints. Counts are protocol and endpoint tests. No IPv6 route was available.

| Mode | Checked | Initial tunnel success | Five downloads |
|---|---:|---:|---:|
| wg | 32 | 11 | 0 |
| awg | 32 | 7 | 0 |
| awg31 | 32 | 7 | 0 |
| masque | 14 | 0 | 0 |
| masque-h2 | 72 | 0 | 0 |
| nested-wg | 1 | 0 | 0 |
| nested-awg | 1 | 0 | 0 |
| nested-awg31 | 1 | 0 | 0 |

Nested tests used AWG as the outer tunnel. All initial successes failed the subsequent HTTPS check or interrupted the five-file sequence. The additional built-in AWG speed test yielded no throughput measurement. No entries were added to [the subscription](sub.txt).

## Diagnostic results only

These addresses are not verified for sustained traffic.

| Mode | Endpoint | Tunnel RTT (ms) | Loss |
|---|---|---:|---:|
| wg | 8.6.112.247:2408 | 76.3 | 0% |
| wg | 8.35.211.188:500 | 89.6 | 0% |
| wg | 8.6.112.152:500 | 89.5 | 0% |
| wg | 8.39.214.206:2408 | 153.5 | 0% |
| wg | 8.47.69.1:2408 | 157.7 | 0% |
| wg | 8.39.204.83:2408 | 166.0 | 0% |
| wg | 188.114.97.175:2408 | 204.4 | 0% |
| wg | 188.114.96.190:2408 | 237.1 | 0% |
| wg | 188.114.96.60:2408 | 239.0 | 0% |
| wg | 188.114.97.223:2408 | 243.6 | 0% |
| wg | 188.114.96.72:2408 | 254.5 | 0% |
| awg | 188.114.98.113:2408 | 56.1 | 0% |
| awg | 8.35.211.19:500 | 95.9 | 0% |
| awg | 8.34.70.210:500 | 103.5 | 0% |
| awg | 8.34.146.203:1701 | 169.7 | 20% |
| awg | 188.114.96.190:2408 | 198.7 | 0% |
| awg | 188.114.96.60:2408 | 198.1 | 0% |
| awg | 188.114.96.72:2408 | 203.8 | 0% |
| awg31 | 8.35.211.19:500 | 66.8 | 0% |
| awg31 | 8.47.69.227:2408 | 214.1 | 0% |
| awg31 | 8.47.69.112:2408 | 228.3 | 0% |
| awg31 | 188.114.97.132:2408 | 176.2 | 10% |
| awg31 | 8.34.70.213:2408 | 50.8 | 20% |
| awg31 | 188.114.96.60:2408 | 216.9 | 0% |
| awg31 | 188.114.96.72:2408 | 213.1 | 10% |
