# P285 fleet recovery review

Frozen base155b2aa9, candidate7f5c2e58. Spec LOCAL-P285/Plan0285 and operator
request for recent-session recovery without conflating shared-cwd views. Standards
AGENTS, policies0005/0006/0014/0016 and docs/agents/runtime-proof.md. Primary
serial Standards/Spec review, no workers; existing identities retain precedence.

## Standards

No independent accepted hard-standard or consequential smell finding. Counter
uses fresh terminal data, no version predicate or new time authority. Placement
uses existing guarded owner; no live operator changes during audit.

## Spec

R1 blocking accepted: one fresh view in another tmux session could be selected as
if it belonged to the old session. Public red demonstrates silent promotion;
now require the fresh unique position's server/session to match the saved view.
No cross-session inference from cwd alone. New negative regression green.
Single fresh peer vs stale saved position and saved layout-only shell errors
already reproduced red/green. Multiple intended coding views remain distinct,
and strong bindings/pending intents remain ahead of recency fallback.

The first packaged affected run had17/18pass with a five-second timeout in the
unchanged standalone self-SIGHUP placement fixture. Focused candidate retry and
pristine installed control both pass. Preserve first failure; don't relabel it.
Final source/package/native qualification follows R1. No second broad review.
