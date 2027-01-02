"""Stage 7 site accounting. Only the explicit fixture policy is executable."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite

from .stage6_evidence import span_coordinates, tracked_episode_id

POLICY = "synthetic-full-span-v1"
FAMILIES = ("Read", "WriteA", "WriteB")
GROUPS = ("Overall", *FAMILIES, "Writes", "Supported", "SupportedWrites")
KEYS = ("tp", "fp", "fn")


def rate(n, d, reason="empty_denominator"):
    if d is None or not d:
        return {
            "numerator": n,
            "denominator": d,
            "value": None,
            "status": "missing" if d is None else "undefined",
            "reason": reason,
        }
    if not 0 <= n <= d or not isfinite(d):
        raise ValueError("invalid rate operands")
    return {"numerator": n, "denominator": d, "value": n / d, "status": "available", "reason": None}


def scores(tp, fp, fn):
    if any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in (tp, fp, fn)):
        raise ValueError("invalid counts")
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": rate(tp, tp + fp, "no_predictions"),
        "recall": rate(tp, tp + fn, "no_positives"),
        "f1": rate(2 * tp, 2 * tp + fp + fn, "no_positives_or_predictions"),
    }


def micro(rows):
    counts = Counter()
    for row in rows:
        counts.update({key: row[key] for key in KEYS})
    return scores(*(counts[k] for k in KEYS))


@dataclass(frozen=True)
class Site:
    id: str
    file: str
    span: str
    owner: str
    context: str
    mapped_type: str
    family: str
    intent: str = ""
    method: str = ""
    save_span: str = ""
    changes: tuple = ()
    local: str = ""
    lookup_span: str = ""

    def __post_init__(self):
        if not all((self.id, self.file, self.owner)) or self.family not in (
            *FAMILIES,
            "Unsupported",
            "Unresolved",
        ):
            raise ValueError("invalid site identity or family")
        span_coordinates(self.span)
        if self.family in FAMILIES and not (self.context and self.mapped_type):
            raise ValueError("missing binding")
        if self.family == "Unsupported" and self.intent not in ("Read", "Write", ""):
            raise ValueError("invalid intent")
        if self.intent and self.family != "Unsupported":
            raise ValueError("unexpected unsupported intent")
        if self.save_span:
            span_coordinates(self.save_span)
        for change in self.changes:
            span_coordinates(change)
        if self.family == "WriteB":
            if self.span != self.save_span or not self.changes or not self.episode_id:
                raise ValueError("direct B requires closing save and assignments, adjudication required")
            for change in self.changes:
                coords = span_coordinates(change)
                if coords[:2] < span_coordinates(self.lookup_span)[2:] or coords[2:] > span_coordinates(self.span)[:2]:
                    raise ValueError("change outside tracked episode")

    @property
    def episode_id(self):
        if self.family != "WriteB":
            return ""
        return tracked_episode_id(self.file, self.owner, self.method, self.context, self.entity,
                                  self.local, self.lookup_span, self.save_span)

    @property
    def entity(self):
        return self.context + "|" + self.mapped_type

    @property
    def base(self):
        return self.file, self.span, self.owner, self.context, self.mapped_type

    @property
    def write(self):
        return self.family in ("WriteA", "WriteB") or self.intent == "Write"


def match(reference, predictions, files, negatives, *, rule, policy, investigate=False):
    """Return one audit entry per match, unmatched record or excluded record.

    files is the declared review scope. Reference records are already episodes
    (changes are supporting spans). A prediction is never itself a decision.
    """
    if rule not in ("E", "T") or policy != POLICY or type(investigate) is not bool:
        raise ValueError("D7 pending, explicit synthetic policy required")
    return _match_sites(reference, predictions, files, negatives, rule=rule, policy=policy, investigate=investigate)


def _match_sites(reference, predictions, files, negatives, *, rule, policy, investigate=False):
    """Shared matching kernel. Each caller validates its own evidence and policy."""
    if rule not in ("E", "T"):
        raise ValueError("invalid extraction rule")
    if (
        len(set(files)) != len(files)
        or not set(negatives) <= set(files)
        or len(set(negatives)) != len(negatives)
    ):
        raise ValueError("invalid file scope")
    ref_files = {s.file for s in reference}
    if ref_files.intersection(negatives):
        raise ValueError("contradictory negative")
    scope = set(files)
    missing = scope - ref_files - set(negatives)
    audit, indexes = [], []
    uncertain = defaultdict(list)
    lines = defaultdict(list)
    file_flags = defaultdict(set)

    def record(side, site, result, reason, candidates=()):
        row = {
            "file": site.file,
            "side": side,
            "id": site.id,
            "family": site.family,
            "entity": site.entity,
            "owner": site.owner,
            "span": site.span,
            "write": site.write,
            "result": result,
            "reason": reason,
            "candidates": sorted(candidates),
        }
        audit.append(row)
        if site.family == "WriteB":
            row.update(episode_id=site.episode_id, assignment_spans=list(site.changes))
        if reason in ("ambiguous", "indeterminate", "unresolved_prediction"):
            file_flags[site.file].add(reason)
        return row

    for side, sites in (("reference", reference), ("prediction", predictions)):
        index, ids = defaultdict(list), set()
        indexes.append(index)
        for s in sorted(sites, key=lambda x: x.id):
            if s.file not in scope or s.id in ids:
                raise ValueError("duplicate ID or file outside scope")
            ids.add(s.id)
            if s.file in missing:
                record(side, s, "excluded", "missing_review")
            elif s.family == "Unresolved" or (side == "reference" and not (s.context and s.mapped_type)):
                if side == "reference":
                    uncertain[s.base[:3]].append(s)
                record(
                    side, s, "excluded", "indeterminate" if side == "reference" else "unresolved_prediction"
                )
            elif s.family == "Unsupported" and side == "prediction":
                record(side, s, "excluded", "unsupported_prediction")
            elif s.family == "Unsupported" and not s.intent:
                raise ValueError("confirmed unsupported site needs intent")
            elif rule == "E" and s.family == "WriteB":
                record(side, s, "excluded", "outside_rule")
            else:
                index[s.base + (s.family, s.intent, s.episode_id)].append(s)
                if side == "reference" and investigate:
                    lines[s.file, s.owner, s.entity, s.family, span_coordinates(s.span)[0]].append(s.id)

    refs, preds = indexes
    # A shared save is a locator, never a licence to pair by input order.
    for key in refs.keys() | preds.keys():
        if not key[-1]:
            continue
        left, right = refs.get(key, []), preds.get(key, [])
        if len(left) > 1 or len(right) > 1:
            raise ValueError(f"duplicate tracked episode {key[-1]} requires adjudication")
        if left and right and set(left[0].changes).isdisjoint(right[0].changes):
            raise ValueError(f"conflicting assignment evidence for {key[-1]} requires adjudication")
    labels = [defaultdict(list), defaultdict(list)]
    for index, lookup in zip(indexes, labels):
        for key, group in index.items():
            lookup[key[:5]].extend(group)

    reserved = {s.id for k, group in refs.items() if k in preds or len(group) > 1 for s in group}
    for key in sorted(refs.keys() | preds.keys()):
        r, p = refs.get(key, []), preds.get(key, [])
        if len(r) > 1 or len(p) > 1:
            conflicting = sorted(x.id for x in r + p)
            for side, group in (("reference", r), ("prediction", p)):
                for s in group:
                    record(side, s, "excluded", "ambiguous")["conflict_key"] = conflicting[0]
        elif r and p:
            record("prediction", p[0], "tp", "exact", [r[0].id])
        elif r:
            others = [x.id for x in labels[1][r[0].base] if x.family != r[0].family]
            record("reference", r[0], "fn", "wrong_family" if others else "omission", others)
        else:
            s = p[0]
            unknown = [
                x.id
                for x in uncertain[s.base[:3]]
                if (not x.context or x.context == s.context)
                and (not x.mapped_type or x.mapped_type == s.mapped_type)
            ]
            if unknown:
                record("prediction", s, "excluded", "indeterminate", unknown)
                continue
            others = [x.id for x in labels[0][s.base] if x.family != s.family]
            row = record("prediction", s, "fp", "wrong_family" if others else "extra", others)
            if investigate:
                start = span_coordinates(s.span)[0]
                row["investigation_only"] = sorted(
                    i
                    for line in range(start - 3, start + 4)
                    for i in lines.get((s.file, s.owner, s.entity, s.family, line), ())
                    if i not in reserved
                )

    by_file = defaultdict(list)
    for row in audit:
        if row["result"] in KEYS:
            by_file[row["file"]].append(row)
    details, classifications = {}, Counter()
    for file in sorted(scope):
        if file in missing:
            details[file] = {"status": "missing_review", "sites": None}
            continue
        groups = {g: Counter() for g in GROUPS}
        for row in by_file[file]:
            for g in (
                "Overall",
                row["family"] if row["family"] in FAMILIES else None,
                "Writes" if row["write"] else None,
                "Supported" if row["family"] in FAMILIES else None,
                "SupportedWrites" if row["family"] in ("WriteA", "WriteB") else None,
            ):
                if g:
                    groups[g][row["result"]] += 1
        sites = {g: scores(*(c[k] for k in KEYS)) for g, c in groups.items()}
        c = sites["Overall"]
        actual, predicted = bool(c["tp"] + c["fn"]), bool(c["tp"] + c["fp"])
        unknown = file_flags[file] - {"unresolved_prediction"}
        if (
            unknown
            and not (actual and predicted)
            or "unresolved_prediction" in file_flags[file]
            and not predicted
        ):
            verdict = "indeterminate"
        elif not actual and file not in negatives and not predicted:
            verdict = "no_in_rule_reference"
        else:
            verdict = (
                ("tp" if predicted else "fn") if actual else ("fp" if predicted else "negative_agreement")
            )
        classifications[verdict] += 1
        details[file] = {
            "status": verdict,
            "explicit_negative": file in negatives,
            "sites": sites,
            "flags": sorted(file_flags[file]),
        }
    totals = {g: micro(v["sites"][g] for v in details.values() if v["sites"]) for g in GROUPS}
    return {
        "rule": rule,
        "policy": policy,
        "files": details,
        "audit": audit,
        "missing": sorted(missing),
        "counts_by_reason": dict(Counter(r["reason"] for r in audit)),
        "micro": totals,
        "file_accuracy": scores(*(classifications[k] for k in KEYS)),
        "file_agreement": rate(
            classifications["tp"] + classifications["negative_agreement"],
            sum(classifications[k] for k in (*KEYS, "negative_agreement")),
        ),
        "file_decisions": dict(classifications),
    }


def agreement(units, primary, independent, adjudications=()):
    """Inputs are (pre-aligned unit ID, decision) sequences, never inferred negatives."""
    allowed = {*FAMILIES, "Negative", "Unsupported", "Unresolved"}
    scope = set(units)
    if len(scope) != len(units):
        raise ValueError("duplicate unit")

    def index(rows):
        out = defaultdict(list)
        for key, value in rows:
            if key not in scope or value not in allowed:
                raise ValueError("incompatible decision")
            out[key].append(value)
        return out

    a, b, final = map(index, (primary, independent, adjudications))
    audit, categories = [], defaultdict(Counter)
    for key in sorted(scope):
        left, right = a[key], b[key]
        if max(len(left), len(right)) > 1:
            status = "duplicate"
        elif not left or not right:
            status = "missing"
        elif "Unresolved" in left + right:
            status = "indeterminate"
        else:
            status = "agree" if left == right else "disagree"
            categories[left[0]][status] += 1
        if len(final[key]) > 1:
            raise ValueError("duplicate adjudication")
        audit.append(
            {"unit": key, "primary": left, "independent": right, "status": status, "adjudication": final[key]}
        )
    count = Counter(x["status"] for x in audit)
    return {
        "audit": audit,
        "counts": dict(count),
        "primary_coverage": rate(sum(len(v) == 1 for v in a.values()), len(scope)),
        "second_coverage": rate(sum(len(v) == 1 for v in b.values()), len(scope)),
        "diagnostic": rate(count["agree"], count["agree"] + count["disagree"], "no_comparable_decisions"),
        "by_primary": {k: rate(v["agree"], v.total()) for k, v in categories.items()},
        "coefficient": rate(None, None, "no_approved_coefficient"),
    }
