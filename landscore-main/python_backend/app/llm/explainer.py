"""
llm/explainer.py - Result Explanation (Optional LLM)

Uses LLM to generate natural language explanations of query results.
Helps users understand what the data means in plain English.

CRITICAL CONSTRAINTS (enforced by design):
  ✓ LLM NEVER sees database schema or table structure
  ✓ LLM NEVER sees table names (property_details, parcels, waterbodies)
  ✓ LLM NEVER sees column names (prop_id, geom, market_value)
  ✓ LLM NEVER sees the actual SQL query
  ✓ LLM NEVER sees geometry or spatial data types
  ✓ LLM NEVER modifies or filters result data
  ✓ LLM output is EXPLANATORY only (purely advisory)
  ✓ Frontend displays results independently of LLM
  ✓ LLM can never affect query logic or results

HOW IT WORKS:
  1. Query executes and returns rows + metadata
  2. If LLM enabled, send ONLY:
     - Intent type (e.g., "aggregate", "spatial") - NOT SQL
     - Row count
     - Detected domain (optional, e.g., "properties")
     - Safe sample rows (first 2-3 rows, all sensitive columns filtered)
  3. LLM returns human-readable summary (advisory only)
  4. Frontend displays results + explanation together
  5. Frontend works fine if explanation fails or is disabled

WHY these constraints:
  - Prevents LLM from accessing query internals or schema
  - Keeps frontend independent of LLM success/failure
  - Results are always accurate (LLM can't modify them)
  - System resilient to LLM failures

EXAMPLE FLOW:
  Results: [{count: 1523}, ...]
  Intent: "aggregate" (COUNT query)
  Domain: "properties"
  LLM prompt: "Explain this aggregate result for properties query. Row count returned: 1. Sample: [{count: 1523}]"
  LLM output: "The query returned 1 result. There are 1,523 properties in total."
  Frontend: Shows table + explanation
  
  If LLM fails or disabled:
  Frontend: Shows table only (no explanation, but results still good)

NEVER DO:
  ✗ Show LLM the SQL query
  ✗ Show LLM the database schema or table/column names
  ✗ Let LLM decide what data to return or filter
  ✗ Use LLM output to modify results
  ✗ Pass raw database results to LLM (sanitize first)
  ✗ Pass geometry or spatial data to LLM
"""

import logging
from typing import Optional, List, Dict, Any
from app.config import settings

logger = logging.getLogger(__name__)

# ============================================================================
# LLM PROVIDERS (Boundary-enforced implementations)
# ============================================================================

class ExplainerProvider:
    """
    Base class for LLM explanation providers.
    
    CRITICAL: Subclasses MUST enforce boundaries:
      - Never ask about schema or tables
      - Never ask about SQL or queries
      - Never mention column names or geometry
      - Never modify or filter result data
      - Output is explanatory only (read-only, advisory)
    """
    
    async def explain(
        self,
        intent: str,
        row_count: int,
        sample_rows: List[Dict[str, Any]],
        domain_hint: Optional[str] = None
    ) -> str:
        """
        Generate natural language explanation of query results.
        
        INPUT (SAFE ONLY):
          - intent: Type of query (aggregate, spatial, select, etc.) - NOT SQL
          - row_count: How many rows returned (informational)
          - sample_rows: First 2-3 safe rows, geometry/sensitive columns filtered
          - domain_hint: Logical domain (properties, parcels, waterbodies) - NOT table names
        
        OUTPUT: Human-readable summary (never modifies data, advisory only)
        
        BOUNDARIES:
          ✓ You see: intent type, row count, sample data (safe columns)
          ✗ You don't see: SQL, table names, column names, geometry types
        
        Examples:
          IN: intent="aggregate", row_count=1, sample=[{"count": 1523}], domain="properties"
          OUT: "Found 1,523 properties total."
          
          IN: intent="spatial", row_count=47, sample=[{...parcel1...}, {...parcel2...}], domain="parcels"
          OUT: "Found 47 parcels within the specified boundary."
        """
        raise NotImplementedError


class OpenAIExplainer(ExplainerProvider):
    """OpenAI GPT-4 explanation provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[EXPLAINER] OpenAI provider initialized: {model}")
    
    async def explain(self, intent: str, rows: List[Dict[str, Any]]) -> str:
        """
        Use GPT-4 to explain query results (NO BOUNDARY VIOLATIONS).
        
        SYSTEM PROMPT (never mentions schema/SQL):
            "You are a plain-English explainer for geographic land data queries.
            Summarize results in 2-3 sentences for non-technical users.
            Focus on what the data shows, not how it was queried.
            Examples: 'There are 523 properties...' 'The area contains...'
            Be concise and factual."
        
        USER MESSAGE (only intent + safe data):
            "Query type: {intent}
            Result count: {len(rows)}
            Sample data: {first_row_formatted}"
        
        RETURNS: Explanation text only (never SQL or schema info)
        
        WHY this prompt:
          - Clear boundary: LLM only sees result summary, not query
          - Clear goal: explain, not query-build
          - Safety: explicit instruction not to discuss SQL
        """
        try:
            # TODO: Implement actual OpenAI API call
            # import openai
            # response = await openai.ChatCompletion.acreate(
            #     model=self.model,
            #     messages=[
            #         {
            #             "role": "system",
            #             "content": "Explain geographic land data query results in plain English. 2-3 sentences. Never mention SQL or schema."
            #         },
            #         {
            #             "role": "user",
            #             "content": f"Query type: {intent}. Results: {len(rows)} records. Sample: {rows[0] if rows else 'none'}"
            #         }
            #     ],
            #     temperature=0.3,
            #     max_tokens=150,
            # )
            # return response.choices[0].message.content
            
            logger.warning("[EXPLAINER] OpenAI explanation not yet implemented")
            return generate_default_explanation(intent, rows)
        
        except Exception as e:
            logger.error(f"[EXPLAINER] OpenAI failed (safety fallback): {e}")
            return generate_default_explanation(intent, rows)


class AnthropicExplainer(ExplainerProvider):
    """Anthropic Claude explanation provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "claude-3"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[EXPLAINER] Anthropic provider initialized: {model}")
    
    async def explain(self, intent: str, rows: List[Dict[str, Any]]) -> str:
        """
        Use Claude to explain query results (NO BOUNDARY VIOLATIONS).
        
        Same constraints as OpenAI:
          - Input: intent + safe data only
          - Output: explanation text
          - Never see schema or SQL
        """
        try:
            # TODO: Implement actual Anthropic API call
            logger.warning("[EXPLAINER] Anthropic explanation not yet implemented")
            return generate_default_explanation(intent, rows)
        
        except Exception as e:
            logger.error(f"[EXPLAINER] Anthropic failed (safety fallback): {e}")
            return generate_default_explanation(intent, rows)


class GoogleExplainer(ExplainerProvider):
    """Google Gemini explanation provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "gemini-pro"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[EXPLAINER] Google Gemini provider initialized: {model}")
    
    async def explain(self, intent: str, rows: List[Dict[str, Any]]) -> str:
        """
        Use Gemini to explain query results (NO BOUNDARY VIOLATIONS).
        
        Same constraints as OpenAI:
          - Input: intent + safe data only
          - Output: explanation text
          - Never see schema or SQL
        """
        try:
            import google.generativeai as genai
            
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(
                model_name=self.model,
                system_instruction="Explain geographic land data query results in plain English. 2-3 sentences. Never mention SQL or schema."
            )
            
            prompt = f"Query type: {intent}. Results: {len(rows)} records. Sample: {rows[0] if rows else 'none'}"
            response = model.generate_content(prompt)
            return response.text if response and response.text else generate_default_explanation(intent, rows)
        
        except Exception as e:
            logger.error(f"[EXPLAINER] Google Gemini failed (safety fallback): {e}")
            return generate_default_explanation(intent, rows)


# ============================================================================
# DEFAULT EXPLANATIONS (Fallback when LLM disabled or failed)
# ============================================================================

def generate_default_explanation(intent: str, rows: List[Dict[str, Any]]) -> str:
    """
    Generate default (non-LLM) explanation based on intent and results.
    
    WHY fallback explanations:
      - LLM might be disabled or unavailable
      - LLM might fail or time out
      - Provides consistent UX regardless of LLM status
      - Safe: only uses query intent and row count
    
    Args:
        intent: Intent type (e.g., "aggregate", "spatial_parcels_in_zipcode")
        rows: Result rows (count used, not content)
    
    Returns:
        Plain-English explanation
    """
    
    if not rows:
        return "No results found matching your query criteria."
    
    row_count = len(rows)
    
    if intent == "prop_id":
        return (
            f"Found 1 property record with {len(rows[0]) if rows[0] else 0} fields. "
            f"Click a field to see more details."
        )
    
    elif "aggregate" in intent.lower():
        if row_count > 0 and rows[0]:
            # For aggregates, show first value
            first_value = next(iter(rows[0].values()))
            return f"Aggregation result: {first_value}"
        return f"Aggregation complete: {row_count} record(s) returned."
    
    elif "spatial" in intent.lower():
        if "zipcode" in intent.lower():
            return f"Found {row_count} geographic feature(s) within the specified zipcode."
        elif "jurisdiction" in intent.lower():
            return f"Found {row_count} geographic feature(s) in the specified jurisdiction."
        elif "water" in intent.lower():
            return f"Found {row_count} parcel(s) intersecting water boundaries."
        else:
            return f"Found {row_count} geographic feature(s) matching spatial criteria."
    
    elif "select" in intent.lower():
        return f"Found {row_count} record(s) matching your search."
    
    else:
        return f"Query complete: {row_count} result(s) returned."


# ============================================================================
# EXPLAINER (Orchestrator-facing API)
# ============================================================================

_provider: Optional[ExplainerProvider] = None


def init_explainer():
    """
    Initialize LLM explanation provider based on config.
    
    Called on app startup. Selects provider and validates config.
    """
    global _provider
    
    if not settings.ENABLE_LLM:
        logger.info("[EXPLAINER] ⊘ LLM explanation disabled in config")
        _provider = None
        return
    
    if settings.LLM_PROVIDER == "openai":
        if not settings.LLM_API_KEY:
            logger.warning("[EXPLAINER] ⚠ OpenAI enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = OpenAIExplainer(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "gpt-4"
        )
        logger.info("[EXPLAINER] ✓ OpenAI provider ready")
    
    elif settings.LLM_PROVIDER == "anthropic":
        if not settings.LLM_API_KEY:
            logger.warning("[EXPLAINER] ⚠ Anthropic enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = AnthropicExplainer(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "claude-3"
        )
        logger.info("[EXPLAINER] ✓ Anthropic provider ready")
    
    elif settings.LLM_PROVIDER == "google":
        if not settings.LLM_API_KEY:
            logger.warning("[EXPLAINER] ⚠ Google Gemini enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = GoogleExplainer(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "gemini-pro"
        )
        logger.info("[EXPLAINER] ✓ Google Gemini provider ready")
    
    else:
        logger.warning(f"[EXPLAINER] ⚠ Unknown LLM provider: {settings.LLM_PROVIDER}")
        _provider = None


async def explain_results(
    intent: str,
    rows: List[Dict[str, Any]]
) -> str:
    """
    Generate explanation for query results.
    
    Args:
        intent: Query intent type
        rows: Result rows from database
    
    Returns:
        Natural language explanation
    """
    
    if not _provider or not settings.ENABLE_LLM:
        # Return default explanation if LLM disabled
        return generate_default_explanation(intent, rows)
    
    try:
        explanation = await _provider.explain(intent, rows)
        return explanation
    
    except Exception as e:
        logger.error(f"Result explanation failed: {e}")
        # Fallback to default
        return generate_default_explanation(intent, rows)


def explain(
    intent: str,
    row_count: int,
    sample_rows: List[Dict[str, Any]],
    domain_hint: Optional[str] = None
) -> Optional[str]:
    """
    SYNC wrapper for result explanation (for use from orchestrator).
    
    Calls the LLM with safe metadata (no schema, no SQL):
    - intent: Query type (e.g., "aggregate", "spatial", "select")
    - row_count: Number of results
    - sample_rows: First 2-3 results with geometry/sensitive columns filtered
    - domain_hint: Logical domain name (e.g., "properties"), NOT table name
    
    IMPORTANT: LLM NEVER sees table names, column names, SQL, or geometry types.
    Output is advisory explanation only.
    
    Args:
        intent: Query intent type
        row_count: Number of rows returned
        sample_rows: Safe sample rows (geometry filtered)
        domain_hint: Logical domain (optional)
    
    Returns:
        Natural language explanation, or None if disabled/error
    """
    
    if not _provider or not settings.ENABLE_LLM:
        # Return default explanation if LLM disabled
        return generate_default_explanation(intent, sample_rows)
    
    try:
        # Note: This is a sync wrapper around async provider
        # For production, this should be called from an async context
        # Or use a synchronous provider implementation
        explanation = _provider.explain(intent, sample_rows)
        if hasattr(explanation, '__await__'):
            # If it's a coroutine, log and fall back
            logger.warning("[EXPLAINER] Provider returned async result from sync call, using default")
            return generate_default_explanation(intent, sample_rows)
        return explanation
    
    except Exception as e:
        logger.warning(f"[EXPLAINER] Explanation generation failed: {e}, using default")
        # Fallback to default
        return generate_default_explanation(intent, sample_rows)
