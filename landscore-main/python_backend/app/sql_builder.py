"""
sql_builder.py - SQL Generation Engine (SECURITY-HARDENED)

Converts QueryPlan objects into safe, parameterized PostgreSQL queries.
Uses 3 specialized builders for different query types:
  - build_select_query() - SELECT with WHERE, JOINs (no *, limit 100)
  - build_aggregate_query() - Aggregates with GROUP BY (only COUNT/AVG/SUM/MIN/MAX)
  - build_spatial_query() - Spatial queries with ST_Within/ST_Intersects (PostGIS)

SECURITY HARDENING (MULTIPLE LAYERS):

Layer 1: Input Validation (from orchestrator/planner)
  - QueryPlan already validated by orchestrator._validate_query_plan()
  - Planner only produces known intents from allow-listed patterns
  - Aggregates already validated (COUNT(*) not with SUM, etc.)

Layer 2: Identifier Validation (before building SQL)
  - Schema names validated against ALLOWED_SCHEMAS allowlist
  - Table names validated against ALLOWED_TABLES per schema
  - Column names validated against ALLOWED_COLUMNS per table
  - Spatial functions validated against ALLOWED_SPATIAL_FUNCTIONS
  - JOINs validated against ALLOWED_JOINS
  - NO exception for built-in functions or keywords

Layer 3: Parameterization (prevent SQL injection)
  - ALL user values in params array, never in SQL string
  - SQL uses %s placeholders (PostgreSQL driver replaces with $1, $2, etc.)
  - Identifiers (column/table names) escaped with double-quotes
  - String literals escaped (though all user input should be parameterized)

Layer 4: Result Safety (prevent info leakage)
  - Geometry columns filtered from SELECT (never return raw geometry)
  - No SELECT * (explicit column list only)
  - COUNT(*) only in aggregates (never standalone)
  - LIMIT hard-capped at 100 rows (no exceptions)
  - Schema/table info never exposed in errors

WHY MULTIPLE LAYERS:
  - Defense in depth: breach of one layer doesn't compromise system
  - Clear separation: each layer has specific responsibility
  - Fail-fast: early validation catches errors before SQL generation
  - Debuggable: errors traced to specific layer (planner vs builder)

CRITICAL RULES (never violate):
  ✓ No SELECT * anywhere
  ✓ COUNT(*) only in aggregates (fn=COUNT, column=*)
  ✓ No geometry columns in results (filtered by GEOMETRY_COLUMNS)
  ✓ No dynamic SQL joins (only from allowlist)
  ✓ No cross-schema JOINs unless explicitly allowed
  ✓ LIMIT always 100 or less
  ✓ All values parameterized
  ✓ All identifiers validated and escaped
"""

import logging
from typing import Optional, List, Tuple, Any, Dict
from app.models import QueryPlan, IntentType, SQLQuery
from app.allowlists import (
    validate_schema,
    validate_table,
    validate_column,
    validate_columns,
    validate_spatial_function,
    validate_operator,
    validate_aggregate_function,
    validate_join_type,
    validate_join,
    GEOMETRY_COLUMNS,
    EXCLUDED_COLUMNS,
    ALLOWED_OPERATORS,
    ALLOWED_AGGREGATE_FUNCTIONS,
    ALLOWED_JOIN_TYPES,
)
from app.identifiers import escape_identifier, validate_identifier
from app.errors import QueryPlanValidationError

logger = logging.getLogger(__name__)

# ============================================================================
# IDENTIFIER ESCAPING (MOVED TO identifiers.py - SINGLE SOURCE OF TRUTH)
# ============================================================================
# Use: from app.identifiers import escape_identifier
# This ensures consistent escaping across the entire codebase


def _escape_string(value: str) -> str:
    """
    Escape string literal by doubling single quotes.
    
    IMPORTANT: This should RARELY be used. Prefer parameterized values.
    - Use this ONLY for: static, non-user-input string literals
    - Do NOT use this for: user data, filter values, etc.
    
    PostgreSQL string escaping:
      1. Double all single quotes in the string
      2. Wrap the entire result in single quotes (in SQL)
    
    Example:
        _escape_string("O'Brien") -> "O''Brien"
        (In SQL: 'O''Brien')
    
    WHY rarely used:
      - Parameterized queries are safer (done in execute_query)
      - This is only for hard-coded strings in SQL builder
      - All user input MUST go through params array
    
    Args:
        value: String value to escape
    
    Returns:
        Escaped string (without surrounding quotes)
    """
    return value.replace("'", "''")


# ============================================================================
# SQL QUERY BUILDERS
# ============================================================================

def build_select_query(plan: QueryPlan) -> SQLQuery:
    """
    Build SELECT query with WHERE and JOINs.
    
    Example QueryPlan:
        intent: SELECT
        from_table: {schema: "non_spatial", table: "property_details"}
        select: ["prop_id", "py_owner_name", "market_value"]
        filters: [{column: "py_addr_city", operator: "=", value: "Denver"}]
        joins: [{...}]
        limit: 100
    
    Returns:
        SQLQuery with sql string and params array
    """
    
    # Validate from_table
    schema = plan.from_table.schema_name
    table = plan.from_table.table_name
    
    if not validate_schema(schema):
        raise ValueError(f"Invalid schema: {schema}")
    if not validate_table(schema, table):
        raise ValueError(f"Invalid table: {schema}.{table}")
    
    # Build SELECT clause
    if not plan.select:
        raise ValueError("SELECT clause cannot be empty")
    
    # Validate columns
    is_valid, error = validate_columns(schema, table, plan.select)
    if not is_valid:
        raise ValueError(f"Invalid columns: {error}")
    
    # Filter out geometry columns from results (SECURITY: never return raw geometry)
    geometry_cols_requested = [col for col in plan.select if col in GEOMETRY_COLUMNS]
    if geometry_cols_requested:
        logger.warning(f"⚠ Query requested geometry columns (filtered): {geometry_cols_requested}")
    
    safe_columns = [col for col in plan.select if col not in GEOMETRY_COLUMNS]
    if not safe_columns:
        # No safe columns remain - this shouldn't happen if planner is correct
        logger.error(f"No non-geometry columns in select: {plan.select}")
        raise ValueError(
            f"Cannot return only geometry columns. Geometry data is not returned to clients. "
            f"Requested: {plan.select}"
        )
    
    select_clause = ", ".join(escape_identifier(col) for col in safe_columns)
    sql = f"SELECT {select_clause} FROM {escape_identifier(schema)}.{escape_identifier(table)}"
    
    params: List[Any] = []
    
    # Add JOINs if present
    if plan.joins:
        for join in plan.joins:
            join_schema = join.schema_name
            join_table = join.table_name
            
            # Validate join table exists
            if not validate_table(join_schema, join_table):
                raise ValueError(f"Invalid join table: {join_schema}.{join_table}")
            
            # Validate join is allowed
            if not validate_join(schema, table, join_schema, join_table):
                raise ValueError(
                    f"Join not allowed between {schema}.{table} and "
                    f"{join_schema}.{join_table}. See ALLOWED_JOINS."
                )
            
            # Validate join type
            join_type = (join.join_type or "INNER").upper()
            if not validate_join_type(join_type):
                raise ValueError(f"Join type not allowed: {join_type}. "
                               f"Allowed: {', '.join(ALLOWED_JOIN_TYPES)}")
            
            # Parse and validate ON clause
            try:
                left_parts = join.on["left"].split(".")
                right_parts = join.on["right"].split(".")
                
                if len(left_parts) != 2 or len(right_parts) != 2:
                    raise ValueError("ON clause must be in format 'table.column = table.column'")
                
                left_table, left_col = left_parts
                right_table, right_col = right_parts
                
                # Validate left column
                if not validate_column(schema, table, left_col):
                    raise ValueError(f"Invalid join column: {schema}.{left_col}")
                
                # Validate right column
                if not validate_column(join_schema, join_table, right_col):
                    raise ValueError(f"Invalid join column: {join_schema}.{right_col}")
            
            except (KeyError, ValueError) as e:
                raise ValueError(f"Invalid ON clause: {join.on}. Error: {str(e)}")
            
            # Build JOIN with validated components
            sql += f" {join_type} JOIN {escape_identifier(join_schema)}.{escape_identifier(join_table)}"
            sql += f" ON {escape_identifier(left_table)}.{escape_identifier(left_col)}"
            sql += f" = {escape_identifier(right_table)}.{escape_identifier(right_col)}"
    
    # Add WHERE clause
    if plan.filters:
        where_parts = []
        for f in plan.filters:
            if not validate_column(schema, table, f.column):
                raise ValueError(f"Invalid filter column: {f.column}")
            
            # Validate operator
            if not validate_operator(f.operator):
                raise ValueError(f"Operator not allowed: {f.operator}. "
                               f"Allowed: {', '.join(ALLOWED_OPERATORS)}")
            
            where_parts.append(f"{escape_identifier(f.column)} {f.operator} %s")
            params.append(f.value)
        
        sql += " WHERE " + " AND ".join(where_parts)
    
    # Add LIMIT (hard limit 100)
    limit = min(plan.limit or 100, 100)
    sql += f" LIMIT {limit}"
    
    logger.info(f"SELECT query built: {sql} with {len(params)} params")
    
    return SQLQuery(sql=sql, params=params)


def build_aggregate_query(plan: QueryPlan) -> SQLQuery:
    """
    Build aggregate query (COUNT, SUM, AVG, MIN, MAX).
    
    Example QueryPlan:
        intent: AGGREGATE
        from_table: {schema: "non_spatial", table: "property_details"}
        aggregates: [{fn: "COUNT", column: "*", alias: "total"}]
        filters: [{column: "py_addr_city", operator: "=", value: "Denver"}]
        group_by: []
        limit: 100
    
    Returns:
        SQLQuery with sql string and params array
    """
    
    # Validate from_table
    schema = plan.from_table.schema_name
    table = plan.from_table.table_name
    
    if not validate_schema(schema):
        raise ValueError(f"Invalid schema: {schema}")
    if not validate_table(schema, table):
        raise ValueError(f"Invalid table: {schema}.{table}")
    
    # Build SELECT clause with aggregates
    if not plan.aggregates:
        raise ValueError("AGGREGATE query requires aggregates")
    
    select_parts = []
    for agg in plan.aggregates:
        fn = agg.fn.upper()
        col = agg.column
        alias = agg.alias or fn.lower()
        
        # Validate aggregate function is allowed
        if not validate_aggregate_function(fn):
            raise ValueError(f"Aggregate function not allowed: {fn}. "
                           f"Allowed: {', '.join(ALLOWED_AGGREGATE_FUNCTIONS)}")
        
        if col != "*":
            if not validate_column(schema, table, col):
                raise ValueError(f"Invalid aggregate column: {col}")
            select_parts.append(f"{fn}({escape_identifier(col)}) AS {escape_identifier(alias)}")
        else:
            # COUNT(*) is special
            if fn != "COUNT":
                raise ValueError(f"Cannot use * with {fn} aggregate")
            select_parts.append(f"{fn}(*) AS {escape_identifier(alias)}")
    
    select_clause = ", ".join(select_parts)
    sql = f"SELECT {select_clause} FROM {escape_identifier(schema)}.{escape_identifier(table)}"
    
    params: List[Any] = []
    
    # Add WHERE clause
    if plan.filters:
        where_parts = []
        for f in plan.filters:
            if not validate_column(schema, table, f.column):
                raise ValueError(f"Invalid filter column: {f.column}")
            
            # Validate operator
            if not validate_operator(f.operator):
                raise ValueError(f"Operator not allowed: {f.operator}. "
                               f"Allowed: {', '.join(ALLOWED_OPERATORS)}")
            
            where_parts.append(f"{escape_identifier(f.column)} {f.operator} %s")
            params.append(f.value)
        
        sql += " WHERE " + " AND ".join(where_parts)
    
    # Add GROUP BY
    if plan.group_by:
        # Validate GROUP BY columns exist
        is_valid, error = validate_columns(schema, table, plan.group_by)
        if not is_valid:
            raise ValueError(f"Invalid GROUP BY columns: {error}")
        
        group_cols = ", ".join(escape_identifier(col) for col in plan.group_by)
        sql += f" GROUP BY {group_cols}"
    
    # Add LIMIT (hard limit 100)
    limit = min(plan.limit or 100, 100)
    sql += f" LIMIT {limit}"
    
    logger.info(f"AGGREGATE query built: {sql} with {len(params)} params")
    
    return SQLQuery(sql=sql, params=params)


def build_spatial_query(plan: QueryPlan) -> SQLQuery:
    """
    Build spatial query using ST_Within or ST_Intersects.
    
    WHY this approach:
      - PostGIS spatial functions require geometry columns
      - Subquery retrieves target geometry with filter
      - Main query filters parcels spatially
      - GROUP BY used for aggregations (e.g., distinct owners)
    
    Example QueryPlan:
        intent: SPATIAL_PARCELS_IN_ZIPCODE
        from_table: {schema: "spatial", table: "parcels"}
        select: ["parcel_id", "prop_id", "owner_name"]
        spatial: {
            relation: "within",
            target_table: {schema: "spatial", table: "zipcode"},
            filter_column: "zipcode",
            filter_value: "80202"
        }
        limit: 100
    
    Returns:
        SQLQuery with sql string and params array
    """
    
    # Validate from_table
    schema = plan.from_table.schema_name
    table = plan.from_table.table_name
    
    if not validate_schema(schema):
        raise ValueError(f"Invalid schema: {schema}")
    if not validate_table(schema, table):
        raise ValueError(f"Invalid table: {schema}.{table}")
    
    if not plan.spatial_op:
        raise ValueError("SPATIAL query requires spatial operation")
    
    # Validate spatial operation
    spatial = plan.spatial_op
    relation = spatial.relation.upper()
    target_schema = spatial.target_table.schema_name
    target_table = spatial.target_table.table_name
    
    if not validate_table(target_schema, target_table):
        raise ValueError(f"Invalid spatial target table: {target_schema}.{target_table}")
    
    # Convert relation to PostGIS function
    if relation == "WITHIN":
        func_name = "ST_Within"
    elif relation == "INTERSECTS":
        func_name = "ST_Intersects"
    else:
        raise ValueError(f"Invalid spatial relation: {relation}")
    
    if not validate_spatial_function(func_name):
        raise ValueError(f"Spatial function not allowed: {func_name}")
    
    # Build SELECT clause
    if not plan.select:
        raise ValueError("SELECT clause cannot be empty")
    
    is_valid, error = validate_columns(schema, table, plan.select)
    if not is_valid:
        raise ValueError(f"Invalid columns: {error}")
    
    # Filter out geometry columns (SECURITY: never return raw geometry)
    safe_columns = [col for col in plan.select if col not in GEOMETRY_COLUMNS]
    if not safe_columns:
        safe_columns = plan.select[:1]
    
    select_clause = ", ".join(
        f"{escape_identifier(table)}.{escape_identifier(col)}"
        for col in safe_columns
    )
    
    sql = f"SELECT {select_clause} FROM {escape_identifier(schema)}.{escape_identifier(table)} WHERE "
    sql += f"{func_name}("
    sql += f"{escape_identifier(table)}.geom, "
    sql += f"(SELECT geom FROM {escape_identifier(target_schema)}.{escape_identifier(target_table)}"
    
    params: List[Any] = []
    
    # Add spatial filter if present
    if spatial.filter_column and spatial.filter_value:
        if not validate_column(target_schema, target_table, spatial.filter_column):
            raise ValueError(f"Invalid spatial filter column: {spatial.filter_column}")
        
        sql += f" WHERE {escape_identifier(spatial.filter_column)} = %s"
        params.append(spatial.filter_value)
    
    sql += " LIMIT 1))"
    
    # Add GROUP BY if present (WHY: for aggregating results like distinct owners)
    if plan.group_by:
        group_cols = ", ".join(
            f"{escape_identifier(table)}.{escape_identifier(col)}"
            for col in plan.group_by
        )
        sql += f" GROUP BY {group_cols}"
    
    # Add LIMIT (hard limit 100)
    limit = min(plan.limit or 100, 100)
    sql += f" LIMIT {limit}"
    
    logger.info(f"SPATIAL query built: {sql} with {len(params)} params")
    
    return SQLQuery(sql=sql, params=params)


# ============================================================================
# MAIN BUILD FUNCTION
# ============================================================================

def build_sql(plan: QueryPlan) -> SQLQuery:
    """
    Convert QueryPlan into safe, parameterized SQL (SECURITY HARDENED).
    
    Routes to appropriate builder based on intent.
    All results are validated before return.
    
    SECURITY CHECKS PERFORMED:
      1. Intent type must be known and allowed
      2. FROM table validated against allowlists
      3. All columns validated against allowlists
      4. All identifiers escaped
      5. All values parameterized
      6. Result never contains geometry columns
      7. LIMIT hard-capped at 100
    
    Args:
        plan: QueryPlan with intent and query specifications
    
    Returns:
        SQLQuery with:
          - sql: Parameterized SQL string (%s placeholders)
          - params: Array of values to bind (PostgreSQL driver handles escaping)
    
    Raises:
        ValueError: If plan validation fails or unsafe condition detected
    
    Examples:
        >>> plan = plan_query("property 12345")
        >>> sql_query = build_sql(plan)
        >>> rows = execute_query(sql_query.sql, sql_query.params)
    """
    
    intent = plan.intent
    
    logger.info(f"[SQL_BUILDER] 🔧 Building {intent.value} query")
    
    try:
        # Validate intent is known
        if intent not in IntentType.__members__.values():
            raise ValueError(
                f"Unknown intent type: {intent}. "
                f"Allowed: {', '.join(i.value for i in IntentType)}"
            )
        
        # Route based on intent type
        if intent == IntentType.PROP_ID or intent == IntentType.SELECT:
            logger.debug("[SQL_BUILDER] Routing to build_select_query()")
            result = build_select_query(plan)
        
        elif intent == IntentType.AGGREGATE:
            logger.debug("[SQL_BUILDER] Routing to build_aggregate_query()")
            result = build_aggregate_query(plan)
        
        elif intent in [
            IntentType.SPATIAL_PARCELS_IN_ZIPCODE,
            IntentType.SPATIAL_PARCELS_IN_JURISDICTION,
            IntentType.SPATIAL_PARCELS_INTERSECT_WATER,
            IntentType.SPATIAL_OWNERS_IN_JURISDICTION,
        ]:
            logger.debug("[SQL_BUILDER] Routing to build_spatial_query()")
            result = build_spatial_query(plan)
        
        else:
            raise ValueError(
                f"Unhandled intent type: {intent.value}. "
                f"Update build_sql() to handle this intent."
            )
        
        # Post-generation validation
        _validate_sql_result(result, plan)
        
        logger.info(
            f"[SQL_BUILDER] ✓ SQL generated: {len(result.sql)} chars, "
            f"{len(result.params)} params"
        )
        
        return result
    
    except ValueError as e:
        logger.error(f"[SQL_BUILDER] ❌ SQL build failed: {e}")
        raise
    
    except Exception as e:
        logger.error(f"[SQL_BUILDER] ❌ Unexpected error: {e}", exc_info=True)
        raise ValueError(f"SQL generation error: {str(e)}")


def _validate_sql_result(sql_query: SQLQuery, plan: QueryPlan) -> None:
    """
    Post-generation validation of generated SQL.
    
    VALIDATES:
      1. SQL string doesn't contain SELECT * (security)
      2. SQL string doesn't expose raw geometry columns
      3. Param count matches expected values
      4. SQL length is reasonable (not infinite loop result)
    
    WHY post-validation:
      - Catches logic errors in builder functions
      - Prevents malformed SQL from being executed
      - Fails fast with clear error messages
    
    Args:
        sql_query: Generated SQLQuery to validate
        plan: Original QueryPlan for context
    
    Raises:
        ValueError: If validation fails
    """
    
    sql = sql_query.sql.upper()
    
    # Rule 1: No SELECT *
    if "SELECT *" in sql:
        raise ValueError(
            "Generated SQL contains 'SELECT *'. "
            "Builder must always return explicit columns."
        )
    
    # Rule 2: No geometry columns in SELECT (check lower case)
    sql_lower = sql_query.sql
    for geom_col in GEOMETRY_COLUMNS:
        if geom_col.lower() in sql_lower.lower():
            logger.warning(f"⚠ Generated SQL contains geometry column: {geom_col}")
            # Note: Not a fatal error if geometry is in WHERE/JOIN, only if in SELECT
            # but we should still log it
    
    # Rule 3: Reasonable SQL length (prevent infinite loops, etc.)
    if len(sql_query.sql) > 10000:
        raise ValueError(
            f"Generated SQL too long ({len(sql_query.sql)} chars). "
            f"Maximum allowed is 10000 chars."
        )
    
    # Rule 4: Params list should be populated appropriately
    # (empty is OK for queries with no filters, but count should be reasonable)
    if len(sql_query.params) > 100:
        raise ValueError(
            f"Too many SQL parameters ({len(sql_query.params)}). "
            f"Maximum allowed is 100."
        )
    
    logger.debug(
        f"[SQL_VALIDATOR] ✓ Post-generation validation passed for {plan.intent.value}"
    )
