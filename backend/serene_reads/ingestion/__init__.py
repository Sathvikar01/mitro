"""Turn an uploaded file into chapters and passages. Pure code: no database, no network."""

from serene_reads.ingestion.build import BuiltBook, build_book, parse_file
from serene_reads.ingestion.model import IngestionError

__all__ = ["BuiltBook", "IngestionError", "build_book", "parse_file"]
