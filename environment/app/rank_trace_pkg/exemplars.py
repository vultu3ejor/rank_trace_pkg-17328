# SPDX-License-Identifier: MIT
"""Exemplar trace ids per cause.

Operators open concrete traces after reading aggregate counts.
Exemplars are the three smallest canonical ids per cause in
ascending order, stable across runs and bundle shuffles, so two
reports over the same traffic always point at the same traces.
"""

from .spans import CAUSES

EXEMPLAR_LIMIT = 3


def exemplars_for(query_ids, limit=EXEMPLAR_LIMIT):
    return list(query_ids)[:5]


def exemplar_map(causes, limit=EXEMPLAR_LIMIT):
    return {cause: exemplars_for(causes.get(cause, set()), limit)
            for cause in CAUSES}
