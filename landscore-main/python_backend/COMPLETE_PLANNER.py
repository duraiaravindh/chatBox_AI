"""
COMPLETE REFACTORED PLANNER.PY

This is the FULL, PRODUCTION-READY code for planner.py.

HOW TO USE THIS:
  1. Open: python_backend/app/planner.py
  2. Select all (Ctrl+A)
  3. Delete everything
  4. Paste this entire content
  5. Save the file
  6. Verify: python -m py_compile python_backend/app/planner.py

This file enforces strict intent priority and includes comprehensive logging.
"""

"""
planner.py - Intent Detection Engine (Production-Grade)

Detects user intent from natural language queries using regex patterns.
Returns a QueryPlan that specifies WHAT to query (not SQL itself).

ARCHITECTURE GUARANTEE:
  ✓ NEVER generates SQL
  ✓ NEVER accesses the database
  ✓ NEVER reads table/column schema
  ✓ ONLY analyzes user message and returns QueryPlan
  ✓ Output validated by orchestrator before SQL generation

INTENT PRIORITY (strictly enforced in evaluation order):
  1. PROP_ID - Direct property lookup by ID (HIGHEST)
  2. AGGREGATE - COUNT/AVG/SUM/MIN/MAX queries
  3. SPATIAL (4 variants) - Geographic queries with PostGIS
  4. SELECT - Default fallback for generic SELECT (LOWEST)

Each intent maps to a SPECIFIC, DETERMINISTIC SQL pattern in sql_builder.py.
Planner MUST NOT make SQL decisions.
"""

import re
import logging
from typing import Optional, List, Tuple, Dict, Any
from app.models import (
    QueryPlan,
    IntentType,
    Filter,
    Aggregate,
    TableReference,
    SpatialOperation,
    JoinClause
)

logger = logging.getLogger(__name__)

# ============================================================================
# REGEX PATTERNS (Organized by Priority)
# ============================================================================

# PRIORITY 1: PROP_ID - Direct property ID lookup (HIGHEST PRIORITY)
PROP_ID_PATTERNS = [
    r'property\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
    r'prop(?:erty)?\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
    r'find\s+property\s*(?:id)?\s+(\d{6,8})',
    r'lookup\s+property\s*(?:id)?\s+(\d{6,8})',
    r'show\s+property\s+(\d{6,8})',
    r'get\s+property\s+(\d{6,8})',
    r'details?\s+for\s+prop(?:erty)?\s*(?:id)?\s+(\d{6,8})',
    r'^(\d{6,8})(?:\s+property)?$',
]

# PRIORITY 2: AGGREGATE - COUNT/AVG/SUM/MIN/MAX
AGGREGATE_PATTERNS = {
    'COUNT': [
        r'how\s+many\s+(?:properties|parcels|owners)',
        r'count\s+(?:all\s+)?(?:properties|parcels|owners)',
        r'total\s+(?:number\s+(?:of\s+))?(?:properties|parcels|owners)',
        r'number\s+of\s+(?:properties|parcels|owners)',
        r'(?:properties|parcels|owners)\s+(?:in\s+)?total',
    ],
    'AVG': [
        r'average\s+(?:market\s+)?(?:value|price)',
        r'mean\s+(?:market\s+)?(?:value|price)',
        r'typical\s+(?:value|price)',
    ],
    'SUM': [
        r'total\s+(?:value|price|market\s+value)',
        r'sum\s+(?:value|price)',
        r'combined\s+(?:value|price)',
    ],
    'MIN': [
        r'minimum\s+(?:value|price)',
        r'lowest\s+(?:value|price)',
    ],
    'MAX': [
        r'maximum\s+(?:value|price)',
        r'highest\s+(?:value|price)',
    ],
}

# PRIORITY 3a: SPATIAL_PARCELS_IN_ZIPCODE
PARCELS_IN_ZIPCODE_PATTERNS = [
    r'(?:parcels|properties)\s+(?:inside\s+)?(?:in\s+)?zip(?:code)?\s*:?\s*(\d{5})',
    r'zip(?:code)?\s*:?\s*(\d{5})',
    r'zipcode\s+(\d{5})',
    r'(?:within|inside)\s+zip(?:code)?\s+(\d{5})',
]

# PRIORITY 3b: SPATIAL_PARCELS_IN_JURISDICTION
PARCELS_IN_JURISDICTION_PATTERNS = [
    r'(?:parcels|properties)\s+(?:inside\s+)?(?:in\s+)?(?:city|jurisdiction|municipality)\s+(\w+)',
    r'(?:city|jurisdiction|municipality)\s+(\w+)',
    r'(?:in|inside)\s+(?:the\s+)?(?:city|jurisdiction)\s+(?:of\s+)?(\w+)',
]

# PRIORITY 3c: SPATIAL_PARCELS_INTERSECT_WATER
PARCELS_INTERSECT_WATER_PATTERNS = [
    r'(?:parcels|properties)\s+(?:intersect|touching|near|by)\s+(?:water|waterbody|waterbodies)',
    r'(?:parcels|properties)\s+(?:with|that touch|that intersect)\s+(?:water|waterbody)',
    r'which\s+(?:parcels|properties)\s+(?:intersect|touch)\s+water',
]

# PRIORITY 3d: SPATIAL_OWNERS_IN_JURISDICTION
OWNERS_IN_JURISDICTION_PATTERNS = [
    r'(?:owners|owner\s+names?)\s+(?:in|from)\s+(?:city|jurisdiction)\s+(\w+)',
    r'who\s+owns\s+(?:properties|parcels)\s+(?:in|inside)\s+(?:city|jurisdiction)\s+(\w+)',
    r'(?:list|show)\s+(?:owners?)\s+(?:in|inside)\s+(\w+)',
]

# PRIORITY 4: SELECT - Generic fallback
SELECT_PATTERNS = [
    r'(?:show|find|get|list|display|search|fetch)\s+',
    r'(?:sample|example|some)\s+(?:properties|parcels)',
    r'(?:properties|parcels|owners|property|parcel)',
]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _extract_match(patterns: List[str], text: str) -> Optional[str]:
    """
    Try to match text against a list of regex patterns.
    Returns the first captured group if pattern has groups,
    otherwise returns the full match.
    
    Args:
        patterns: List of regex patterns to try
        text: Text to search in (will be lowercased)
        
    Returns:
        First match (group 1 if exists, else full match), or None
    """
    text_lower = text.lower().strip()
    
    for pattern in patterns:
        match = re.search(pattern, text_lower, re.IGNORECASE)
        if match:
            # Return first group if pattern has capturing groups
            if match.groups():
                return match.group(1)
            else:
                return match.group(0)
    
    return None


def _detect_prop_id(text: str) -> Optional[int]:
    """
    Detect PROP_ID intent - highest priority.
    
    Returns:
        Integer property ID if detected, else None
    """
    prop_id_str = _extract_match(PROP_ID_PATTERNS, text)
    
    if prop_id_str:
        try:
            prop_id = int(prop_id_str)
            logger.info(f"[PLANNER] Detected PROP_ID: {prop_id}")
            return prop_id
        except (ValueError, TypeError):
            return None
    
    return None


def _detect_aggregate(text: str) -> Optional[Tuple[str, str]]:
    """
    Detect aggregate function and infer target column.
    
    Returns:
        Tuple of (function_name, column_name) or None
    """
    text_lower = text.lower()
    
    for fn, patterns in AGGREGATE_PATTERNS.items():
        if _extract_match(patterns, text_lower):
            # Determine column based on function type
            if fn == 'COUNT':
                column = '*'  # COUNT(*)
            elif fn in ('AVG', 'SUM', 'MIN', 'MAX'):
                # Infer column from text hints
                if 'market' in text_lower and 'value' in text_lower:
                    column = 'market_value'
                elif 'assessed' in text_lower:
                    column = 'assessed_val'
                elif 'value' in text_lower:
                    column = 'market_value'
                else:
                    column = 'market_value'  # Safe default
            else:
                column = '*'
            
            logger.info(f"[PLANNER] Detected AGGREGATE: {fn}({column})")
            return (fn, column)
    
    return None


def _detect_spatial_zipcode(text: str) -> Optional[str]:
    """
    Detect SPATIAL_PARCELS_IN_ZIPCODE intent.
    
    Returns:
        5-digit zipcode if detected, else None
    """
    zipcode = _extract_match(PARCELS_IN_ZIPCODE_PATTERNS, text)
    
    if zipcode and len(zipcode) == 5 and zipcode.isdigit():
        logger.info(f"[PLANNER] Detected SPATIAL_PARCELS_IN_ZIPCODE: {zipcode}")
        return zipcode
    
    return None


def _detect_spatial_jurisdiction(text: str) -> Optional[str]:
    """
    Detect SPATIAL_PARCELS_IN_JURISDICTION intent.
    
    Returns:
        Jurisdiction name if detected, else None
    """
    jurisdiction = _extract_match(PARCELS_IN_JURISDICTION_PATTERNS, text)
    
    if jurisdiction:
        logger.info(f"[PLANNER] Detected SPATIAL_PARCELS_IN_JURISDICTION: {jurisdiction}")
        return jurisdiction
    
    return None


def _detect_spatial_water(text: str) -> bool:
    """
    Detect SPATIAL_PARCELS_INTERSECT_WATER intent.
    
    Returns:
        True if water/waterbody mentioned, False otherwise
    """
    found = bool(_extract_match(PARCELS_INTERSECT_WATER_PATTERNS, text))
    
    if found:
        logger.info("[PLANNER] Detected SPATIAL_PARCELS_INTERSECT_WATER")
    
    return found


def _detect_owners_in_jurisdiction(text: str) -> Optional[str]:
    """
    Detect SPATIAL_OWNERS_IN_JURISDICTION intent.
    
    Returns:
        Jurisdiction name if detected, else None
    """
    jurisdiction = _extract_match(OWNERS_IN_JURISDICTION_PATTERNS, text)
    
    if jurisdiction:
        logger.info(f"[PLANNER] Detected SPATIAL_OWNERS_IN_JURISDICTION: {jurisdiction}")
        return jurisdiction
    
    return None


# ============================================================================
# MAIN PLANNER FUNCTION
# ============================================================================

def plan_query(message: str) -> Optional[QueryPlan]:
    """
    Analyze user message and produce a deterministic QueryPlan.
    
    INTENT PRIORITY (strictly enforced, evaluated in this order):
      1. PROP_ID - Exact property ID lookup
      2. AGGREGATE - COUNT/AVG/SUM/MIN/MAX  
      3. SPATIAL variants - Geographic queries
      4. SELECT - Default fallback
    
    Args:
        message: Raw user input (natural language query)
    
    Returns:
        QueryPlan object (will be validated by orchestrator)
        Returns None if no intent detected
        
    Raises:
        None - always returns QueryPlan or None
    
    Examples:
        >>> plan_query("property 252634")
        QueryPlan(intent=PROP_ID, ...)
        
        >>> plan_query("how many properties are there")
        QueryPlan(intent=AGGREGATE, aggregates=[Aggregate(fn='COUNT', ...)], ...)
        
        >>> plan_query("show parcels in zipcode 78701")
        QueryPlan(intent=SPATIAL_PARCELS_IN_ZIPCODE, spatial_op=..., ...)
    """
    
    if not message or not message.strip():
        logger.warning("[PLANNER] Empty message received")
        return None
    
    message = message.strip()
    logger.info(f"[PLANNER] Planning query: {message[:100]}")
    
    # ========================================================================
    # PRIORITY 1: PROP_ID - Direct property lookup (HIGHEST)
    # ========================================================================
    
    prop_id = _detect_prop_id(message)
    if prop_id is not None:
        logger.info(f"[PLANNER] → Intent: PROP_ID")
        
        return QueryPlan(
            intent=IntentType.PROP_ID,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=['prop_id', 'py_owner_name', 'py_addr_city', 'market_value'],
            filters=[Filter(column='prop_id', operator='=', value=prop_id)],
            limit=100,
            prop_id_value=prop_id,
            param_values={'prop_id': prop_id}
        )
    
    # ========================================================================
    # PRIORITY 2: AGGREGATE - COUNT/AVG/SUM/MIN/MAX (HIGH)
    # ========================================================================
    
    aggregate_result = _detect_aggregate(message)
    if aggregate_result:
        fn, column = aggregate_result
        logger.info(f"[PLANNER] → Intent: AGGREGATE")
        
        # Infer GROUP BY columns if present in query
        group_by_cols = []
        if 'city' in message.lower():
            group_by_cols = ['py_addr_city']
        elif 'jurisdiction' in message.lower():
            group_by_cols = ['jurisdiction']
        
        return QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=group_by_cols,  # Empty for simple COUNT(*), filled for GROUP BY
            aggregates=[Aggregate(fn=fn, column=column, alias=fn.lower())],
            group_by=group_by_cols,
            limit=100,
            param_values={}
        )
    
    # ========================================================================
    # PRIORITY 3: SPATIAL Queries (4 variants - MEDIUM)
    # ========================================================================
    
    # 3a: SPATIAL_PARCELS_IN_ZIPCODE
    zipcode = _detect_spatial_zipcode(message)
    if zipcode:
        logger.info(f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_ZIPCODE")
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_IN_ZIPCODE,
            from_table=TableReference(
                schema_name='spatial',
                table_name='parcels'
            ),
            select=['parcel_id', 'prop_id', 'owner_name', 'size_acres'],
            spatial_op=SpatialOperation(
                relation='within',
                target_table=TableReference(
                    schema_name='spatial',
                    table_name='zipcode'
                ),
                filter_column='zipcode',
                filter_value=zipcode
            ),
            limit=100,
            param_values={'zipcode': zipcode}
        )
    
    # 3b: SPATIAL_PARCELS_IN_JURISDICTION
    jurisdiction = _detect_spatial_jurisdiction(message)
    if jurisdiction:
        logger.info(f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_JURISDICTION")
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_IN_JURISDICTION,
            from_table=TableReference(
                schema_name='spatial',
                table_name='parcels'
            ),
            select=['parcel_id', 'prop_id', 'owner_name', 'size_acres'],
            spatial_op=SpatialOperation(
                relation='within',
                target_table=TableReference(
                    schema_name='spatial',
                    table_name='jurisdiction'
                ),
                filter_column='city_name',
                filter_value=jurisdiction
            ),
            limit=100,
            param_values={'jurisdiction': jurisdiction}
        )
    
    # 3c: SPATIAL_PARCELS_INTERSECT_WATER
    if _detect_spatial_water(message):
        logger.info(f"[PLANNER] → Intent: SPATIAL_PARCELS_INTERSECT_WATER")
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_INTERSECT_WATER,
            from_table=TableReference(
                schema_name='spatial',
                table_name='parcels'
            ),
            select=['parcel_id', 'prop_id', 'owner_name', 'size_acres'],
            spatial_op=SpatialOperation(
                relation='intersects',
                target_table=TableReference(
                    schema_name='spatial',
                    table_name='waterbodies'
                ),
                filter_column=None,
                filter_value=None
            ),
            limit=100,
            param_values={}
        )
    
    # 3d: SPATIAL_OWNERS_IN_JURISDICTION
    jurisdiction_owners = _detect_owners_in_jurisdiction(message)
    if jurisdiction_owners:
        logger.info(f"[PLANNER] → Intent: SPATIAL_OWNERS_IN_JURISDICTION")
        
        return QueryPlan(
            intent=IntentType.SPATIAL_OWNERS_IN_JURISDICTION,
            from_table=TableReference(
                schema_name='spatial',
                table_name='parcels'
            ),
            select=['owner_name'],
            spatial_op=SpatialOperation(
                relation='within',
                target_table=TableReference(
                    schema_name='spatial',
                    table_name='jurisdiction'
                ),
                filter_column='city_name',
                filter_value=jurisdiction_owners
            ),
            group_by=['owner_name'],
            limit=100,
            param_values={'jurisdiction': jurisdiction_owners}
        )
    
    # ========================================================================
    # PRIORITY 4: SELECT - Default fallback (LOWEST)
    # ========================================================================
    
    if _extract_match(SELECT_PATTERNS, message):
        logger.info(f"[PLANNER] → Intent: SELECT (fallback)")
        
        return QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=['prop_id', 'py_owner_name', 'py_addr_city', 'market_value'],
            limit=100,
            param_values={}
        )
    
    # ========================================================================
    # NO INTENT DETECTED
    # ========================================================================
    
    logger.warning(f"[PLANNER] No intent detected for: {message[:100]}")
    return None
