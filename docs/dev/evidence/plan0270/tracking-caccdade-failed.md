# Exact-package follow-up failure

The unmodified caccdade package comparison failed first-pair idle memory, remote lifecycle and outage-schedule checks. Its enabled idle peak included Python 39,268,352 bytes, SSH 7,979,008 bytes, tmux clients 15,044,608 bytes and Bash 4,034,560 bytes. The disabled idle peak included Python 38,735,872 bytes, tmux clients 10,027,008 bytes and Bash 4,022,272 bytes. Added memory was 13,541,376 bytes against the frozen 8,388,608-byte limit. There was no duplicate pre-exec Python image.

One healthy change-phase SSH request failed before a destination receiver/native peer could be recorded. The following intentional outage therefore inherited a 60-second backoff and advanced to 120 and 240 seconds. The original verifier reports these two additional failures. A successor must pass all original checks.

After the first pair completed, three short regression runs totaling several seconds competed with the second enabled arm while a bounded launch serialization fix was developed. Its CPU measurements are diagnostic. This does not alter the completed first-pair memory failure. All raw arms and their exact installed source hashes are retained in the JSON report. No failed measurement was dropped or relabeled as acceptance.
