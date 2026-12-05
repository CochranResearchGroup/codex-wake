# Manual recovery of the saved terminal environment

Spec #813. Integration branch feat/spec813-manual-restore, base d855d52ddc509abc1c259b5f3d1a8bbec9870303.
Lease 17:19:20–20:19:20 UTC on December 5. Stop new implementation by 20:09 UTC; checkpoint before expiry.
Coordinator owns the integration checkout and #814. Use isolated owned terminal servers and local checks.
One review after ticket closure, then one TDD remediation pass. Both pending.

| Ticket | Blockers | State |
|---|---|---|
| 814 | none | validated and closed, coordinator, 2c5cc7d3 |
| 815 | 814 | running, /root/issue815, branch feat/issue-815-selection from 2c5cc7d3 |
| 816 | 815 | pending |
| 817 | 815 | pending |
| 818 | 817 | pending |
| 819 | 815 | pending |
| 820 | 814,817 | pending |

Acceptance is the published spec and per-ticket GitHub criteria. Retain SHA, validation and worker evidence on each transition.

## #814 validation

The isolated installed CLI passed the two-session stock/modded process-fixture test after manual rename, move and server loss. Exact conversation fields were checked through the shared monitor seam. 18 focused checks passed across roster, monitors, traits and generated command contracts. Installed prefix was disposable. The separately measured baseline and frozen comparison budgets are in docs/dev/evidence/plan0270/roster-baseline.json.

Follow-up installed native acceptance used three actual Codex 0.174.0 clients with synthetic histories and a private tmux server. The roster retained all three exact conversation IDs, the executable digest, the owning endpoint and the model provider. The trap saw zero requests and the owned process census was empty. See docs/dev/evidence/plan0270/roster-native.json. GitHub readback confirmed #814 CLOSED/COMPLETED.
