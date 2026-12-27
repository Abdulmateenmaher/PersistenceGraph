"""CSV/JSON exports for the graph-construction pipeline.

Deterministic layout (Rule T primary at top level; Rule E replay under rule-E/):
  nodes.csv                  every eligible class incl. isolated ones, with G0 connectivity
  structural-raw.csv         raw distinct call-site counts (positive edges only)
  access-raw.csv             Rule T raw Jaccard access similarities
  writes-raw.csv             Rule T raw Jaccard write similarities
  S.csv P.csv Q.csv          normalized layers (Rule T identifiers; header-only when unavailable)
  G0.csv ... G4.csv          the five configurations (Rule T)
  rule-E/access-raw.csv, rule-E/writes-raw.csv, rule-E/P.csv, rule-E/Q.csv,
  rule-E/G1.csv, rule-E/G2.csv
  edge-differences.csv       per-pair signed differences at tolerances 1e-13 / 1e-12 / 1e-11
  writer-connectivity.csv    Rule T writer classes with G0 connectivity
  entity-connectivity.csv    Rule T entity groups A/B/C/D
  graph-summary.json         layer/configuration availability, contrasts, invariants
  graph-manifest.json        input hashes, tool/python versions, output hashes

Floats are written with repr() (shortest round-trip, unrounded). Rows are sorted ordinally.
Unavailable layers/configurations produce a header-only CSV and are recorded as unavailable
in graph-summary.json; no weight is ever redistributed.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .connectivity import ClassConnectivity, EntityConnectivity
from .differences import TOLERANCES, ContrastResult, classify
from .inputs import ExtractionInputs
from .layers import EdgeMap, GraphConfigurations, LayerSet

EDGE_HEADER = ["ClassA", "ClassB", "Weight"]


def fmt(value: float) -> str:
    return repr(float(value))


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _edge_rows(class_ids: list[str], edge_map: EdgeMap) -> list[list[str]]:
    return [
        [class_ids[i], class_ids[j], fmt(weight)]
        for (i, j), weight in sorted(edge_map.items())
    ]


def write_exports(
    output_dir: Path,
    inputs: ExtractionInputs,
    layers: LayerSet,
    configs: GraphConfigurations,
    contrasts: list[ContrastResult],
    higher_map: dict[str, EdgeMap | None],
    lower_map: dict[str, EdgeMap | None],
    per_class: dict[str, ClassConnectivity],
    entities: list[EntityConnectivity],
) -> list[str]:
    """Writes all per-graph CSVs. Returns the sorted list of relative paths written."""
    class_ids = inputs.class_ids

    node_rows: list[list[str]] = []
    for class_id in class_ids:
        conn = per_class[class_id]
        meta = inputs.class_meta[class_id]
        node_rows.append(
            [
                class_id,
                meta["project"],
                meta["symbol"],
                str(conn.degree),
                fmt(conn.strength),
                conn.component_id,
                str(conn.component_size),
                str(conn.isolated).lower(),
                str(len(inputs.accesses_of("T", class_id))),
                str(len(inputs.writers_of("T", class_id))),
            ]
        )
    _write_csv(
        output_dir / "nodes.csv",
        ["ClassId", "Project", "Symbol", "Degree", "Strength", "ComponentId", "ComponentSize", "Isolated", "AccessEntityCountT", "WriteEntityCountT"],
        node_rows,
    )

    structural_rows = [
        [class_ids[i], class_ids[j], str(count)]
        for (i, j), count in sorted(layers.structural_raw.items())
    ]
    _write_csv(output_dir / "structural-raw.csv", EDGE_HEADER, structural_rows)
    _write_csv(output_dir / "access-raw.csv", EDGE_HEADER, _edge_rows(class_ids, layers.access_raw_t))
    _write_csv(output_dir / "writes-raw.csv", EDGE_HEADER, _edge_rows(class_ids, layers.writes_raw_t))
    _write_csv(output_dir / "rule-E" / "access-raw.csv", EDGE_HEADER, _edge_rows(class_ids, layers.access_raw_e))
    _write_csv(output_dir / "rule-E" / "writes-raw.csv", EDGE_HEADER, _edge_rows(class_ids, layers.writes_raw_e))

    def write_layer(relative: str, edge_map: EdgeMap | None) -> None:
        _write_csv(output_dir / relative, EDGE_HEADER, _edge_rows(class_ids, edge_map) if edge_map else [])

    write_layer("S.csv", layers.s)
    write_layer("P.csv", layers.p_t)
    write_layer("Q.csv", layers.q_t)
    write_layer("G0.csv", configs.g0)
    write_layer("G1.csv", configs.g1_t)
    write_layer("G2.csv", configs.g2_t)
    write_layer("G3.csv", configs.g3_t)
    write_layer("G4.csv", configs.g4_t)
    write_layer("rule-E/P.csv", layers.p_e)
    write_layer("rule-E/Q.csv", layers.q_e)
    write_layer("rule-E/G1.csv", configs.g1_e)
    write_layer("rule-E/G2.csv", configs.g2_e)

    difference_rows: list[list[str]] = []
    for result in contrasts:
        higher = higher_map[result.name]
        lower = lower_map[result.name]
        for pair in sorted(result.differences.keys()):
            i, j = pair
            difference = result.differences[pair]
            for tolerance in TOLERANCES:
                difference_rows.append(
                    [
                        result.name,
                        repr(tolerance),
                        class_ids[i],
                        class_ids[j],
                        fmt(higher.get(pair, 0.0) if higher else 0.0),
                        fmt(lower.get(pair, 0.0) if lower else 0.0),
                        fmt(difference),
                        classify(difference, tolerance),
                    ]
                )
    _write_csv(
        output_dir / "edge-differences.csv",
        ["Contrast", "Tolerance", "ClassA", "ClassB", "HigherWeight", "LowerWeight", "Difference", "Classification"],
        difference_rows,
    )

    writer_rows: list[list[str]] = []
    for class_id in class_ids:
        conn = per_class[class_id]
        for entity_id in sorted(inputs.writers_of("T", class_id)):
            writer_rows.append(
                [
                    "T",
                    class_id,
                    inputs.entity_context.get(entity_id, ""),
                    entity_id,
                    str(conn.degree),
                    fmt(conn.strength),
                    conn.component_id,
                    str(conn.component_size),
                    str(conn.isolated).lower(),
                ]
            )
    _write_csv(
        output_dir / "writer-connectivity.csv",
        ["Rule", "WriterClassId", "ContextId", "EntityId", "Degree", "Strength", "ComponentId", "ComponentSize", "Isolated"],
        writer_rows,
    )

    entity_rows: list[list[str]] = []
    for entity in entities:
        entity_rows.append(
            [
                "T",
                entity.context_id,
                entity.entity_id,
                str(entity.writer_count),
                ";".join(entity.writers),
                str(entity.in_group_a).lower(),
                str(entity.in_group_b).lower(),
                str(entity.in_group_c).lower(),
                str(entity.in_group_d).lower(),
            ]
        )
    _write_csv(
        output_dir / "entity-connectivity.csv",
        ["Rule", "ContextId", "EntityId", "WriterCount", "Writers", "InGroupA", "InGroupB", "InGroupC", "InGroupD"],
        entity_rows,
    )

    written = sorted(
        str(path.relative_to(output_dir)).replace("\\", "/")
        for path in output_dir.rglob("*.csv")
    )
    return written
