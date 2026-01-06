═══════════════════════════════════════════════════════════════════════════
  PRODUCTION-GRADE BACKEND REFACTORING - IMPLEMENTATION GUIDE
  
  Landscore AI Query Engine - Security Hardened, Deterministic, Debuggable
═══════════════════════════════════════════════════════════════════════════

COMPLETED FILES:
  ✅ app/models.py - Enhanced with strict validation
  ✅ app/orchestrator.py - Central execution pipeline
  ✅ app/planner.py - Intent detection with logging
  
REMAINING CRITICAL FILES:
  → app/sql_builder.py - Already exists, validate against pattern below
  → app/main.py - Refactor to use orchestrator
  → app/llm/normalizer.py - Create (optional)
  → app/llm/explainer.py - Create (optional)
  → app/allowlists.py - Enhance validation


═══════════════════════════════════════════════════════════════════════════
STEP 1: COMPLETE PLANNER.PY REFACTORING
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/planner.py

Replace the ENTIRE file with the code below (copy from REFACTORING_CODE.md section marked "planner.py")

Key changes from original:
  1. ✅ Added structured logging [PLANNER] prefix for every decision
  2. ✅ Enforced strict intent priority (1→2→3→4)
  3. ✅ Added _detect_prop_id() for highest-priority detection
  4. ✅ Explicit return statements for each intent
  5. ✅ Filled all QueryPlan fields (select, filters, group_by, param_values)
  6. ✅ Added explanation of each detection step


═══════════════════════════════════════════════════════════════════════════
STEP 2: REFACTOR MAIN.PY - THIN HTTP LAYER
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/main.py

Replace the entire /api/ai/query endpoint with:

────────────────────────────────────────────────────────────────────────────
FROM:

@app.post("/api/ai/query")
async def query_endpoint(request: AIQueryRequest) -> AIQueryResponse:
    \"\"\"Main AI query endpoint.\"\"\"
    # ... current complex logic ...

TO:

from app.orchestrator import orchestrate_query

@app.post("/api/ai/query")
async def query_endpoint(request: AIQueryRequest) -> AIQueryResponse:
    \"\"\"
    Main AI query endpoint.
    
    This endpoint is now THIN - it only:
      1. Validates HTTP input (Pydantic)
      2. Calls orchestrator.orchestrate_query()
      3. Returns JSON response
      
    ALL business logic moved to orchestrator.py
    \"\"\"
    # Request validation is automatic (Pydantic)
    response = orchestrate_query(request)
    return response


Keep these endpoints unchanged:
  - GET /health
  - GET / (redirect to /docs)
  - Middleware (logging, error handling)
  - CORS configuration

────────────────────────────────────────────────────────────────────────────


═══════════════════════════════════════════════════════════════════════════
STEP 3: VALIDATE & HARDEN SQL_BUILDER.PY
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/sql_builder.py

The current file looks good, but verify:

SECURITY CHECKLIST:
  ☐ _escape_identifier() correctly wraps SQL names in quotes
  ☐ All user values use %s placeholders (no string concatenation)
  ☐ build_select_query() filters out GEOMETRY_COLUMNS
  ☐ LIMIT is enforced as min(plan.limit, 100) - NOT SELECT *
  ☐ Aggregate queries validate column names before use
  ☐ Spatial queries use ST_Within or ST_Intersects ONLY
  ☐ All allowlist validation is called before SQL generation

If any are missing, add them. The pattern is already there - just verify completeness.


═══════════════════════════════════════════════════════════════════════════
STEP 4: CREATE LLM NORMALIZER (OPTIONAL)
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/llm/normalizer.py

If ENABLE_LLM=True, create this file:

────────────────────────────────────────────────────────────────────────────

\"\"\"
llm/normalizer.py - Optional Language Preprocessing

Calls LLM to normalize user language BEFORE planner sees it.

CRITICAL BOUNDARIES:
  - LLM NEVER sees database schema
  - LLM NEVER sees SQL
  - LLM output is ADVISORY ONLY
  - Planner is final authority

Examples:
  "prop 12345" → "property 12345" (abbreviation expansion)
  "properties in denver city" → "properties in city denver" (reordering)
  "how much total property value" → "total property value" (clarification)
\"\"\"

import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)

# Stub implementation - override if LLM enabled

def normalize(text: str) -> str:
    \"\"\"
    Normalize user text using LLM (optional).
    
    If ENABLE_LLM=False, returns original text.
    If True, calls LLM to improve language clarity (NOT schema/SQL awareness).
    
    Args:
        text: Raw user input
        
    Returns:
        Normalized text (or original if LLM disabled/error)
    \"\"\"
    
    if not settings.ENABLE_LLM:
        return text
    
    try:
        # TODO: Integrate with actual LLM (OpenAI, Anthropic, etc.)
        # normalized = llm_call(text, prompt="Normalize user database query...")
        # return normalized
        
        logger.info(f"[NORMALIZER] LLM not configured, returning original")
        return text
    
    except Exception as e:
        logger.warning(f"[NORMALIZER] LLM call failed: {e}, returning original")
        return text

────────────────────────────────────────────────────────────────────────────


═══════════════════════════════════════════════════════════════════════════
STEP 5: CREATE LLM EXPLAINER (OPTIONAL)
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/llm/explainer.py

If ENABLE_LLM=True, create this file:

────────────────────────────────────────────────────────────────────────────

\"\"\"
llm/explainer.py - Optional Result Interpretation

Calls LLM to generate human-readable summary of results.

CRITICAL BOUNDARIES:
  - LLM NEVER sees raw database credentials
  - LLM NEVER sees intermediate SQL
  - LLM output is HUMAN EXPLANATION ONLY
  - Results are already computed and safe

Examples:
  QueryPlan(AGGREGATE COUNT) + rows=[100]
    → "There are 100 properties in the database"
    
  QueryPlan(SPATIAL_IN_ZIPCODE 78701) + rows=[5 parcels]
    → "Found 5 parcels inside zipcode 78701"
\"\"\"

import logging
from typing import Optional, List, Dict, Any
from app.models import QueryPlan
from app.config import settings

logger = logging.getLogger(__name__)

def explain(plan: QueryPlan, rows: List[Dict[str, Any]]) -> Optional[str]:
    \"\"\"
    Generate human-readable explanation of query results (optional).
    
    If ENABLE_LLM=False, returns None.
    If True, uses LLM to summarize results in natural language.
    
    Args:
        plan: The QueryPlan that was executed
        rows: Result rows (already safe, no secrets)
        
    Returns:
        Human-readable explanation, or None if disabled/error
    \"\"\"
    
    if not settings.ENABLE_LLM or not rows:
        return None
    
    try:
        # TODO: Integrate with actual LLM
        # prompt = f\"\"\"
        # The user asked: {plan.param_values}
        # We found {len(rows)} results
        # Summarize in 1-2 sentences what this means.
        # \"\"\"
        # explanation = llm_call(prompt)
        # return explanation
        
        logger.info("[EXPLAINER] LLM not configured, returning None")
        return None
    
    except Exception as e:
        logger.warning(f"[EXPLAINER] Failed to explain results: {e}")
        return None

────────────────────────────────────────────────────────────────────────────


═══════════════════════════════════════════════════════════════════════════
STEP 6: ENHANCE ALLOWLISTS.PY VALIDATION
═══════════════════════════════════════════════════════════════════════════

File: python_backend/app/allowlists.py

Add this validation function (if missing):

────────────────────────────────────────────────────────────────────────────

def validate_columns(schema: str, table: str, columns: List[str]) -> Tuple[bool, str]:
    \"\"\"
    Validate multiple columns at once.
    
    Returns:
        Tuple of (is_valid, error_message)
    \"\"\"
    if not validate_table(schema, table):
        return False, f"Invalid table: {schema}.{table}"
    
    table_columns = ALLOWED_TABLES[schema][table]
    
    for col in columns:
        if col == "*":
            return False, "SELECT * is not allowed"
        if col not in table_columns:
            return False, f"Column {col} not in {schema}.{table}"
        if col in EXCLUDED_COLUMNS or col in GEOMETRY_COLUMNS:
            return False, f"Column {col} is excluded"
    
    return True, ""


def validate_spatial_function(func: str) -> bool:
    \"\"\"Check if spatial function is allowed.\"\"\"
    return func in ALLOWED_SPATIAL_FUNCTIONS

────────────────────────────────────────────────────────────────────────────


═══════════════════════════════════════════════════════════════════════════
STEP 7: TEST THE REFACTORED BACKEND
═══════════════════════════════════════════════════════════════════════════

After all files are updated, test with:

1. Start backend:
   cd python_backend
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

2. Test each intent type:
   
   CURL TESTS:
   
   # Test 1: PROP_ID
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "property 252634"}'
   
   # Test 2: AGGREGATE
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "how many properties are there"}'
   
   # Test 3: SPATIAL_PARCELS_IN_ZIPCODE
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "show parcels in zipcode 78701"}'
   
   # Test 4: SPATIAL_PARCELS_IN_JURISDICTION
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "properties in city austin"}'
   
   # Test 5: SPATIAL_PARCELS_INTERSECT_WATER
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "which parcels intersect water"}'
   
   # Test 6: SELECT
   curl -X POST http://localhost:8000/api/ai/query \
     -H "Content-Type: application/json" \
     -d '{"query": "show sample properties"}'
   
   CHECK LOGS:
   - Look for [ORCHESTRATOR], [PLANNER], [VALIDATOR] prefixes
   - Verify intent routing is correct
   - Check SQL is parameterized (has %s, not string concat)


═══════════════════════════════════════════════════════════════════════════
ARCHITECTURE GUARANTEE - FINAL CHECKLIST
═══════════════════════════════════════════════════════════════════════════

After refactoring, verify:

LAYER BOUNDARIES:
  ☐ orchestrator.py = Central coordinator ONLY
  ☐ planner.py = Intent detection, NEVER SQL
  ☐ sql_builder.py = Safe SQL generation, NEVER business logic
  ☐ db.py = Pure execution, NEVER validation
  ☐ main.py = HTTP handler only, calls orchestrator

SECURITY:
  ☐ ALL user values in params array
  ☐ NO SELECT * (explicit columns only)
  ☐ NO geometry columns in responses
  ☐ LIMIT enforced ≤ 100
  ☐ Allowlist validation on all identifiers
  ☐ ST_Within, ST_Intersects ONLY

DETERMINISM:
  ☐ Intent priority enforced (1→2→3→4)
  ☐ Same query always same intent
  ☐ No random fallbacks
  ☐ Structured logging at each step

DEBUGGABILITY:
  ☐ [ORCHESTRATOR] logs show full pipeline
  ☐ [PLANNER] logs show why intent was chosen
  ☐ [VALIDATOR] logs show what passed/failed
  ☐ SQL query and params are logged before execution

═══════════════════════════════════════════════════════════════════════════
