"""
app.llm package - Optional LLM Integration

Provides optional LLM support for query normalization and result explanation.
All LLM features are OPTIONAL and can be disabled via ENABLE_LLM=false.

CRITICAL CONSTRAINT:
  - LLM NEVER generates SQL
  - LLM NEVER accesses database directly
  - LLM output is ALWAYS validated before use
"""

from app.llm.normalizer import normalize_query, init_normalizer
from app.llm.explainer import explain_results, init_explainer

__all__ = [
    "normalize_query",
    "init_normalizer",
    "explain_results",
    "init_explainer",
]
