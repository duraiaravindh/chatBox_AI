"""
COMPLETE REFACTORING GUIDE & CODE SNAPSHOT

This file contains all refactored code for production-grade backend.
Copy sections into their respective files.

=============================================================================
FILE: python_backend/app/planner.py (CONTINUATION - ADD AFTER IMPORTS)
=============================================================================
"""

# (After imports shown above)

logger = logging.getLogger(__name__)

# ============================================================================
# REGEX PATTERNS (Organized by Priority)
# ============================================================================

# PRIORITY 1: PROP_ID - Direct property lookup
PROP_ID_PATTERNS = [
    r'property\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
    r'prop(?:erty)?\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
    r'find\s+property\s*(?:id)?\s+(\d{6,8})',
    r'lookup\s+property\s*(?:id)?\s+(\d{6,8})',
    r'show\s+property\s+(\d{6,8})',
    r'get\s+property\s+(\d{6,8})',
    r'^(\d{6,8})(?:\s+property)?$',
]

# PRIORITY 2: AGGREGATE - COUNT/AVG/SUM/MIN/MAX
AGGREGATE_PATTERNS = {
    'COUNT': [
        r'how\s+many\s+(?:properties|parcels|owners)',
        r'count\s+(?:all\s+)?(?:properties|parcels|owners)',
        r'total\s+(?:number\s+)?(?:properties|parcels|owners)',
        r'number\s+of\s+(?:properties|parcels|owners)',
        r'(?:properties|parcels|owners)\s+total',
    ],
    'AVG': [
        r'average\s+(?:market\s+)?(?:value|price|price)',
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
    r'(?:parcels|properties)\s+in\s+zip(?:code)?\s*:?\s*(\d{5})',
    r'zip(?:code)?\s*:?\s*(\d{5})',
    r'zipcode\s+(\d{5})',
]

# PRIORITY 3b: SPATIAL_PARCELS_IN_JURISDICTION
PARCELS_IN_JURISDICTION_PATTERNS = [
    r'(?:parcels|properties)\s+in\s+(?:city|jurisdiction)\s+(\w+)',
    r'(?:city|jurisdiction)\s+(\w+)',
    r'(?:city|municipality|town)\s+(\w+)',
]

# PRIORITY 3c: SPATIAL_PARCELS_INTERSECT_WATER
PARCELS_INTERSECT_WATER_PATTERNS = [
    r'(?:parcels|properties)\s+(?:intersect|touching|near)\s+(?:water|waterbody|waterbodies)',
    r'(?:parcels|properties)\s+(?:with|by)\s+(?:water|waterbody)',
    r'(?:water|waterbody|waterbodies)',
]

# PRIORITY 3d: SPATIAL_OWNERS_IN_JURISDICTION
OWNERS_IN_JURISDICTION_PATTERNS = [
    r'(?:owners|owner\s+names?)\s+(?:in|from)\s+(?:city|jurisdiction)\s+(\w+)',
    r'who\s+owns\s+(?:properties|parcels)\s+in\s+(?:city|jurisdiction)\s+(\w+)',
]

# PRIORITY 4: SELECT - Generic fallback
SELECT_PATTERNS = [
    r'(?:show|find|get|list|display|search)\s+',
    r'(?:sample|example|some)\s+(?:properties|parcels)',
    r'(?:properties|parcels|owners)',
]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _extract_match(patterns: List[str], text: str) -> Optional[str]:
    """
    Try patterns against text until one matches.
    
    Returns:
        First match group if pattern has groups, else matched string
    """
    text_lower = text.lower().strip()
    for pattern in patterns:
        match = re.search(pattern, text_lower, re.IGNORECASE)
        if match:
            # Return first group if exists, else full match
            return match.group(1) if match.groups() else match.group(0)
    return None


def _detect_aggregate(text: str) -> Optional[Tuple[str, str]]:
    """
    Detect aggregate function and its target column.
    
    Returns:
        Tuple of (function_name, column_name) or None
    """
    text_lower = text.lower()
    
    for fn, patterns in AGGREGATE_PATTERNS.items():
        if _extract_match(patterns, text_lower):
            # Determine column based on function and text hints
            if fn == 'COUNT':
                column = '*'  # COUNT(*)
            elif fn in ('AVG', 'SUM', 'MIN', 'MAX'):
                # Try to detect which column
                if 'market' in text_lower:
                    column = 'market_value'
                elif 'assessed' in text_lower:
                    column = 'assessed_val'
                elif 'value' in text_lower:
                    column = 'market_value'
                else:
                    column = 'market_value'  # Safe default
            else:
                column = '*'
            
            logger.info(f"[PLANNER] Detected aggregate: {fn}({column})")
            return (fn, column)
    
    return None


def _detect_spatial_zipcode(text: str) -> Optional[str]:
    """Detect PARCELS_IN_ZIPCODE intent."""
    zipcode = _extract_match(PARCELS_IN_ZIPCODE_PATTERNS, text)
    if zipcode and len(zipcode) == 5 and zipcode.isdigit():
        logger.info(f"[PLANNER] Detected spatial_parcels_in_zipcode: {zipcode}")
        return zipcode
    return None


def _detect_spatial_jurisdiction(text: str) -> Optional[str]:
    """Detect PARCELS_IN_JURISDICTION intent."""
    jurisdiction = _extract_match(PARCELS_IN_JURISDICTION_PATTERNS, text)
    if jurisdiction:
        logger.info(f"[PLANNER] Detected spatial_parcels_in_jurisdiction: {jurisdiction}")
        return jurisdiction
    return None


def _detect_spatial_water(text: str) -> bool:
    """Detect PARCELS_INTERSECT_WATER intent."""
    found = bool(_extract_match(PARCELS_INTERSECT_WATER_PATTERNS, text))
    if found:
        logger.info("[PLANNER] Detected spatial_parcels_intersect_water")
    return found


def _detect_owners_in_jurisdiction(text: str) -> Optional[str]:
    """Detect SPATIAL_OWNERS_IN_JURISDICTION intent."""
    jurisdiction = _extract_match(OWNERS_IN_JURISDICTION_PATTERNS, text)
    if jurisdiction:
        logger.info(f"[PLANNER] Detected spatial_owners_in_jurisdiction: {jurisdiction}")
        return jurisdiction
    return None


def _detect_prop_id(text: str) -> Optional[int]:
    """Detect PROP_ID intent - highest priority."""
    prop_id_str = _extract_match(PROP_ID_PATTERNS, text)
    if prop_id_str:
        try:
            prop_id = int(prop_id_str)
            logger.info(f"[PLANNER] Detected prop_id: {prop_id}")
            return prop_id
        except ValueError:
            return None
    return None


# ============================================================================
# MAIN PLANNER FUNCTION
# ============================================================================

def plan_query(message: str) -> Optional[QueryPlan]:
    """
    Analyze user message and produce a QueryPlan.
    
    INTENT PRIORITY (STRICTLY ENFORCED):
      1. PROP_ID - Exact property ID lookup
      2. AGGREGATE - COUNT/AVG/SUM/MIN/MAX
      3. SPATIAL variants - Geographic queries
      4. SELECT - Default fallback
    
    Args:
        message: Raw user input (natural language)
    
    Returns:
        QueryPlan object (validated by orchestrator)
        
    Raises:
        None - returns None if no intent matches
    
    Examples:
        >>> plan_query("property 252634")
        QueryPlan(intent=PROP_ID, ...)
        
        >>> plan_query("how many properties are there")
        QueryPlan(intent=AGGREGATE, ...)
        
        >>> plan_query("show parcels in zipcode 78701")
        QueryPlan(intent=SPATIAL_PARCELS_IN_ZIPCODE, ...)
    """
    
    if not message or not message.strip():
        logger.warning("[PLANNER] Empty message")
        return None
    
    message = message.strip()
    logger.info(f"[PLANNER] Planning query: {message[:80]}")
    
    # ========================================================================
    # PRIORITY 1: PROP_ID - Direct property lookup (HIGHEST)
    # ========================================================================
    
    prop_id = _detect_prop_id(message)
    if prop_id is not None:
        logger.info(f"[PLANNER] → Intent: PROP_ID ({prop_id})")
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
        logger.info(f"[PLANNER] → Intent: AGGREGATE ({fn}({column}))")
        
        # For GROUP BY aggregates, need to infer grouping columns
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
            select=group_by_cols,  # May be empty for simple COUNT
            aggregates=[Aggregate(fn=fn, column=column, alias=fn.lower())],
            group_by=group_by_cols if group_by_cols else [],
            limit=100,
            param_values={}
        )
    
    # ========================================================================
    # PRIORITY 3: SPATIAL Queries (4 variants - MEDIUM)
    # ========================================================================
    
    # 3a: SPATIAL_PARCELS_IN_ZIPCODE
    zipcode = _detect_spatial_zipcode(message)
    if zipcode:
        logger.info(f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_ZIPCODE ({zipcode})")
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
        logger.info(f"[PLANNER] → Intent: SPATIAL_PARCELS_IN_JURISDICTION ({jurisdiction})")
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
        logger.info("[PLANNER] → Intent: SPATIAL_PARCELS_INTERSECT_WATER")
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
        logger.info(f"[PLANNER] → Intent: SPATIAL_OWNERS_IN_JURISDICTION ({jurisdiction_owners})")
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
        logger.info("[PLANNER] → Intent: SELECT (fallback)")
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
    
    # No intent matched
    logger.warning(f"[PLANNER] No intent detected for: {message[:80]}")
    return None
