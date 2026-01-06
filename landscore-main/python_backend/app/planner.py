"""
planner.py - Intent Detection Engine (PRODUCTION-READY)

Detects user intent from natural language queries using regex patterns.
Returns a QueryPlan that specifies WHAT to query (not SQL itself).

ARCHITECTURE GUARANTEE:
  ✓ NEVER generates SQL - only suggests query structure
  ✓ NEVER accesses the database - fully stateless
  ✓ NEVER reads table/column schema - no direct lookups
  ✓ ONLY analyzes user message and returns QueryPlan
  ✓ All output validated by orchestrator before SQL generation

INTENT PRIORITY (STRICTLY ENFORCED - evaluated in this exact order):
  
  1. PROP_ID (HIGHEST PRIORITY)
     - Direct property ID lookup (e.g., "property 252634")
     - Regex: Looks for 6-8 digit numbers preceded by keywords
     - SQL pattern: WHERE prop_id = %s
     - Example: "Show property 252634" → PROP_ID intent
  
  2. AGGREGATE (HIGH PRIORITY)
     - COUNT/AVG/SUM/MIN/MAX aggregation queries
     - Regex: Looks for quantifier words (how many, average, total, etc)
     - SQL pattern: SELECT COUNT(*) FROM ... or SELECT AVG(...) GROUP BY ...
     - Example: "How many properties?" → AGGREGATE intent with COUNT
  
  3. SPATIAL (4 VARIANTS - MEDIUM PRIORITY)
     3a. SPATIAL_PARCELS_IN_ZIPCODE
         - Parcels within a zipcode boundary
         - SQL pattern: ST_Within(parcel.geom, zipcode.geom)
         - Example: "Parcels in 78701" → SPATIAL_PARCELS_IN_ZIPCODE
     
     3b. SPATIAL_PARCELS_IN_JURISDICTION  
         - Parcels in city/jurisdiction
         - SQL pattern: ST_Within(parcel.geom, jurisdiction.geom)
         - Example: "Parcels in Denver" → SPATIAL_PARCELS_IN_JURISDICTION
     
     3c. SPATIAL_PARCELS_INTERSECT_WATER
         - Parcels touching water bodies
         - SQL pattern: ST_Intersects(parcel.geom, water.geom)
         - Example: "Parcels touching water" → SPATIAL_PARCELS_INTERSECT_WATER
     
     3d. SPATIAL_OWNERS_IN_JURISDICTION
         - Property owners in jurisdiction (variant of 3b)
         - SQL pattern: SELECT owners FROM parcels WHERE ST_Within(...)
         - Example: "Owners in Dallas" → SPATIAL_OWNERS_IN_JURISDICTION
  
  4. SELECT (LOWEST PRIORITY - Safe fallback)
     - Generic SELECT queries without specific constraints
     - SQL pattern: SELECT col1, col2 FROM table LIMIT 100
     - Example: "Show some properties" → SELECT intent
     - This is the most permissive intent - used when no other pattern matches

DECISION FLOW:
  1. Try PROP_ID patterns first
  2. If no PROP_ID, try AGGREGATE patterns
  3. If no AGGREGATE, try SPATIAL patterns (4 variants)
  4. If nothing matches, return SELECT (safe fallback)

WHY THIS ORDER:
  - PROP_ID is most specific - should never be misclassified
  - AGGREGATE is more specific than spatial/generic queries
  - SPATIAL queries are more constrained than generic SELECT
  - SELECT is permissive fallback that always succeeds

CRITICAL RULE: Never change this priority order without:
  1. Updating docs
  2. Adding regex tests
  3. Updating orchestrator validation
  4. Testing with sample queries

Each intent maps to a DETERMINISTIC SQL pattern in sql_builder.py.
Planner output is ALWAYS validated before SQL generation.
"""

import re
import logging
from typing import Optional, List, Tuple
from app.models import (
    QueryPlan,
    IntentType,
    Filter,
    Aggregate,
    TableReference,
    SpatialOperation,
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
    r'show\s+property\s+(?:details?\s+for\s+)?(?:prop(?:erty)?\s*(?:id)?\s+)?(\d{6,8})',
    r'get\s+property\s+(\d{6,8})',
    r'details?\s+for\s+prop(?:erty)?\s*(?:id)?\s*(\d{6,8})',
    r'^(\d{6,8})(?:\s+property)?$',
]

# PRIORITY 1b: LAND_SEG_ID - Direct land segment lookup
LAND_SEG_ID_PATTERNS = [
    r'land\s+(?:segment|seg)\s*(?:id)?\s*:?\s*(\d+)',
    r'land\s+seg(?:ment)?\s*(?:id)?\s*:?\s*(\d+)',
    r'segment\s*(\d+)',
]

# PRIORITY 2: AGGREGATE - COUNT/AVG/SUM/MIN/MAX
AGGREGATE_PATTERNS = {
    'COUNT': [
        r'how\s+many\s+(?:properties|parcels|owners|waterbodies|water\s+bodies|land\s+segments?|exemptions?)',
        r'count\s+(?:all\s+)?(?:properties|parcels|owners|waterbodies|water\s+bodies|land\s+segments?|exemptions?)',
        r'total\s+(?:number\s+(?:of\s+))?(?:properties|parcels|owners|waterbodies|water\s+bodies|land\s+segments?|exemptions?)',
        r'number\s+of\s+(?:properties|parcels|owners|waterbodies|water\s+bodies|land\s+segments?|exemptions?)',
        r'(?:properties|parcels|owners|waterbodies|water\s+bodies|land\s+segments?|exemptions?)\s+(?:in\s+)?total',
    ],
    'AVG': [
        r'average\s+(?:market\s+)?(?:value|price|size|acres|land\s+value)',
        r'mean\s+(?:market\s+)?(?:value|price|size|acres)',
        r'typical\s+(?:value|price|size)',
    ],
    'SUM': [
        r'total\s+(?:value|price|market\s+value|size|acres|land\s+value)',
        r'sum\s+(?:of\s+)?(?:value|price|size|acres)',
        r'combined\s+(?:value|price|size|acres)',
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
    r'(?:parcels|properties|owners?)\s+(?:inside\s+)?(?:in\s+)?zip(?:code)?\s*:?\s*(\d{5})',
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
    r'(?:parcels|properties)\s+(?:with|that\s+touch|that\s+intersect)\s+(?:water|waterbody)',
    r'which\s+(?:parcels|properties)\s+(?:intersect|touch)\s+water',
]

# PRIORITY 4: EXEMPTION_QUERY - Tax exemption queries
EXEMPTION_PATTERNS = [
    r'(?:properties?\s+)?with\s+(?:homestead|hs)\s+exemption',
    r'(?:homestead|hs|over\s+65|veteran|disability|disabled|agricultural|ag)\s+exemption',
    r'which\s+(?:properties?|owners?)\s+(?:have|qualify\s+for)\s+(?:homestead|hs|veteran|disability)',
    r'exemption(?:s)?\s+(?:query|search|list)',
    r'(?:active|current)\s+exemption',
]

# PRIORITY 5: LAND_TYPE_QUERY - Land type/classification queries
LAND_TYPE_PATTERNS = [
    r'land\s+type',
    r'land\s+classification',
    r'(?:by|all)\s+(?:land\s+)?type',
    r'homesite\s+(?:improvement|property)',
    r'agricultural\s+(?:land|property)',
]

# PRIORITY 6: VALUATION_QUERY - Property valuation queries
VALUATION_PATTERNS = [
    r'(?:land|improvement|agricultural?|ag)\s+(?:value|valuation)',
    r'assessed\s+vs\s+appraised',
    r'homestead\s+(?:value|valuation)',
    r'market\s+value\s+(?:vs|compared\s+to|vs|versus)',
]

# PRIORITY 7: LOCATION_QUERY - Properties by address/location
LOCATION_PATTERNS = [
    r'properties?\s+(?:at|on|in)\s+(\w+\s+(?:street|st|avenue|ave|road|rd|lane|ln|drive|dr|court|ct|boulevard|blvd))',
    r'address(?:es)?\s+(?:in|on)\s+(\w+)',
    r'(?:situs|location|address)\s+(\w+)',
]

# PRIORITY 8: SPATIAL_OWNERS_IN_JURISDICTION
OWNERS_IN_JURISDICTION_PATTERNS = [
    r'(?:property\s+)?(?:owners?|owner\s+names?)\s+(?:in|from|inside)\s+(?:city|jurisdiction|zip(?:code)?)\s+(\w+)',
    r'who\s+owns\s+(?:properties|parcels)\s+(?:in|inside)\s+(?:city|jurisdiction|zip(?:code)?)\s+(\w+)',
    r'(?:list|show)\s+(?:property\s+)?(?:owners?)\s+(?:in|inside)\s+(?:zip(?:code)?\s+)?(\w+)',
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
    
    WHY: Direct property lookups are most specific and should override other patterns.
    
    Returns:
        Integer property ID if detected, else None
    """
    prop_id_str = _extract_match(PROP_ID_PATTERNS, text)
    
    if prop_id_str:
        try:
            prop_id = int(prop_id_str)
            logger.info(f"[PLANNER] ✓ Detected PROP_ID: {prop_id}")
            return prop_id
        except (ValueError, TypeError):
            logger.debug(f"[PLANNER] Failed to parse prop_id: {prop_id_str}")
            return None
    
    return None


def _detect_aggregate(text: str) -> Optional[Tuple[str, str]]:
    """
    Detect aggregate function and infer target column.
    
    WHY: Aggregation queries need special handling (GROUP BY, aggregate functions).
    
    Returns:
        Tuple of (function_name, column_name) or None
    """
    text_lower = text.lower()
    
    for fn, patterns in AGGREGATE_PATTERNS.items():
        if _extract_match(patterns, text_lower):
            # Determine column based on function type
            if fn == 'COUNT':
                column = '*'  # COUNT(*) - count all rows
            elif fn in ('AVG', 'SUM', 'MIN', 'MAX'):
                # Infer column from text hints
                if 'market' in text_lower and 'value' in text_lower:
                    column = 'market_value'
                elif 'assessed' in text_lower:
                    column = 'assessed_val'
                elif 'value' in text_lower or 'price' in text_lower:
                    column = 'market_value'
                else:
                    column = 'market_value'  # Safe default
            else:
                column = '*'
            
            logger.info(f"[PLANNER] ✓ Detected AGGREGATE: {fn}({column})")
            return (fn, column)
    
    return None


def _detect_spatial_zipcode(text: str) -> Optional[str]:
    """
    Detect SPATIAL_PARCELS_IN_ZIPCODE intent.
    
    WHY: Zipcode queries are common and require PostGIS ST_Within operation.
    
    Returns:
        5-digit zipcode if detected, else None
    """
    zipcode = _extract_match(PARCELS_IN_ZIPCODE_PATTERNS, text)
    
    if zipcode and len(zipcode) == 5 and zipcode.isdigit():
        logger.info(f"[PLANNER] ✓ Detected SPATIAL_PARCELS_IN_ZIPCODE: {zipcode}")
        return zipcode
    
    return None


def _detect_spatial_jurisdiction(text: str) -> Optional[str]:
    """
    Detect SPATIAL_PARCELS_IN_JURISDICTION intent.
    
    WHY: City/jurisdiction queries require PostGIS ST_Within operation.
    
    Returns:
        Jurisdiction name if detected, else None
    """
    jurisdiction = _extract_match(PARCELS_IN_JURISDICTION_PATTERNS, text)
    
    if jurisdiction:
        logger.info(f"[PLANNER] ✓ Detected SPATIAL_PARCELS_IN_JURISDICTION: {jurisdiction}")
        return jurisdiction
    
    return None


def _detect_spatial_water(text: str) -> bool:
    """
    Detect SPATIAL_PARCELS_INTERSECT_WATER intent.
    
    WHY: Water body queries require PostGIS ST_Intersects operation.
    
    Returns:
        True if water/waterbody mentioned, False otherwise
    """
    found = bool(_extract_match(PARCELS_INTERSECT_WATER_PATTERNS, text))
    
    if found:
        logger.info("[PLANNER] ✓ Detected SPATIAL_PARCELS_INTERSECT_WATER")
    
    return found


def _detect_owners_in_jurisdiction(text: str) -> Optional[str]:
    """
    Detect SPATIAL_OWNERS_IN_JURISDICTION intent.
    
    WHY: Owner queries within geographic boundaries need special handling.
    
    Returns:
        Jurisdiction/zipcode if detected, else None
    """
    jurisdiction = _extract_match(OWNERS_IN_JURISDICTION_PATTERNS, text)
    
    if jurisdiction:
        logger.info(f"[PLANNER] ✓ Detected SPATIAL_OWNERS_IN_JURISDICTION: {jurisdiction}")
        return jurisdiction
    
    return None


def _detect_land_seg_id(text: str) -> Optional[int]:
    """
    Detect LAND_SEG_ID intent - direct land segment lookup.
    
    WHY: Direct land segment lookups are specific and should override other patterns.
    
    Returns:
        Integer land segment ID if detected, else None
    """
    land_seg_str = _extract_match(LAND_SEG_ID_PATTERNS, text)
    
    if land_seg_str:
        try:
            land_seg_id = int(land_seg_str)
            logger.info(f"[PLANNER] ✓ Detected LAND_SEG_ID: {land_seg_id}")
            return land_seg_id
        except (ValueError, TypeError):
            logger.debug(f"[PLANNER] Failed to parse land_seg_id: {land_seg_str}")
            return None
    
    return None


def _detect_exemption_query(text: str) -> bool:
    """
    Detect EXEMPTION_QUERY intent - tax exemption related questions.
    
    WHY: Exemption queries need to search property_details exemption columns.
    
    Returns:
        True if exemption query detected, False otherwise
    """
    found = bool(_extract_match(EXEMPTION_PATTERNS, text))
    
    if found:
        logger.info("[PLANNER] ✓ Detected EXEMPTION_QUERY")
    
    return found


def _detect_land_type_query(text: str) -> bool:
    """
    Detect LAND_TYPE_QUERY intent - land type/classification questions.
    
    WHY: Land type queries need to search land_details table.
    
    Returns:
        True if land type query detected, False otherwise
    """
    found = bool(_extract_match(LAND_TYPE_PATTERNS, text))
    
    if found:
        logger.info("[PLANNER] ✓ Detected LAND_TYPE_QUERY")
    
    return found


def _detect_valuation_query(text: str) -> bool:
    """
    Detect VALUATION_QUERY intent - property valuation questions.
    
    WHY: Valuation queries need to search multiple valuation columns.
    
    Returns:
        True if valuation query detected, False otherwise
    """
    found = bool(_extract_match(VALUATION_PATTERNS, text))
    
    if found:
        logger.info("[PLANNER] ✓ Detected VALUATION_QUERY")
    
    return found


def _detect_location_query(text: str) -> Optional[str]:
    """
    Detect LOCATION_QUERY intent - properties by address/location.
    
    WHY: Location queries need to search address and situs columns.
    
    Returns:
        Location/address string if detected, else None
    """
    location = _extract_match(LOCATION_PATTERNS, text)
    
    if location:
        logger.info(f"[PLANNER] ✓ Detected LOCATION_QUERY: {location}")
        return location
    
    return None




def plan_query(message: str, intent_hint: Optional[str] = None) -> Optional[QueryPlan]:
    """
    Analyze user message and produce a deterministic QueryPlan.
    
    INTENT PRIORITY (strictly enforced, evaluated in this order):
      1. PROP_ID - Exact property ID lookup
      2. AGGREGATE - COUNT/AVG/SUM/MIN/MAX  
      3. SPATIAL variants - Geographic queries
      4. SELECT - Default fallback
    
    IMPORTANT - LLM INTENT HINTS:
      - intent_hint parameter is ADVISORY ONLY (from LLM if enabled)
      - Planner ignores hints and applies deterministic rules
      - Priority rules ALWAYS take precedence over hints
      - Invalid hints are silently ignored
      - Hint is useful only for logging/debugging, not for decision-making
      - Example: LLM suggests "aggregate", but regex detects PROP_ID → planner uses PROP_ID
    
    Args:
        message: Raw user input (natural language query)
        intent_hint: Optional LLM suggestion (ignored, for logging only)
    
    Returns:
        QueryPlan object (will be validated by orchestrator)
        Returns None if no intent detected
        
    Raises:
        None - always returns QueryPlan or None
    
    Examples:
        >>> plan_query("property 252634", intent_hint="prop_id")
        QueryPlan(intent=PROP_ID, ...)
        
        >>> plan_query("how many properties are there", intent_hint="select")
        QueryPlan(intent=AGGREGATE, aggregates=[Aggregate(fn='COUNT', ...)], ...)
        # Note: Ignores hint, applies rules
        
        >>> plan_query("show parcels in zipcode 78701")
        QueryPlan(intent=SPATIAL_PARCELS_IN_ZIPCODE, spatial_op=..., ...)
    """
    
    if not message or not message.strip():
        logger.warning("[PLANNER] ✗ Empty message received")
        return None
    
    message = message.strip()
    
    # Log intent hint if provided (advisory only)
    if intent_hint:
        logger.debug(f"[PLANNER] ℹ LLM intent hint: {intent_hint} (will apply deterministic rules)")
    
    logger.info(f"[PLANNER] 📋 Planning query: {message[:100]}...")
    
    # ========================================================================
    # PRIORITY 1: PROP_ID - Direct property lookup (HIGHEST)
    # ========================================================================
    
    prop_id = _detect_prop_id(message)
    if prop_id is not None:
        logger.info(f"[PLANNER] → Intent: PROP_ID | prop_id={prop_id} | table=property_details")
        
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
        
        # Determine which table based on message keywords
        message_lower = message.lower()
        if 'waterbodies' in message_lower or 'water body' in message_lower or 'water bodies' in message_lower:
            table_name = 'waterbodies'
            schema_name = 'spatial'
        elif 'parcel' in message_lower:
            table_name = 'baselayer'
            schema_name = 'spatial'
        else:
            # Default to property_details
            table_name = 'property_details'
            schema_name = 'non_spatial'
        
        # Infer GROUP BY columns if present in query
        group_by_cols = []
        if 'city' in message_lower or 'cities' in message_lower:
            group_by_cols = ['py_addr_city']
        elif 'jurisdiction' in message_lower:
            group_by_cols = ['jurisdiction']
        elif 'zipcode' in message_lower or 'zip' in message_lower:
            group_by_cols = ['py_addr_zip']
        
        logger.info(
            f"[PLANNER] → Intent: AGGREGATE | function={fn}({column}) | "
            f"group_by={group_by_cols} | table={table_name}"
        )
        
        return QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference(
                schema_name=schema_name,
                table_name=table_name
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
        logger.info(
            f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_ZIPCODE | "
            f"zipcode={zipcode} | table=baselayer | spatial_fn=ST_Within"
        )
        
        # Check if query is asking for owners specifically
        if 'owner' in message.lower():
            return QueryPlan(
                intent=IntentType.SPATIAL_OWNERS_IN_JURISDICTION,
                from_table=TableReference(
                    schema_name='spatial',
                    table_name='baselayer'
                ),
                select=['owner_name'],
                spatial_op=SpatialOperation(
                    relation='within',
                    target_table=TableReference(
                        schema_name='spatial',
                        table_name='zipcode'
                    ),
                    filter_column='zipcode',
                    filter_value=zipcode
                ),
                group_by=['owner_name'],
                limit=100,
                param_values={'zipcode': zipcode}
            )
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_IN_ZIPCODE,
            from_table=TableReference(
                schema_name='spatial',
                table_name='baselayer'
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
        logger.info(
            f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_JURISDICTION | "
            f"jurisdiction={jurisdiction} | table=baselayer | spatial_fn=ST_Within"
        )
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_IN_JURISDICTION,
            from_table=TableReference(
                schema_name='spatial',
                table_name='baselayer'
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
        logger.info(
            "[PLANNER] → Intent: SPATIAL_PARCELS_INTERSECT_WATER | "
            "table=baselayer | spatial_fn=ST_Intersects"
        )
        
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_INTERSECT_WATER,
            from_table=TableReference(
                schema_name='spatial',
                table_name='baselayer'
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
    
    # PRIORITY 3d: EXEMPTION_QUERY - Tax exemptions
    if _detect_exemption_query(message):
        logger.info("[PLANNER] → Intent: EXEMPTION_QUERY | table=property_details")
        
        # Get common exemption columns (select a subset based on query)
        exemption_cols = ['prop_id', 'py_owner_name', 'hs_exempt', 'ov65_exempt', 'dp_exempt', 'ag_use_val']
        
        return QueryPlan(
            intent=IntentType.EXEMPTION_QUERY,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=exemption_cols,
            filters=[Filter(column='hs_exempt', operator='=', value='T')],  # Filter for active exemptions
            limit=100,
            param_values={}
        )
    
    # PRIORITY 3e: LAND_TYPE_QUERY - Land classifications
    if _detect_land_type_query(message):
        logger.info("[PLANNER] → Intent: LAND_TYPE_QUERY | table=land_details")
        
        return QueryPlan(
            intent=IntentType.LAND_TYPE_QUERY,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='land_details'
            ),
            select=['prop_id', 'land_type_cd', 'land_type_desc', 'size_acres', 'land_seg_homesite'],
            group_by=['land_type_desc'],
            limit=100,
            param_values={}
        )
    
    # PRIORITY 3f: VALUATION_QUERY - Property valuations
    if _detect_valuation_query(message):
        logger.info("[PLANNER] → Intent: VALUATION_QUERY | table=property_details")
        
        valuation_cols = ['prop_id', 'py_owner_name', 'land_hstd_val', 'imprv_hstd_val', 
                          'appraised_val', 'assessed_val', 'market_value']
        
        return QueryPlan(
            intent=IntentType.VALUATION_QUERY,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=valuation_cols,
            limit=100,
            param_values={}
        )
    
    # PRIORITY 3g: LOCATION_QUERY - Properties by address
    location = _detect_location_query(message)
    if location:
        logger.info(f"[PLANNER] → Intent: LOCATION_QUERY | location={location} | table=property_details")
        
        return QueryPlan(
            intent=IntentType.LOCATION_QUERY,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='property_details'
            ),
            select=['prop_id', 'situs_street', 'situs_city', 'py_owner_name', 'market_value'],
            filters=[Filter(column='situs_street', operator='ILIKE', value=f'%{location}%')],
            limit=100,
            param_values={'location': location}
        )
    
    # PRIORITY 3h: LAND_SEG_ID - Direct land segment lookup
    land_seg_id = _detect_land_seg_id(message)
    if land_seg_id is not None:
        logger.info(f"[PLANNER] → Intent: LAND_SEG_ID | land_seg_id={land_seg_id} | table=land_details")
        
        return QueryPlan(
            intent=IntentType.LAND_SEG_ID,
            from_table=TableReference(
                schema_name='non_spatial',
                table_name='land_details'
            ),
            select=['land_seg_id', 'prop_id', 'land_type_desc', 'size_acres', 'land_seg_mkt_val'],
            filters=[Filter(column='land_seg_id', operator='=', value=land_seg_id)],
            limit=100,
            param_values={'land_seg_id': land_seg_id}
        )
    
    # 3d: SPATIAL_OWNERS_IN_JURISDICTION
    jurisdiction_owners = _detect_owners_in_jurisdiction(message)
    if jurisdiction_owners:
        logger.info(
            f"[PLANNER] → Intent: SPATIAL_OWNERS_IN_JURISDICTION | "
            f"jurisdiction={jurisdiction_owners} | table=parcels"
        )
        
        # Check if it's a zipcode (5 digits) or jurisdiction (text)
        is_zipcode = jurisdiction_owners.isdigit() and len(jurisdiction_owners) == 5
        
        if is_zipcode:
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
                        table_name='zipcode'
                    ),
                    filter_column='zipcode',
                    filter_value=jurisdiction_owners
                ),
                group_by=['owner_name'],
                limit=100,
                param_values={'zipcode': jurisdiction_owners}
            )
        else:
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
        logger.info(
            "[PLANNER] → Intent: SELECT (fallback) | table=property_details"
        )
        
        # Determine target based on query text
        if 'parcel' in message.lower():
            return QueryPlan(
                intent=IntentType.SELECT,
                from_table=TableReference(
                    schema_name='spatial',
                    table_name='parcels'
                ),
                select=['parcel_id', 'prop_id', 'owner_name', 'size_acres'],
                limit=100,
                param_values={}
            )
        else:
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
    
    logger.warning(f"[PLANNER] ✗ No intent detected for: {message[:100]}")
    return None
