"""Project-specific exceptions.

Raising a named exception (instead of a bare ValueError) lets the UI show a
precise, friendly message and lets tests assert the exact failure.
"""


class DemandSenseError(Exception):
    """Base class for all DemandSense errors."""


class DataLoadError(DemandSenseError):
    """The file could not be read (wrong type, corrupt, too large, empty)."""


class SchemaMappingError(DemandSenseError):
    """Required columns (date, product, quantity) are missing or unmapped."""


class DataValidationError(DemandSenseError):
    """The data failed a blocking validation check."""


class InsufficientDataError(DemandSenseError):
    """Not enough history to fit or evaluate a model honestly."""


class ModelNotFittedError(DemandSenseError):
    """predict() was called on a model that has not been fitted."""
