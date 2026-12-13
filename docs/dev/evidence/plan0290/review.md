# P290 primary review

Fixed point origin/main e1009e4f. Source: observed monitor crash at durable
sequence10000 during authorized P289 deployment, retained rollback journal.
Standards: no accepted blockers. One existing history abstraction owns all
storage-path resolution. File/record bounds and scope qualification unchanged.
Spec: no accepted blockers. New segment directories hold at most10000 sequential
events; existing flat files remain untouched and have lookup precedence. History
and interrupted pointer replay use the same path resolver. No compaction,
sequence reuse, identity inference or native executable changes.
Compatibility: schema1 pointer and event payloads remain unchanged; readers must
understand segmented paths after rollover. Older builds already stop writing at
this boundary and cannot traverse new segment files. Rollback retains all files;
monitor remains contained if a rollover-aware deployment cannot be established.
Tests: public BindingHistory regression red on binding_history_capacity, green
with full linked history and interrupted publication recovery.57focused tests
PASS10.895s. Private production-journal replay retained all10000legacy files and
appended19events in a segment. Raw identities remain outside Git.
Review performed serially by primary, no delegated independence claimed.
