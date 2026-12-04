"""Retrieval service exports."""

from .service import get_record, read_document_region, search_passages, search_records

__all__ = [
    "get_record",
    "read_document_region",
    "search_passages",
    "search_records",
]
