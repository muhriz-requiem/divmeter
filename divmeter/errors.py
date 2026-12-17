"""Exception types. Every failure names the boundary that was crossed."""

from __future__ import annotations


class DivmeterError(Exception):
    """Base class for all library errors."""


class SchemaError(DivmeterError):
    """A record is malformed, ambiguous, or internally inconsistent."""


class RecordConflict(SchemaError):
    """The same logical record version was written twice with different content."""


class TemporalLeakError(DivmeterError):
    """A strict context contained information that did not exist at the decision time."""

    def __init__(self, message: str, findings: list | None = None) -> None:
        super().__init__(message)
        self.findings = findings or []
