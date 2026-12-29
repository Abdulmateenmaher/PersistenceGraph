"""Isolated synthetic performance measurements for the Stage 7 pipeline.

Engineering diagnostics only: every input is generated in memory with a fixed
seed, nothing is written to the repository, and no result here is empirical
research evidence. Run from the repository root:

    python -m analysis.benchmark_synthetic

Sizes are deliberately bounded so the whole script finishes in a few minutes
on a modest machine.
"""

import gc
import platform
import random
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

from .persistence_graph import accuracy as acc
from .persistence_graph.formal_sampling import FrameRecord, draw_jellyfin_sample
from .persistence_graph.inputs import ExtractionInputs
from .persistence_graph.layers import build_layers
from .persistence_graph.leiden import partition_edges
from .persistence_graph.randomization import run_size_control
from .persistence_graph.rescoring import Partition, rescore, split_rate, splits
from .persistence_graph.sampling_estimates import estimate
from .persistence_graph.writer_recovery import recovery
from .stage7 import ROOT, identity, readiness, run as stage7_run

SEED = 20261229
ROWS = []


def record(name, seconds, detail="", peak_mb=None):
    ROWS.append((name, seconds, detail, peak_mb))
    mem = f" | peak {peak_mb:.1f} MiB" if peak_mb is not None else ""
    print(f"| {name} | {seconds:.3f} s | {detail}{mem} |", flush=True)


def timed(fn, repeats=1):
    best = []
    for _ in range(repeats):
        gc.collect()
        start = time.perf_counter()
        out = fn()
        best.append(time.perf_counter() - start)
    return statistics.median(best), out


def timed_with_memory(fn):
    gc.collect()
    tracemalloc.start()
    start = time.perf_counter()
    out = fn()
    seconds = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return seconds, out, peak / (1024 * 1024)


def synthetic_inputs(n_classes, n_entities, calls_per_class=5, seed=SEED):
    rng = random.Random(seed)
    class_ids = [f"App.Class{i:05d}" for i in range(n_classes)]
    entities = [f"E{e:03d}" for e in range(n_entities)]
    entity_context = {e: f"Ctx{idx // 10}" for idx, e in enumerate(entities)}

    def memberships(max_items):
        result = {}
        for cid in class_ids:
            take = rng.randint(0, max_items)
            result[cid] = frozenset(rng.sample(entities, take)) if take else frozenset()
        return result

    accesses = {"T": memberships(4), "E": memberships(3)}
    writers = {"T": memberships(2), "E": memberships(1)}
    calls, seen = [], set()
    while len(calls) < n_classes * calls_per_class:
        a, b = rng.randrange(n_classes), rng.randrange(n_classes)
        if a == b:
            continue
        key = (min(a, b), max(a, b), len(calls))
        if key in seen:
            continue
        seen.add(key)
        calls.append({"siteid": f"s{len(calls)}", "caller": class_ids[a], "target": class_ids[b]})
    return ExtractionInputs(
        input_dir=Path("."),
        input_hashes={},
        class_ids=class_ids,
        class_meta={c: {"project": "Synthetic", "symbol": c} for c in class_ids},
        calls=calls,
        accesses=accesses,
        writers=writers,
        entity_context=entity_context,
    )


def bench_layers():
    for n in (200, 800, 2000):
        inputs = synthetic_inputs(n, 40)
        seconds, (layers, configs) = timed(lambda: build_layers(inputs), repeats=2)
        record(f"build_layers (n={n} classes, {len(inputs.calls)} calls)", seconds,
               f"S edges={len(layers.s or {})}, P edges={len(layers.p_t or {})}, Q edges={len(layers.q_t or {})}")


def bench_partition():
    rng = random.Random(SEED)
    for n in (200, 1000, 3000):
        nodes = [f"C{i}" for i in range(n)]
        edges, seen = [], set()
        while len(edges) < 3 * n:
            a, b = rng.randrange(n), rng.randrange(n)
            if a == b or (a, b) in seen or (b, a) in seen:
                continue
            seen.add((a, b))
            edges.append((nodes[a], nodes[b], round(rng.uniform(0.05, 1.0), 6)))
        seconds, (vector, _, _) = timed(lambda: partition_edges(nodes, edges, 1))
        record(f"partition_edges Leiden (n={n}, {len(edges)} edges)", seconds,
               f"communities={len(set(vector))}")


def bench_match_and_recovery():
    rng = random.Random(SEED)
    files = [f"src/Module{m}/File{f}.cs" for m in range(4) for f in range(10)]
    ref_files, negatives = files[:38], files[38:]
    contexts = [f"Ctx{c}" for c in range(4)]
    types = [f"Type{t}" for t in range(6)]

    def site(idx, where, ident):
        line = idx * 3 + 1
        family = ("Read", "WriteA", "WriteB")[idx % 3]
        return acc.Site(
            id=f"{where}{ident}", file=files[idx % 38],
            span=f"{line}:5-{line}:40", owner=f"App.Owner{idx % 60}",
            context=contexts[idx % 4], mapped_type=types[idx % 6], family=family,
        )

    reference = [site(i, "r", i) for i in range(2000)]
    dropped = set(reference[::10])  # every tenth reference is missed
    predictions = [site(i, "p", i) for i in range(2000) if reference[i] not in dropped]
    predictions += [site(5000 + i, "p", 5000 + i) for i in range(100)]
    result_holder = {}

    def do_match():
        result_holder["result"] = acc.match(
            reference, predictions, files, negatives, rule="T", policy=acc.POLICY, investigate=True)
        return result_holder["result"]

    seconds, result = timed(do_match, repeats=2)
    record("accuracy.match (2000 refs / ~1900 preds, 40 files)", seconds,
           f"micro Writes TP={result['micro']['Writes']['tp']}")

    universe = {}
    for s in reference:
        universe.setdefault(s.entity, set()).add(s.file)
    universe = {e: tuple(sorted(fs)) for e, fs in universe.items()}
    seconds, rec = timed(lambda: recovery(result, universe), repeats=2)
    record("writer_recovery.recovery (writer/pair/set recovery)", seconds,
           f"entities={len(rec['entities'])}, eligible={rec['writers'] is not None}")


def bench_estimate():
    frame = [FrameRecord(f"src/F{i:04d}.cs", i % 4 in (0, 1), i % 4 in (0, 2)) for i in range(1600)]
    draw = draw_jellyfin_sample(frame, cap_per_cell=15)  # approved maximum cap
    manifest = draw.to_manifest()
    rng = random.Random(SEED)
    observations = {}
    for cell in draw.cells.values():
        for path in cell["drawn"]:
            observations[path] = acc.scores(rng.randint(0, 3), rng.randint(0, 2), rng.randint(0, 2))
    seconds, out = timed(lambda: estimate(manifest, observations), repeats=3)
    record("sampling_estimates.estimate (1600-file frame, cap 15/cell)", seconds,
           f"status={out['status']}, drawn={sum(len(c['drawn']) for c in draw.cells.values())}")


def bench_randomization():
    rng = random.Random(SEED)
    membership = [0] * 40 + [1] * 30 + [2] * 30 + [3] * 20
    pairs = [(rng.randrange(120), rng.randrange(120)) for _ in range(300)]
    pairs = [(a, b) for a, b in pairs if a != b]

    def metric(vector):
        return sum(1 for a, b in pairs if vector[a] != vector[b]) / len(pairs)

    seconds, summary = timed(
        lambda: run_size_control(membership, metric, seed=1_000_101, n_shuffles=1000))
    record("run_size_control (n=120, 1000 shuffles)", seconds,
           f"observed={summary['observed']:.3f}, mean={summary['shuffle_mean']:.3f}")


def bench_rescore():
    rng = random.Random(SEED)
    classes = tuple(f"C{i:04d}" for i in range(900))
    membership = tuple(rng.randrange(40) for _ in classes)
    partition = Partition("Synthetic", "bench00", "G2", "T", 1, 1, classes, membership)

    def writers():
        inv = {}
        for e in range(40):
            inv[f"E{e}"] = sorted(rng.sample(classes, rng.randint(2, 9)))
        return inv

    original, alternative = writers(), writers()
    seconds, out = timed(lambda: rescore(partition, original, alternative,
                                         source="T", target="reviewed", expected_hash=partition.fingerprint),
                         repeats=3)
    record("rescoring.rescore (900 classes, 40 entities)", seconds,
           f"own split {out['own_denominators']['before']['value']} -> {out['own_denominators']['after']['value']}")
    seconds, _ = timed(lambda: (splits(partition, original), split_rate(splits(partition, original))), repeats=3)
    record("rescoring.splits + split_rate (900 classes)", seconds)


def bench_end_to_end():
    meta = identity(readiness(ROOT / "protocol"))
    with tempfile.TemporaryDirectory(prefix="pg-bench-") as tmp:
        dest = Path(tmp) / "case"
        seconds, summary = timed(lambda: stage7_run("synthetic-test", output=dest))
        total_bytes = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
        # Peak memory measured in a separate instrumented run: tracemalloc
        # inflates wall time several-fold, so its duration is discarded.
        _, _, peak = timed_with_memory(lambda: stage7_run("synthetic-test", output=Path(tmp) / "case2"))
        record("stage7 synthetic-test end-to-end (evaluate+export+validate)", seconds,
               f"attempts={summary['attempts']}, files={summary['files']}, bytes={total_bytes:,}",
               peak_mb=peak)


def environment():
    import igraph

    mem = "n/a"
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem = f"{int(line.split()[1]) // 1024} MiB"
                break
    except OSError:
        pass
    print(f"Environment: {platform.platform()} | Python {platform.python_version()} | "
          f"igraph {igraph.__version__} | CPUs={__import__('os').cpu_count()} | RAM={mem}")
    print(f"Interpreter: {sys.executable}\n")


def main():
    print("PersistenceGraph synthetic benchmarks (engineering only, not research evidence)\n")
    environment()
    bench_layers()
    bench_partition()
    bench_match_and_recovery()
    bench_estimate()
    bench_randomization()
    bench_rescore()
    bench_end_to_end()
    slowest = max(ROWS, key=lambda r: r[1])
    print(f"\nSlowest component: {slowest[0]} ({slowest[1]:.3f} s). "
          "All inputs synthetic; see docs/synthetic-performance-report.md.")


if __name__ == "__main__":
    main()
