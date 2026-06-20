# Kept as a thin shim — logic has moved into concept_extractor.analyze_and_extract.
from .concept_extractor import analyze_and_extract
from .models import NewsItem


def analyze(item: NewsItem) -> str:
    # Returns the Analysis directly; orchestrator no longer uses this module.
    raise NotImplementedError("Use concept_extractor.analyze_and_extract directly.")
