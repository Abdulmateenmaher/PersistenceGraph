"""Error types for the PersistenceGraph graph-construction pipeline."""


class GraphInputError(ValueError):
    """Raised when a required input file or record is missing, malformed or inconsistent."""

    pass
