"""Fixed evidence comparisons. No graph construction or optimizer dependency."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass

from .accuracy import rate
from .membership import canonicalize_membership

CONFIGS = {"G0": "S", "G1": "T", "G2": "T", "G3": "T", "G4": "T", "E-G1": "E", "E-G2": "E"}


@dataclass(frozen=True)
class Partition:
    case: str
    revision: str
    config: str
    rule: str
    seed: int
    attempt: int
    classes: tuple[str, ...]
    membership: tuple[int, ...]

    def __post_init__(self):
        if (
            not self.case
            or not self.revision
            or self.config not in CONFIGS
            or CONFIGS[self.config] != self.rule
            or type(self.seed) is not int
            or not 1 <= self.seed <= 10
            or type(self.attempt) is not int
            or self.attempt < 1
        ):
            raise ValueError("invalid partition identity")
        if (
            type(self.membership) is not tuple
            or not self.classes
            or tuple(sorted(set(self.classes))) != self.classes
            or any(not isinstance(c, str) or not c for c in self.classes)
        ):
            raise ValueError("expected immutable ordered node population")
        canonicalize_membership(list(self.classes), self.membership)

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()

    @property
    def sizes(self):
        return sorted(Counter(self.membership).values())


def splits(partition, writers):
    if writers is None:
        return None
    groups = dict(zip(partition.classes, partition.membership))
    flags = {}
    for entity, owners in sorted(writers.items()):
        owners = set(owners)
        if not entity or not owners.issubset(groups):
            raise ValueError("invalid inventory binding")
        if len(owners) >= 2:
            flags[entity] = len({groups[c] for c in owners}) > 1
    return flags


def split_rate(flags):
    if flags is None:
        return rate(None, None, "missing_inventory")
    return rate(sum(flags.values()), len(flags), "no_eligible_entities")


def difference(before, after):
    a, b = before["value"], after["value"]
    delta = None if a is None or b is None else b - a
    return {
        "before": before,
        "after": after,
        "signed": delta,
        "absolute": abs(delta) if delta is not None else None,
        "percentage_points": 100 * delta if delta is not None else None,
        "reason": None if delta is not None else before["reason"] or after["reason"],
    }


def rescore(partition, original, alternative, *, source, target, expected_hash):
    if not source or not target or partition.fingerprint != expected_hash:
        raise ValueError("missing provenance or stale membership")
    sizes = partition.sizes
    a, b = splits(partition, original), splits(partition, alternative)
    common = entering = leaving = None
    if a is not None and b is not None:
        common = sorted(a.keys() & b.keys())
        entering, leaving = sorted(b.keys() - a.keys()), sorted(a.keys() - b.keys())

    def restricted(flags):
        return split_rate({k: flags[k] for k in common} if common is not None else None)

    if partition.fingerprint != expected_hash or partition.sizes != sizes:
        raise ValueError("partition changed during rescoring")
    return {
        "source": source,
        "target": target,
        "original_hash": expected_hash,
        "verified_hash": partition.fingerprint,
        "sizes": sizes,
        "original_flags": a,
        "rescored_flags": b,
        "entering": entering,
        "leaving": leaving,
        "entering_count": len(entering) if entering is not None else None,
        "leaving_count": len(leaving) if leaving is not None else None,
        "own_denominators": difference(split_rate(a), split_rate(b)),
        "common_entities": common,
        "common": difference(restricted(a), restricted(b)),
    }


def rebuilt(explicit, tracked, reviewed, scope):
    """The same evidence on two independently built matched partitions."""
    if (explicit.case, explicit.revision, explicit.seed, explicit.classes, explicit.config) != (
        tracked.case,
        tracked.revision,
        tracked.seed,
        tracked.classes,
        "E-" + tracked.config,
    ):
        raise ValueError("unmatched rebuilt partitions")
    return {
        "scope": scope,
        "seed": tracked.seed,
        "config": tracked.config,
        "explicit_hash": explicit.fingerprint,
        "tracked_hash": tracked.fingerprint,
        "effect": difference(split_rate(splits(explicit, reviewed)), split_rate(splits(tracked, reviewed))),
    }


def omissions(partition, writers):
    flags = splits(partition, writers)
    before = split_rate(flags)
    return [
        {
            "entity": e,
            "effect": difference(
                before, rate(before["numerator"] - int(flag), len(flags) - 1, "no_remaining_entities")
            ),
        }
        for e, flag in flags.items()
    ]
