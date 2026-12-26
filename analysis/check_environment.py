"""Stage 0 environment check: import the pinned igraph and report versions."""

import igraph as ig


def main() -> int:
    print(f"python_igraph={ig.__version__}")
    print(f"igraph_c_library={ig.__igraph_version__}")
    print(f"leiden_available={hasattr(ig.Graph, 'community_leiden')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
