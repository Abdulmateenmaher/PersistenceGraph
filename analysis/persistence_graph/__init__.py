"""PersistenceGraph Stages 3-4: weighted graph construction and Leiden partitioning.

Stage 3 builds the weighted graphs (layers, normalization, configurations G0-G4,
edge differences, connectivity) from Stage 2 extraction outputs. Stage 4 partitions
those graphs with the approved reproducible Leiden configuration (see
docs/leiden-clustering.md). The C# extractor owns source analysis; this package owns
only the mathematical model and its partitioning. See docs/mathematical-model.md.
"""

__version__ = "0.2.0"

__all__ = ["__version__"]
