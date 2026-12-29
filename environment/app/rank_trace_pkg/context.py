# SPDX-License-Identifier: MIT
# Correlation helpers. Baseline groups by the raw identifier text, which
# splits one query into several traces because each stage formats it
# differently. That is the first observability gap to close.


def canonical_id(raw):
    return str(raw).strip().lower()
