"""
llm/normalizer.py - Intent Normalization (Optional LLM)

Uses LLM to normalize and understand user queries better.
Improves intent detection by expanding user message context.

CRITICAL CONSTRAINTS (enforced by design):
  ✓ LLM NEVER sees database schema
  ✓ LLM NEVER sees SQL or database structure
  ✓ LLM NEVER sees table names or column names
  ✓ LLM NEVER chooses tables or columns
  ✓ LLM NEVER gets geometry information
  ✓ LLM output is ALWAYS validated before use
  ✓ LLM output treated as ADVISORY HINTS only
  ✓ Planner (not LLM) makes final intent decision
  ✓ LLM only sees domain capabilities (logical layer descriptions)

HOW IT WORKS:
  1. User text arrives at orchestrator
  2. If LLM enabled, get domain capabilities (no schema)
  3. Send to normalizer: user text + layer descriptions + allowed intents
  4. LLM returns expanded/clarified version AND optional intent hint
  5. Orchestrator passes normalized text AND hint to planner
  6. Planner (deterministic rules) makes intent decision, ignoring bad hints
  7. Orchestrator validates plan before SQL generation

WHY these constraints:
  - Prevents LLM access to schema (security boundary)
  - Keeps decision-making deterministic (not LLM-dependent)
  - LLM provides language improvement + domain awareness, not logic
  - System works with or without LLM
  - Capabilities are STATIC, no schema introspection

EXAMPLE FLOW:
  User: "prop 12345"
  Domain Capabilities: {properties: {...}, parcels: {...}, waterbodies: {...}}
  Allowed Intents: [prop_id, aggregate, spatial_*, select]
  LLM normalization: "property identification number 12345"
  LLM intent hint: "prop_id"
  Planner: Receives hint and normalized text, applies priority rules
  Planner decision: PROP_ID (matches pattern, hint was valid)
  
NEVER DO:
  ✗ Ask LLM "which table should I query?"
  ✗ Show LLM the database schema (table names, column names, geometry)
  ✗ Use LLM output directly for SQL decisions
  ✗ Trust LLM for access control decisions
  ✗ Expose SQL patterns to LLM
  ✗ Ask LLM to introspect database
"""

import logging
from typing import Optional, Dict, Any
from app.config import settings
from app.models import IntentNormalizationRequest, IntentNormalizationResponse
from app.domain_capabilities import get_capabilities_for_llm, validate_intent_hint

logger = logging.getLogger(__name__)

# ============================================================================
# SAFE CONTEXT BUILDING (No schema exposure)
# ============================================================================

def _build_safe_system_prompt() -> str:
    """
    Build LLM system prompt with ONLY safe information.
    
    BOUNDARIES:
      ✓ Domain capabilities (logical layers, no tables/columns)
      ✓ Allowed intents (high-level operations)
      ✗ Database schema (NEVER)
      ✗ Table names (NEVER)
      ✗ Column names (NEVER)
      ✗ SQL patterns (NEVER)
      ✗ Geometry types (NEVER)
    
    Returns:
        System prompt text for LLM
    """
    capabilities = get_capabilities_for_llm()
    
    # Format capabilities nicely for LLM
    layers_desc = "\n".join([
        f"  - {name}: {info['description']}\n"
        f"    Operations: {', '.join(info['operations'])}"
        for name, info in capabilities["available_layers"].items()
    ])
    
    intents_desc = ", ".join(capabilities["allowed_intents"])
    
    return f"""You are a text normalization assistant for geographic land data queries.

YOUR JOB:
1. Expand abbreviations and fix typos in user queries (e.g., prop→property, howmany→how many)
2. Suggest what domain the user is asking about based on available layers
3. Suggest what operation they might want (select, aggregate, spatial, compare)

AVAILABLE DOMAINS (what users can ask about):
{layers_desc}

ALLOWED OPERATIONS:
{intents_desc}

RULES (CRITICAL):
- NEVER generate SQL or database queries
- NEVER mention table names or column names
- NEVER discuss database structure or geometry
- ONLY expand and clarify the user's natural language
- Keep response under 150 words
- If user mentions a domain (properties, parcels, waterbodies), note it
- If you can guess the operation (count, lookup, location-based), suggest it

OUTPUT FORMAT:
{{
  "normalized_query": "user query with typos fixed and abbreviations expanded",
  "domain_hint": "properties|parcels|waterbodies|null",
  "operation_hint": "select|aggregate|spatial|compare|null"
}}

Remember: You are helping with LANGUAGE, not database decisions."""


# ============================================================================


class LLMProvider:
    """
    Base class for LLM providers.
    
    CRITICAL: Subclasses MUST enforce boundaries:
      - Never ask about schema or tables
      - Never ask about SQL or queries
      - Only normalize/expand user text
      - Return original on any error
    """
    
    async def normalize(self, query: str) -> str:
        """
        Normalize user query using LLM.
        
        INPUT: Only user text (no schema, no SQL)
        OUTPUT: Expanded/clarified version of the query
        
        Examples:
          IN: "prop 12345"
          OUT: "property identification 12345"
          
          IN: "howmany props"
          OUT: "how many properties are there"
        """
        raise NotImplementedError


class OpenAIProvider(LLMProvider):
    """OpenAI GPT-4 provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[NORMALIZER] OpenAI provider initialized: {model}")
    
    async def normalize(self, query: str) -> str:
        """
        Use GPT-4 to normalize query (NO BOUNDARY VIOLATIONS).
        
        SYSTEM PROMPT (never exposes schema):
            "You are a text normalization assistant for geographic land queries.
            Expand abbreviations and fix typos in user queries.
            Examples: prop→property, howmany→how many, zipcode→zip code.
            Keep response under 100 words.
            Do NOT generate SQL or discuss database structure."
        
        USER MESSAGE (only user text):
            "{user_query}"
        
        RETURNS: Normalized query text only
        
        WHY this prompt:
          - Clear boundary: LLM only sees user text
          - Clear goal: normalize, not query-build
          - Safety: explicit instruction not to SQL
        """
        try:
            # TODO: Implement actual OpenAI API call
            # import openai
            # response = await openai.ChatCompletion.acreate(
            #     model=self.model,
            #     messages=[
            #         {
            #             "role": "system",
            #             "content": "Normalize geographic land data queries. Fix typos and abbreviations. Do NOT generate SQL."
            #         },
            #         {
            #             "role": "user",
            #             "content": query
            #         }
            #     ],
            #     temperature=0.3,  # Low temp for consistency
            #     max_tokens=100,
            # )
            # return response.choices[0].message.content
            
            logger.warning("[NORMALIZER] OpenAI normalization not yet implemented")
            return query  # Safe fallback: return original
        
        except Exception as e:
            logger.error(f"[NORMALIZER] OpenAI failed (safety fallback): {e}")
            return query  # Safe fallback on error


class AnthropicProvider(LLMProvider):
    """Anthropic Claude provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "claude-3"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[NORMALIZER] Anthropic provider initialized: {model}")
    
    async def normalize(self, query: str) -> str:
        """
        Use Claude to normalize query (NO BOUNDARY VIOLATIONS).
        
        Same constraints as OpenAI:
          - Input: user text only
          - Output: normalized text
          - Never see schema or SQL
        """
        try:
            # TODO: Implement actual Anthropic API call
            # import anthropic
            # client = anthropic.Anthropic(api_key=self.api_key)
            # message = client.messages.create(...)
            
            logger.warning("[NORMALIZER] Anthropic normalization not yet implemented")
            return query
        
        except Exception as e:
            logger.error(f"[NORMALIZER] Anthropic failed (safety fallback): {e}")
            return query


class GoogleProvider(LLMProvider):
    """Google Gemini provider (boundary-enforced)."""
    
    def __init__(self, api_key: str, model: str = "gemini-pro"):
        self.api_key = api_key
        self.model = model
        logger.info(f"[NORMALIZER] Google Gemini provider initialized: {model}")
    
    async def normalize(self, query: str) -> str:
        """
        Use Gemini to normalize query (NO BOUNDARY VIOLATIONS).
        
        Same constraints as OpenAI:
          - Input: user text only
          - Output: normalized text
          - Never see schema or SQL
        """
        try:
            import google.generativeai as genai
            
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(
                model_name=self.model,
                system_instruction=_build_safe_system_prompt()
            )
            
            response = model.generate_content(query)
            return response.text if response and response.text else query
        
        except Exception as e:
            logger.error(f"[NORMALIZER] Google Gemini failed (safety fallback): {e}")
            return query


# ============================================================================
# NORMALIZER (Orchestrator-facing API)
# ============================================================================

_provider: Optional[LLMProvider] = None


def init_normalizer():
    """
    Initialize LLM provider based on config.
    
    Called on app startup. Selects provider and validates config.
    """
    global _provider
    
    if not settings.ENABLE_LLM:
        logger.info("[NORMALIZER] ⊘ LLM normalization disabled in config")
        _provider = None
        return
    
    if settings.LLM_PROVIDER == "openai":
        if not settings.LLM_API_KEY:
            logger.warning("[NORMALIZER] ⚠ OpenAI enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = OpenAIProvider(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "gpt-4"
        )
        logger.info("[NORMALIZER] ✓ OpenAI provider ready")
    
    elif settings.LLM_PROVIDER == "anthropic":
        if not settings.LLM_API_KEY:
            logger.warning("[NORMALIZER] ⚠ Anthropic enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = AnthropicProvider(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "claude-3"
        )
        logger.info("[NORMALIZER] ✓ Anthropic provider ready")
    
    elif settings.LLM_PROVIDER == "google":
        if not settings.LLM_API_KEY:
            logger.warning("[NORMALIZER] ⚠ Google Gemini enabled but LLM_API_KEY not set")
            _provider = None
            return
        
        _provider = GoogleProvider(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL or "gemini-pro"
        )
        logger.info("[NORMALIZER] ✓ Google Gemini provider ready")
    
    else:
        logger.warning(f"[NORMALIZER] ⚠ Unknown LLM provider: {settings.LLM_PROVIDER}")
        _provider = None


async def normalize_query(request: IntentNormalizationRequest) -> IntentNormalizationResponse:
    """
    Normalize user query using LLM (if enabled).
    
    BOUNDARIES ENFORCED:
      - Input: Only user query text + domain capabilities (no schema, no SQL)
      - Output: Normalized query text + optional intent hints (no database info)
      - Error: Returns original query (fail-safe)
    
    Args:
        request: IntentNormalizationRequest with user query
    
    Returns:
        IntentNormalizationResponse with:
          - original: User's original query
          - normalized: LLM-improved version (or original if LLM disabled/failed)
          - confidence: How much LLM changed text (0.0-1.0)
          - used_llm: Whether LLM was actually used
          - intent_hint: Optional LLM suggestion (advisory, planner decides)
          - domain_hint: Optional domain suggestion (advisory)
    """
    
    if not _provider or not settings.ENABLE_LLM:
        # LLM disabled: return original with confidence=1.0
        logger.debug("[NORMALIZER] LLM disabled, returning original")
        return IntentNormalizationResponse(
            original=request.query,
            normalized=request.query,
            confidence=1.0,
            used_llm=False,
            intent_hint=None,
            domain_hint=None
        )
    
    try:
        normalized = await _provider.normalize(request.query)
        
        # Calculate confidence (how different from original)
        if normalized == request.query:
            confidence = 1.0  # No change
        else:
            # Simple heuristic: length change ratio
            orig_len = len(request.query)
            norm_len = len(normalized)
            confidence = min(norm_len, orig_len) / max(norm_len, orig_len)
        
        logger.info(
            f"[NORMALIZER] ✓ Normalized: '{request.query[:50]}...' "
            f"→ '{normalized[:50]}...' (conf={confidence:.2f})"
        )
        
        return IntentNormalizationResponse(
            original=request.query,
            normalized=normalized,
            confidence=confidence,
            used_llm=True,
            intent_hint=None,  # TODO: Extract from LLM response if JSON format
            domain_hint=None   # TODO: Extract from LLM response if JSON format
        )
    
    except Exception as e:
        logger.error(f"[NORMALIZER] ✗ Normalization failed: {e} (returning original)")
        
        # FAIL-SAFE: Return original on any error
        return IntentNormalizationResponse(
            original=request.query,
            normalized=request.query,
            confidence=1.0,
            used_llm=False,
            intent_hint=None,
            domain_hint=None
        )


def normalize_query_sync(query: str) -> IntentNormalizationResponse:
    """
    SYNCHRONOUS wrapper for query normalization (for use from orchestrator).
    
    IMPORTANT: This is a fallback sync implementation.
    For async contexts, use normalize_query() directly.
    
    Currently returns the query unchanged with confidence=1.0.
    In production, this should either:
    1. Make orchestrator async and use normalize_query()
    2. Use asyncio.run() to run async provider
    3. Implement synchronous LLM provider
    
    Args:
        query: User input query text
    
    Returns:
        IntentNormalizationResponse with normalized text + optional hints
    """
    
    # Fallback: return original query unchanged
    # TODO: Implement actual sync wrapper if LLM providers are sync
    logger.debug("[NORMALIZER] Using sync fallback (async not available from sync context)")
    
    return IntentNormalizationResponse(
        original=query,
        normalized=query,
        confidence=1.0,
        used_llm=False,
        intent_hint=None,
        domain_hint=None
    )

