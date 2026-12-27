"""PersistenceGraph Stage 3: weighted graph construction from Stage 2 extraction outputs.

The C# extractor owns source analysis; this package owns only the approved mathematical model
(raw structural/access/write layers, normalization, the five graph configurations G0-G4,
edge-difference analysis, and structural-connectivity diagnostics). See docs/mathematical-model.md.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
