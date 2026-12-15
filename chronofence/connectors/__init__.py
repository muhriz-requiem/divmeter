"""Data connectors.

A connector's only job is to produce :class:`~chronofence.schema.SourceRecord`
objects with honest ``published_at`` values. Everything downstream is the
store's problem.
"""

from __future__ import annotations

from .base import HttpClient
from .edgar import EdgarConnector, html_to_text, normalize_cik
from .fred import FredConnector
from .gdelt import GdeltConnector

__all__ = [
    "EdgarConnector",
    "FredConnector",
    "GdeltConnector",
    "HttpClient",
    "html_to_text",
    "normalize_cik",
]
