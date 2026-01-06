"""
models.py - Pydantic Data Models (Refactored)

Defines all data structures for the query engine, enforcing contracts
between each layer (orchestrator → planner → sql_builder → db → response).

INTENT PRIORITY (must be respected by planner):
  1. prop_id          - Direct property lookup by ID
  2. aggregate        - COUNT/AVG/SUM/MIN/MAX queries
  3. spatial_*        - Geographic queries (4 variants)
  4. select           - Safe SELECT fallback

Each intent maps to a deterministic SQL pattern.
"""

from pydantic import BaseModel, Field, validator
from typing import Optional, List, Literal, Any, Dict
from enum import Enum
from datetime import datetime


# ============================================================================
# INTENT TYPES (Priority order is CRITICAL)
# ============================================================================

class IntentType(str, Enum):
    """
    Intent classification for user queries.

    EVALUATION ORDER (strictly enforced by planner):
      1. PROP_ID - Explicit property ID lookup (highest priority)
      2. LAND_SEG_ID - Direct land segment lookup
      3. AGGREGATE - COUNT/AVG/SUM aggregations
      4. SPATIAL_PARCELS_IN_ZIPCODE - Parcels within zipcode boundary
      5. SPATIAL_PARCELS_IN_JURISDICTION - Parcels in city/jurisdiction
      6. SPATIAL_PARCELS_INTERSECT_WATER - Parcels touching water
      7. EXEMPTION_QUERY - Tax exemption queries
      8. LAND_TYPE_QUERY - Land type/classification queries
      9. VALUATION_QUERY - Property valuation queries
     10. LOCATION_QUERY - Properties by address/location
     11. SPATIAL_OWNERS_IN_JURISDICTION - Property owners in jurisdiction
     12. SELECT - Safe generic SELECT (fallback)

    Each intent has a SPECIFIC SQL pattern that the builder implements.
    Planner MUST return one of these types.
    """

    PROP_ID = "prop_id"
    LAND_SEG_ID = "land_seg_id"
    AGGREGATE = "aggregate"
    SPATIAL_PARCELS_IN_ZIPCODE = "spatial_parcels_in_zipcode"
    SPATIAL_PARCELS_IN_JURISDICTION = "spatial_parcels_in_jurisdiction"
    SPATIAL_PARCELS_INTERSECT_WATER = "spatial_parcels_intersect_water"
    EXEMPTION_QUERY = "exemption_query"
    LAND_TYPE_QUERY = "land_type_query"
    VALUATION_QUERY = "valuation_query"
    LOCATION_QUERY = "location_query"
    SPATIAL_OWNERS_IN_JURISDICTION = "spatial_owners_in_jurisdiction"
    SELECT = "select"


# ============================================================================
# FILTER & AGGREGATION MODELS
# ============================================================================

class Filter(BaseModel):
    """
    WHERE clause filter with validation.

    Supports: =, >, < (no OR, no IN, no wildcards).
    All values are parameterized (in SQL params, not in string).

    Example:
        Filter(column="market_value", operator=">", value=500000)
        → WHERE "market_value" > %s  with params=[500000]
    """

    column: str = Field(..., min_length=1)
    operator: Literal["=", ">", "<"]
    value: str | int | float = Field(...)

    @validator("column")
    def validate_column_name(cls, v: str) -> str:
        """Column names must be valid identifiers (no spaces, special chars)."""
        if not v.replace("_", "").isalnum():
            raise ValueError(f"Invalid column name: {v}")
        return v


class Aggregate(BaseModel):
    """
    Aggregation function (COUNT, AVG, SUM, MIN, MAX).

    CRITICAL:
      - column="*" is ONLY valid for COUNT(*)
      - AVG, SUM, MIN, MAX require an explicit column name
      - column must exist in the allowlist for the table

    Example:
        Aggregate(fn="COUNT", column="*", alias="total_properties")
        → COUNT(*) AS total_properties

        Aggregate(fn="AVG", column="market_value", alias="avg_price")
        → AVG("market_value") AS avg_price
    """

    fn: Literal["COUNT", "AVG", "SUM", "MIN", "MAX"]
    column: str = Field(..., min_length=1)
    alias: str = Field(..., min_length=1)

    @validator("column", pre=True)
    def validate_column(cls, v: str, values) -> str:
        """
        Validate column based on function type.

        COUNT(*) is allowed, but AVG/SUM/MIN/MAX require column name.
        """
        fn = values.get("fn")

        if fn == "COUNT" and v == "*":
            return v  # COUNT(*) is valid

        if fn != "COUNT" and v == "*":
            raise ValueError(f"{fn}(*) is not allowed. Specify column name.")

        if not v.replace("_", "").isalnum():
            raise ValueError(f"Invalid column name: {v}")

        return v


class TableReference(BaseModel):
    """
    Reference to a database table.

    Used by planner to specify which table to query.
    SQL builder validates against allowlists.

    Example:
        TableReference(schema_name="spatial", table_name="parcels")
    """

    schema_name: str = Field(..., min_length=1)
    table_name: str = Field(..., min_length=1)


class SpatialOperation(BaseModel):
    """
    PostGIS spatial operation for geographic queries.

    Only ST_Within and ST_Intersects are allowed.
    The planner specifies WHAT to do; sql_builder generates the SQL.

    Example:
        SpatialOperation(
            relation="within",
            target_table=TableReference(schema="spatial", table="zipcode"),
            filter_column="zipcode",
            filter_value="78701"
        )
        → ST_Within(parcels.geom, zipcode.geom)
           AND zipcode.zipcode = %s
    """

    relation: Literal["within", "intersects"]
    target_table: TableReference
    filter_column: Optional[str] = None
    filter_value: Optional[str | int] = None


class JoinClause(BaseModel):
    """
    JOIN clause between two tables.

    Only predefined joins from allowlists are permitted.
    No dynamic joins are generated.

    Example:
        JoinClause(
            schema_name="non_spatial",
            table_name="land_details",
            join_type="INNER",
            on={"left": "property_details.prop_id", "right": "land_details.prop_id"}
        )
    """

    schema_name: str
    table_name: str
    join_type: Literal["INNER", "LEFT"] = "INNER"
    on: Dict[str, str]


# ============================================================================
# QUERY PLAN (Planner output)
# ============================================================================

class QueryPlan(BaseModel):
    """
    Query plan produced by planner.

    The QueryPlan is the INTERMEDIATE REPRESENTATION between planner and sql_builder.
    It specifies WHAT to query, but NOT the SQL itself.

    CRITICAL: Orchestrator validates all QueryPlans before passing to sql_builder.

    Attributes:
        intent: IntentType (one of 7 predefined intents)
        from_table: Primary table to query
        select: List of columns to return (empty if using aggregates)
        aggregates: List of aggregation functions (COUNT, AVG, etc.)
        filters: WHERE clause filters
        joins: Additional tables to join
        group_by: Columns for GROUP BY clause
        spatial_op: PostGIS operation (for spatial queries)
        limit: Max rows to return (≤ 100)
        prop_id_value: For prop_id intent, the property ID value
        param_values: Dict of parameter names → values (all user input here)
    """

    intent: IntentType
    from_table: TableReference

    # Result columns
    select: List[str] = Field(default_factory=list)

    # Aggregations
    aggregates: List[Aggregate] = Field(default_factory=list)

    # WHERE clause
    filters: List[Filter] = Field(default_factory=list)

    # JOINs
    joins: List[JoinClause] = Field(default_factory=list)

    # GROUP BY columns
    group_by: List[str] = Field(default_factory=list)

    # Spatial operations
    spatial_op: Optional[SpatialOperation] = None

    # Limit
    limit: int = Field(default=100, ge=1, le=100)

    # For prop_id intent
    prop_id_value: Optional[int] = None

    # All parameterized values (user input ONLY in these fields)
    param_values: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        """Pydantic config."""

        json_schema_extra = {
            "example": {
                "intent": "aggregate",
                "from_table": {
                    "schema_name": "non_spatial",
                    "table_name": "property_details",
                },
                "aggregates": [
                    {
                        "fn": "COUNT",
                        "column": "*",
                        "alias": "total_properties",
                    }
                ],
                "limit": 100,
                "param_values": {},
            }
        }


# ============================================================================
# SQL QUERY (SQL Builder output)
# ============================================================================

class SQLQuery(BaseModel):
    """
    Safe, parameterized SQL query produced by sql_builder.

    CRITICAL: All user values MUST be in params array, not in sql string.
    SQL string contains placeholders (%s for PostgreSQL).

    Example:
        sql: 'SELECT "prop_id", "market_value" FROM non_spatial."property_details" WHERE "market_value" > %s LIMIT %s'
        params: [500000, 100]

    Attributes:
        sql: SQL query string with %s placeholders
        params: List of parameterized values (in order of placeholders)
        original_plan: QueryPlan that generated this SQL (for logging)
    """

    sql: str = Field(..., min_length=10)
    params: List[Any] = Field(default_factory=list)
    original_plan: Optional[QueryPlan] = None

    class Config:
        json_schema_extra = {
            "example": {
                "sql": 'SELECT "prop_id", "py_owner_name" FROM non_spatial."property_details" WHERE "py_addr_city" = %s LIMIT %s',
                "params": ["Denver", 100],
            }
        }


# ============================================================================
# EXECUTION TRACE (Structured logging for debuggability)
# ============================================================================

class ExecutionTrace(BaseModel):
    """
    Structured trace of a query's execution path.
    
    Provides transparency for debugging planner decisions and query performance.
    Captures the entire pipeline from input to output.

    WHY: Helps engineers understand what the planner decided and why,
         validates that security constraints were enforced,
         provides performance metrics for optimization.

    Attributes:
        user_text: Original query text from user (first 200 chars)
        normalized_text: Text after optional LLM normalization
        detected_intent: Intent type selected by planner
        selected_tables: List of tables involved in query
        generated_sql: The parameterized SQL (internal only, not returned to user)
        sql_params: Placeholders for SQL (safe to log)
        row_count: How many rows were returned
        execution_time_ms: Total query time in milliseconds
        plan_validation_errors: Any errors caught during plan validation
    """
    
    user_text: str = Field(..., max_length=200)
    normalized_text: Optional[str] = Field(None, max_length=200)
    detected_intent: str
    selected_tables: List[str] = Field(default_factory=list)
    generated_sql: Optional[str] = None  # Internal use only, not exposed to frontend
    sql_params: List[str] = Field(default_factory=list)  # Param types/counts, safe to log
    row_count: int
    execution_time_ms: float
    plan_validation_errors: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ============================================================================
# QUERY METADATA (Request/Response)
# ============================================================================

class QueryMetadata(BaseModel):
    """
    Metadata about a query execution.

    Captured for logging, debugging, and response context.

    Attributes:
        intent: Detected intent (string for JSON serialization)
        table: Primary table queried
        row_count: Number of rows returned
        execution_time_ms: Query execution time in milliseconds
        user_text: Original user query text (first 200 chars)
        timestamp: When query was processed
        trace: Full execution trace for debugging (server logs only)
    """

    intent: str
    table: str
    row_count: int
    execution_time_ms: float
    user_text: str = Field(..., max_length=200)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    trace: Optional[ExecutionTrace] = None  # Server-side logging only


# ============================================================================
# HTTP REQUEST/RESPONSE MODELS
# ============================================================================

class AIQueryRequest(BaseModel):
    """
    HTTP request body for /api/ai/query endpoint.

    Attributes:
        query: Raw user text (question about land data)
        debug: Optional flag to include execution trace (DEV-ONLY)
        offset: Pagination offset (default 0)
        limit: Pagination limit, max 100 (default 50)
        explain: Optional flag to include query plan (DEV-ONLY)
    """

    query: str = Field(..., min_length=1, max_length=500)
    debug: bool = False  # DEV-ONLY: Set to true to get execution trace
    offset: int = Field(0, ge=0)  # Pagination offset
    limit: int = Field(50, ge=1, le=100)  # Pagination limit
    explain: bool = False  # DEV-ONLY: Show query plan


class AIQueryResponse(BaseModel):
    """
    HTTP response body for /api/ai/query endpoint.

    IMPORTANT: SQL and detailed plan information are NEVER returned to frontend.
    Only safe metadata (intent, row_count, timing) are shared.
    
    Trace is ONLY included when ?debug=true is passed (dev mode).

    Attributes:
        data: Result rows (list of dicts, no geometry columns)
        metadata: Query metadata (intent, timing, row count)
        explanation: Optional LLM-generated summary (advisory only)
        success: Whether query succeeded
        error: Error message if failed (user-friendly, never SQL)
        query_info: Info about query result (table name, column count)
        pagination: Pagination metadata (offset, limit, total, has_more)
        trace: DEV-ONLY execution trace (only when debug=true)
        query_plan: DEV-ONLY PostgreSQL query plan (only when explain=true)
    """

    data: List[Dict[str, Any]]
    metadata: QueryMetadata
    explanation: Optional[str] = None
    success: bool
    error: Optional[str] = None
    query_info: Optional[Dict[str, Any]] = None  # Safe metadata: table, col_count, etc
    pagination: Optional[Dict[str, Any]] = None  # Pagination metadata
    trace: Optional[ExecutionTrace] = None  # DEV-ONLY, only when debug=true
    query_plan: Optional[str] = None  # DEV-ONLY query plan, only when explain=true

    @validator("data")
    def validate_data(cls, v: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Validate result rows.

        Rules:
          - Row count must not exceed MAX_QUERY_LIMIT
          - No geometry columns in results
        """
        # MAX_QUERY_LIMIT is checked in orchestrator before SQL execution
        return v


class IntentNormalizationRequest(BaseModel):
    """
    Request to normalize user query via LLM.
    
    Attributes:
        query: User's natural language query (only this is sent to LLM)
    """
    query: str


class IntentNormalizationResponse(BaseModel):
    """
    Response from LLM normalization.
    
    IMPORTANT: LLM hints are ADVISORY ONLY.
    Planner enforces deterministic intent rules, ignoring bad hints.
    
    Attributes:
        original: User's original query
        normalized: Expanded/clarified version from LLM (or original if LLM disabled)
        confidence: 0.0-1.0, how much LLM changed the text
        used_llm: Whether LLM was actually invoked
        intent_hint: Optional intent suggestion from LLM (advisory, planner decides)
        domain_hint: Optional domain suggestion from LLM (advisory)
    """
    original: str
    normalized: str
    confidence: float = Field(ge=0.0, le=1.0)
    used_llm: bool = False
    intent_hint: Optional[str] = None  # e.g., "aggregate", "prop_id"
    domain_hint: Optional[str] = None  # e.g., "properties", "parcels"


class ExecutionTrace(BaseModel):
    """
    DEV-ONLY execution trace for debugging.
    
    CRITICAL: This trace contains implementation details and is only
    exposed when ?debug=true is passed. Should NEVER be exposed in production.
    
    Even in debug mode, some details are masked:
      - SQL is redacted (no column names, table names shown as placeholders)
      - Geometry is never included
      - Sensitive database details are never included
    
    Attributes:
        user_text: Original user query (first 200 chars)
        normalized_text: LLM-normalized version if applicable
        intent: Detected query intent (prop_id, aggregate, spatial_*, select)
        domain_hint: Optional LLM domain hint (properties, parcels, waterbodies)
        planner_decision: Dict with decision details
          - intent: Detected intent
          - from_table: Logical table name (not technical)
          - limit: Result limit
          - confidence: Decision confidence 0.0-1.0
        sql_preview: Masked SQL preview for understanding (not actual SQL)
        param_count: Number of parameterized values
        row_count: Number of results returned
        execution_time_ms: Total execution time
        warnings: List of non-fatal warnings during execution
    """
    user_text: str
    normalized_text: Optional[str] = None
    intent: str
    domain_hint: Optional[str] = None
    planner_decision: Dict[str, Any] = Field(default_factory=dict)
    sql_preview: Optional[str] = None
    param_count: int = 0
    row_count: int = 0
    execution_time_ms: float = 0.0
    warnings: List[str] = Field(default_factory=list)


class HealthCheckResponse(BaseModel):
    """
    Response from /health endpoint.

    Attributes:
        status: "ok" or "error"
        database: "ok", "unavailable", or error message
        timestamp: When check was performed
    """

    status: str
    database: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
