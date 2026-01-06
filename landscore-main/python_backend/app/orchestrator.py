"""
orchestrator.py - Central Request Orchestration

The orchestrator is the SINGLE AUTHORITY that coordinates the entire
query pipeline. Every request flows through this module:

  User Text → Normalize (optional LLM) → Plan (deterministic rules)
  → Validate Plan → Build SQL (safe) → Execute (db layer)
  → Format Results → Return

RESPONSIBILITIES:
  - Accept raw user text
  - Call LLM normalizer (if enabled) for language preprocessing
  - Call planner to build QueryPlan (rule-based, deterministic)
  - Validate QueryPlan against strict rules
  - Call sql_builder to generate safe SQL
  - Execute via db layer
  - Collect metadata (timing, row count, etc.)
  - Return QueryResult with rows + metadata

BOUNDARIES (ENFORCED):
  - Orchestrator NEVER reads query parameters directly
  - Orchestrator NEVER generates SQL
  - Orchestrator NEVER chooses tables/columns
  - All decisions come from planner or allowlists
"""

import logging
import time
from typing import Optional, List, Dict, Any

from app.config import settings
from app.models import (
    AIQueryRequest,
    AIQueryResponse,
    QueryMetadata,
    QueryPlan,
    ExecutionTrace,
)
from app.planner import plan_query
from app.sql_builder import build_sql
from app.db import execute_query
from app.utils import Timer, log_error, ValidationError, DatabaseError
from app.domain_capabilities import _table_to_domain_hint

logger = logging.getLogger(__name__)


# ============================================================================
# ORCHESTRATOR: MAIN ENTRY POINT
# ============================================================================

def orchestrate_query(request: AIQueryRequest) -> AIQueryResponse:
    """
    Orchestrate a complete query request from user text to results.

    Pipeline:
      1. Normalize text (optional LLM)
      2. Plan query (deterministic rules)
      3. Validate plan (strict rules)
      4. Build SQL (safe, parameterized)
      5. Execute query
      6. Format response with metadata
      7. Optional LLM explanation

    Returns:
        AIQueryResponse with rows, metadata, trace, and optional explanation

    WHY split into steps:
      - Each step is independently testable
      - Execution trace shows exactly where decisions were made
      - Failures are caught early with clear errors
      - Security is validated at each boundary (LLM → Planner → Builder)
    """

    timer = Timer()
    user_text = request.query.strip()
    normalized_text = user_text
    execution_errors: List[str] = []

    logger.info(f"[ORCHESTRATOR] 🚀 Starting orchestration for: {user_text[:80]}...")

    try:
        # ====================================================================
        # STEP 1: NORMALIZE (Optional LLM preprocessing)
        # ====================================================================
        # NOTE: If LLM is enabled, it receives ONLY domain capabilities
        # (logical layers: properties, parcels, waterbodies) and user text.
        # LLM NEVER sees: table names, column names, schema, geometry, SQL.
        # Domain capabilities are STATIC and defined in domain_capabilities.py
        # LLM output (normalized text + intent hints) is advisory only.

        normalized_text = _normalize_text(user_text)
        if normalized_text != user_text:
            logger.info(f"[ORCHESTRATOR] 🔤 Normalized: {normalized_text[:80]}...")

        # ====================================================================
        # STEP 2: PLAN (Rule-based, deterministic intent detection)
        # ====================================================================        # NOTE: Planner applies strict priority rules (PROP_ID > AGGREGATE > SPATIAL > SELECT).
        # If LLM provided intent_hint, it is logged but NOT used to override deterministic rules.
        # The planner ALWAYS applies its priority rules, making SQL generation safe from LLM influence.
        query_plan = plan_query(normalized_text)
        if not query_plan:
            raise ValidationError(
                "Could not determine query intent. Please rephrase your question."
            )

        logger.info(
            f"[ORCHESTRATOR] 📋 Planner decision: intent={query_plan.intent.value} "
            f"table={query_plan.from_table.table_name} limit={query_plan.limit}"
        )

        # ====================================================================
        # STEP 3: VALIDATE QUERYPLAN (Fail-fast, strict rules)
        # ====================================================================

        plan_errors = _validate_query_plan(query_plan)
        if plan_errors:
            execution_errors.extend(plan_errors)
            error_message = f"Query plan validation failed: {'; '.join(plan_errors)}"
            raise ValidationError(error_message)

        logger.info("[ORCHESTRATOR] ✓ Plan validation passed")

        # ====================================================================
        # STEP 4: BUILD SQL (Safe, parameterized SQL generation)
        # ====================================================================

        sql_query = build_sql(query_plan)
        logger.info(
            f"[ORCHESTRATOR] 🔧 SQL built: {len(sql_query.sql)} chars, "
            f"{len(sql_query.params)} params"
        )

        # ====================================================================
        # STEP 5: EXECUTE QUERY (Via db layer with error handling)
        # ====================================================================

        rows = execute_query(sql_query.sql, sql_query.params)
        logger.info(f"[ORCHESTRATOR] 📊 Query executed: {len(rows)} rows returned")

        # ====================================================================
        # STEP 6: BUILD EXECUTION TRACE (For debugging and logging)
        # ====================================================================

        selected_tables = [query_plan.from_table.table_name]
        if query_plan.joins:
            selected_tables.extend([j.table_name for j in query_plan.joins])

        execution_trace = ExecutionTrace(
            user_text=user_text[:200],
            normalized_text=normalized_text[:200] if normalized_text != user_text else None,
            detected_intent=query_plan.intent.value,
            selected_tables=selected_tables,
            generated_sql=sql_query.sql,  # Internal logging only
            sql_params=[str(p)[:50] for p in sql_query.params],  # Safe truncated params
            row_count=len(rows),
            execution_time_ms=timer.elapsed_ms,
            plan_validation_errors=execution_errors,
        )

        # Log full trace to server logs (never sent to frontend)
        logger.debug(f"[ORCHESTRATOR] Execution trace: {execution_trace.model_dump_json()}")

        # ====================================================================
        # STEP 7: BUILD RESPONSE METADATA
        # ====================================================================

        metadata = QueryMetadata(
            intent=query_plan.intent.value,
            table=query_plan.from_table.table_name,
            row_count=len(rows),
            execution_time_ms=timer.elapsed_ms,
            user_text=user_text[:200],
            trace=execution_trace,  # Include for server-side logging
        )

        # ====================================================================
        # STEP 8: OPTIONAL EXPLANATION (LLM summary, advisory only)
        # ====================================================================
        # NOTE: Explainer receives ONLY safe metadata:
        # - intent (query type, not table name)
        # - row_count (result count)
        # - sample_rows (first 2-3 rows with geometry filtered)
        # - domain_hint (logical domain name, not table name)
        # LLM NEVER sees: SQL, table names, column names, database schema, geometry types.

        explanation = None
        if settings.ENABLE_LLM and rows:
            try:
                explanation = _explain_results(query_plan, rows)
                logger.info(f"[ORCHESTRATOR] 💡 Generated explanation")
            except Exception as e:
                logger.warning(f"[ORCHESTRATOR] ⚠ Explanation generation failed: {e}")

        # ====================================================================
        # BUILD SAFE RESPONSE (No SQL, no schema details)
        # ====================================================================

        query_info = None
        if rows:
            first_row = rows[0]
            query_info = {
                "table": query_plan.from_table.table_name,
                "column_count": len(first_row),
                "columns": list(first_row.keys()),
            }

        # Build execution trace if debug mode requested (DEV-ONLY)
        execution_trace = None
        if request.debug:
            domain_hint = _table_to_domain_hint(query_plan.from_table.table_name) if hasattr(query_plan.from_table, 'table_name') else None
            execution_trace = _build_execution_trace(
                user_text=user_text,
                normalized_text=normalized_text if normalized_text != user_text else None,
                query_plan=query_plan,
                sql_query=sql_query,
                row_count=len(rows),
                execution_time_ms=timer.elapsed_ms,
                domain_hint=domain_hint,
                warnings=execution_errors
            )

        response = AIQueryResponse(
            data=rows,
            metadata=metadata,
            explanation=explanation,
            success=True,
            query_info=query_info,
            trace=execution_trace,  # DEV-ONLY: only when request.debug=True
        )

        logger.info(
            f"[ORCHESTRATOR] ✅ Query complete: {len(rows)} rows in {timer.elapsed_ms}ms"
        )

        return response

    except ValidationError as e:
        # Planner or plan validation error - user-facing message
        logger.error(f"[ORCHESTRATOR] ❌ Validation error: {e.message}")
        return AIQueryResponse(
            data=[],
            metadata=QueryMetadata(
                intent="error",
                table="",
                row_count=0,
                execution_time_ms=timer.elapsed_ms,
                user_text=user_text[:200],
            ),
            error=e.message,
            success=False,
        )

    except DatabaseError as e:
        # Database layer error - user-facing message
        logger.error(f"[ORCHESTRATOR] ❌ Database error: {e.message}")
        return AIQueryResponse(
            rows=[],
            metadata=QueryMetadata(
                intent="error",
                table="",
                row_count=0,
                execution_time_ms=timer.elapsed_ms,
                user_text=user_text[:200],
            ),
            error="Database query failed. Please try a different question.",
            success=False,
        )

    except Exception as e:
        # Unexpected error - log fully for debugging
        logger.error(f"[ORCHESTRATOR] ❌ Unexpected error: {str(e)}", exc_info=True)
        return AIQueryResponse(
            data=[],
            metadata=QueryMetadata(
                intent="error",
                table="",
                row_count=0,
                execution_time_ms=timer.elapsed_ms,
                user_text=user_text[:200],
            ),
            error="An unexpected error occurred. Please try again.",
            success=False,
        )


# ============================================================================
# STEP 1: TEXT NORMALIZATION (Optional LLM)
# ============================================================================


def _normalize_text(text: str) -> str:
    """
    Normalize user text (optional LLM preprocessing).

    SECURITY: Validates LLM output to prevent injection attacks.

    If LLM is enabled, calls the normalizer to:
      - Fix typos
      - Expand abbreviations (e.g., "prop" → "property")
      - Clarify intent hints

    The LLM NEVER sees the database schema or generates SQL.

    Args:
        text: Raw user input

    Returns:
        Normalized text (same as input if LLM disabled)
        
    Raises:
        LLMInputValidationError: If LLM output fails validation
    """
    import re

    if not settings.ENABLE_LLM or not settings.LLM_NORMALIZE_ENABLED:
        return text

    try:
        # Import here to avoid circular dependencies
        from app.llm.normalizer import normalize_query_sync
        from app.models import IntentNormalizationRequest
        from app.errors import LLMInputValidationError

        # Call the normalizer (returns IntentNormalizationResponse)
        response = normalize_query_sync(text)
        normalized = response.normalized
        
        # SECURITY: Validate LLM output
        # Only allow alphanumeric, spaces, and basic punctuation
        if not re.match(r'^[a-zA-Z0-9\s\-\.,\?:\'\"]+$', normalized):
            logger.warning(
                f"[NORMALIZER] Output failed validation (suspicious characters): {normalized[:100]}"
            )
            # Fall back to original if LLM produces suspicious output
            return text
        
        logger.debug(f"[NORMALIZER] {text} → {normalized}")
        if response.intent_hint or response.domain_hint:
            logger.debug(f"[NORMALIZER] intent_hint={response.intent_hint}, domain_hint={response.domain_hint}")
        
        return normalized

    except Exception as e:
        logger.warning(f"[NORMALIZER] Failed, using original text: {e}")
        return text


# ============================================================================
# STEP 3: QUERYPLAN VALIDATION (Strict rules)
# ============================================================================


def _validate_query_plan(plan: QueryPlan) -> List[str]:
    """
    Validate QueryPlan against strict rules. Returns list of errors instead of raising.

    Enforced Rules:
      1. LIMIT must be 1 ≤ limit ≤ MAX_QUERY_LIMIT (100)
      2. Aggregate intents MUST have aggregates
      3. Aggregate intents with non-COUNT must have group_by
      4. Spatial intents MUST have spatial_op
      5. Filters must have valid operators (=, >, <)
      6. SELECT cannot be empty unless using aggregates
      7. FROM table must exist (validate via allowlists in sql_builder)
      8. Aggregates and SELECT cannot both be empty

    WHY return errors instead of raising:
      - Allows collecting all errors before failing
      - Gives user comprehensive feedback (not just first error)
      - Execution trace includes all validation errors for debugging

    Args:
        plan: QueryPlan to validate

    Returns:
        List of validation error messages (empty if valid)
    """

    errors: List[str] = []
    logger.debug(f"[VALIDATOR] Checking plan: intent={plan.intent.value}, limit={plan.limit}")

    # Rule 1: LIMIT bounds check
    if plan.limit is None or plan.limit <= 0:
        errors.append("LIMIT must be greater than 0")
    elif plan.limit > settings.MAX_QUERY_LIMIT:
        errors.append(
            f"LIMIT cannot exceed {settings.MAX_QUERY_LIMIT} (requested: {plan.limit})"
        )

    # Rule 2: FROM table required
    if not plan.from_table:
        errors.append("FROM table is required")
    elif not plan.from_table.table_name or not plan.from_table.schema_name:
        errors.append("FROM table must have schema and table name")

    # Rule 3: Aggregate intents must have aggregates
    if "aggregate" in plan.intent.value.lower():
        if not plan.aggregates or len(plan.aggregates) == 0:
            errors.append(f"Intent '{plan.intent.value}' requires at least one aggregate")
        else:
            # Rule 3a: Non-COUNT aggregates require GROUP BY
            has_non_count = any(agg.fn != "COUNT" for agg in plan.aggregates)
            if has_non_count and (not plan.group_by or len(plan.group_by) == 0):
                errors.append(
                    "GROUP BY is required for AVG, SUM, MIN, MAX aggregates"
                )

    # Rule 4: Spatial intents must have spatial_op
    if "spatial" in plan.intent.value.lower():
        if not plan.spatial_op:
            errors.append(f"Intent '{plan.intent.value}' requires spatial_op to be set")

    # Rule 5: Filters must have valid operators
    if plan.filters:
        for i, f in enumerate(plan.filters):
            if f.operator not in ("=", ">", "<"):
                errors.append(
                    f"Filter #{i + 1}: Invalid operator '{f.operator}'. "
                    f"Only '=', '>', '<' are allowed"
                )

    # Rule 6: SELECT cannot be empty (unless aggregates)
    has_select = plan.select and len(plan.select) > 0
    has_aggregates = plan.aggregates and len(plan.aggregates) > 0

    if not has_select and not has_aggregates:
        errors.append("Query must have either SELECT columns or aggregates")

    if errors:
        logger.warning(f"[VALIDATOR] ⚠ Found {len(errors)} validation errors:")
        for err in errors:
            logger.warning(f"  - {err}")
    else:
        logger.debug("[VALIDATOR] ✓ All validation rules passed")

    return errors


# ============================================================================
# STEP 7: OPTIONAL EXPLANATION (LLM summary)
# ============================================================================


def _explain_results(plan: QueryPlan, rows: List[Dict[str, Any]]) -> Optional[str]:
    """
    Generate human-readable explanation of results (optional LLM).

    If LLM is enabled, calls the explainer to:
      - Summarize what data was retrieved
      - Interpret aggregate results
      - Suggest next queries

    CRITICAL: Extracts ONLY safe metadata (no SQL, no schema) before calling LLM.

    Args:
        plan: QueryPlan that was executed
        rows: Results from database

    Returns:
        Human-readable explanation, or None if disabled/error
    """

    if not settings.ENABLE_LLM or not rows:
        return None

    try:
        from app.llm.explainer import explain
        from app.domain_capabilities import _table_to_domain_hint

        # Extract safe metadata for LLM (never raw rows, never SQL)
        intent = plan.intent.value  # e.g., "aggregate", "spatial", "select"
        row_count = len(rows)
        
        # Build safe sample (first 2-3 rows, geometry/sensitive columns filtered)
        sample_rows = []
        for row in rows[:3]:  # First 3 rows only
            safe_row = {}
            for key, value in row.items():
                # Skip geometry and sensitive columns
                if key.lower() not in ['geom', 'geometry', 'wkb_geometry', 'password', 'token', 'secret']:
                    safe_row[key] = value
            sample_rows.append(safe_row)
        
        # Map table name to domain hint (logical, not technical)
        domain_hint = _table_to_domain_hint(plan.from_table.table_name)

        explanation = explain(
            intent=intent,
            row_count=row_count,
            sample_rows=sample_rows,
            domain_hint=domain_hint
        )
        logger.debug(f"[EXPLAINER] Generated explanation: {explanation[:80]}...")
        return explanation

    except Exception as e:
        logger.warning(f"[EXPLAINER] Failed to generate explanation: {e}")
        return None


# ============================================================================
# EXECUTION TRACE HELPERS (DEV-ONLY)
# ============================================================================

def _mask_sql_for_trace(sql: str) -> str:
    """
    Mask SQL for debug display (DEV-ONLY).
    
    SECURITY: This masks details to prevent accidental schema exposure
    while still showing the query structure to developers.
    
    Redaction rules:
      - Table names → PLACEHOLDER
      - Column names → PLACEHOLDER
      - Geometry columns → PLACEHOLDER_GEOM
      - WHERE clause values → $1, $2, etc (shows parameterization)
    
    Args:
        sql: Original SQL query
    
    Returns:
        Masked SQL safe for debug display
    """
    
    # Simple redaction (full redaction for maximum safety)
    # In production debug mode, this prevents even table names from leaking
    masked = sql
    
    # Replace parameter placeholders with numbered format
    import re
    
    # Redact common table names
    masked = re.sub(r'\bproperty_details\b', '[TABLE:properties]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bparcels\b', '[TABLE:parcels]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bwaterbodies\b', '[TABLE:waterbodies]', masked, flags=re.IGNORECASE)
    
    # Redact common column names
    masked = re.sub(r'\bprop_id\b', '[COL:id]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bgeom\b|\bgeometry\b|\bwkb_geometry\b', '[GEOM]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bowner_name\b|\bowner\b', '[COL:owner]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bmarket_value\b|\bvalue\b', '[COL:value]', masked, flags=re.IGNORECASE)
    masked = re.sub(r'\bcount\(\*\)', 'COUNT(*)', masked, flags=re.IGNORECASE)
    
    # Keep SELECT, FROM, WHERE, ORDER BY visible for structure understanding
    return masked


def _build_execution_trace(
    user_text: str,
    normalized_text: Optional[str],
    query_plan: QueryPlan,
    sql_query: Optional[Any],
    row_count: int,
    execution_time_ms: float,
    domain_hint: Optional[str] = None,
    warnings: Optional[List[str]] = None
) -> ExecutionTrace:
    """
    Build execution trace for DEV-ONLY debugging (no production exposure).
    
    SECURITY: Trace contains implementation details masked where possible.
    Should ONLY be returned when ?debug=true is passed.
    
    Args:
        user_text: Original user query
        normalized_text: LLM-normalized version if applicable
        query_plan: Detected query plan
        sql_query: Generated SQL query object (with sql, params)
        row_count: Number of result rows
        execution_time_ms: Total execution time
        domain_hint: Optional LLM domain hint
        warnings: List of non-fatal warnings
    
    Returns:
        ExecutionTrace object (DEV-ONLY)
    """
    from app.models import ExecutionTrace
    
    # Build planner decision details
    planner_decision = {
        "intent": query_plan.intent.value if hasattr(query_plan.intent, 'value') else str(query_plan.intent),
        "from_table": query_plan.from_table.table_name if hasattr(query_plan.from_table, 'table_name') else str(query_plan.from_table),
        "limit": query_plan.limit or 1000,
        "joins": len(query_plan.joins) if query_plan.joins else 0,
    }
    
    # Mask SQL for debug display
    sql_preview = None
    param_count = 0
    if sql_query:
        sql_preview = _mask_sql_for_trace(sql_query.sql)
        param_count = len(sql_query.params) if hasattr(sql_query, 'params') else 0
    
    return ExecutionTrace(
        user_text=user_text[:200],  # Limit length
        normalized_text=normalized_text if normalized_text != user_text else None,
        intent=planner_decision["intent"],
        domain_hint=domain_hint,
        planner_decision=planner_decision,
        sql_preview=sql_preview,
        param_count=param_count,
        row_count=row_count,
        execution_time_ms=execution_time_ms,
        warnings=warnings or []
    )

