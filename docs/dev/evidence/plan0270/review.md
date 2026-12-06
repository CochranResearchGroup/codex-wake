# Manual restore review

One review covered d855d52d...affb1cf2, including all seven closed implementation tickets. The approved requirements are in issue #813. Two independent reviewers assessed the frozen diff and the coordinator checked their findings.

## Standards

- **Blocking, high.** App-owner recovery omitted the actual server generation. A later deliberate close could be associated with the obsolete window. Verify through installed owner recovery and history after a close.
- **Blocking, high.** An anonymous SSH client could reuse cached thread names after a rename introduced an ambiguous match. Verify fresh name and working-directory evidence through the destination inventory and source selection.
- **Nonblocking, low.** Foreground SSH TTY and process-group checks are duplicated across the Codex and mux receivers. Consolidate only where the plain-shell fix needs exactly the same proof.

## Spec

- **Blocking, high.** Two saved same-title shell windows could claim one survivor and release the recovery pin. The same ambiguity also affects placement of a native conversation when a neighbor's idle shell survives. Verify saved selection and actual indices.
- **Blocking, high.** Direct SSH could displace an unrelated shell on a matching index and cwd. Verify preview and actual placement with an occupied original slot.
- **Blocking, medium.** Two ordinary SSH shell views lacked a recorded destination TTY, even on a registered destination. Verify their distinct terminals and ensure exact conversation recovery still proceeds independently.

Standards has two blocking findings and one nonblocking finding. Spec has three blocking findings. The highest severity on each axis is high.
