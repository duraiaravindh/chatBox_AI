"""
pattern_registry.py - Pattern-Based Intent Detection Registry

Replaces the procedural if-ladder in planner.py with a declarative,
extensible registry system.

ARCHITECTURE:
  - PatternRule: Describes a single intent detection rule
  - PATTERN_REGISTRY: Sorted list of all rules by priority
  - plan_query_with_registry(): New entry point using registry
  
WHY:
  - Easy to add new intents (register, don't modify existing code)
  - Rules are self-contained and independently testable
  - Priority is explicit and sortable
  - Validation per rule, not scattered
  - Metrics per rule for debugging

USAGE:
  from app.pattern_registry import plan_query_with_registry, PATTERN_REGISTRY
  
  plan, metrics = plan_query_with_registry(user_text)
  # Can inspect metrics to understand why intent was chosen
"""

import re
import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Any
from enum import Enum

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
# PATTERN RULE DEFINITION
# ============================================================================

@dataclass
class PatternRule:
    """
    Describes a single pattern-based intent detection rule.
    
    Attributes:
        intent: Target intent type
        priority: Lower = checked first (10 = highest priority)
        name: Human-readable name for debugging
        patterns: List of regex patterns to match
        extractor: Function to extract parameters from regex match
        validator: Function to validate extracted parameters
    """
    intent: IntentType
    priority: int
    name: str
    patterns: List[str]
    extractor: Callable[[re.Match], Dict[str, Any]]
    validator: Callable[[Dict[str, Any]], bool]


@dataclass
class PlannerMetrics:
    """Metrics about planner execution for monitoring and debugging"""
    text_length: int
    patterns_checked: int
    patterns_matched: int
    intent: IntentType
    match_confidence: float  # 0.0 = fallback, 1.0 = confident
    execution_time_ms: float
    matched_pattern: Optional[str] = None
    rule_name: Optional[str] = None


# ============================================================================
# PATTERN EXTRACTION & VALIDATION FUNCTIONS
# ============================================================================

def extract_prop_id(match: re.Match) -> Dict[str, Any]:
    """Extract property ID from regex match"""
    return {"prop_id": int(match.group(1))}


def validate_prop_id(params: Dict[str, Any]) -> bool:
    """Validate property ID is in reasonable range"""
    prop_id = params.get("prop_id")
    return isinstance(prop_id, int) and 100000 <= prop_id <= 999999


def extract_land_seg_id(match: re.Match) -> Dict[str, Any]:
    """Extract land segment ID"""
    return {"land_seg_id": int(match.group(1))}


def validate_land_seg_id(params: Dict[str, Any]) -> bool:
    """Validate land segment ID"""
    seg_id = params.get("land_seg_id")
    return isinstance(seg_id, int) and seg_id > 0


def extract_aggregate(match: re.Match, fn_type: str) -> Dict[str, Any]:
    """Extract aggregate function type"""
    return {"fn": fn_type}


def validate_aggregate(params: Dict[str, Any]) -> bool:
    """Validate aggregate function"""
    fn = params.get("fn")
    return fn in ["COUNT", "AVG", "SUM", "MIN", "MAX"]


def extract_zipcode(match: re.Match) -> Dict[str, Any]:
    """Extract zipcode from spatial query"""
    return {"zipcode": match.group(1)}


def validate_zipcode(params: Dict[str, Any]) -> bool:
    """Validate zipcode is 5 digits"""
    zipcode = params.get("zipcode")
    return isinstance(zipcode, str) and len(zipcode) == 5 and zipcode.isdigit()


def extract_jurisdiction(match: re.Match) -> Dict[str, Any]:
    """Extract jurisdiction name"""
    return {"jurisdiction": match.group(1).strip()}


def validate_jurisdiction(params: Dict[str, Any]) -> bool:
    """Validate jurisdiction is not empty"""
    jurisdiction = params.get("jurisdiction")
    return isinstance(jurisdiction, str) and len(jurisdiction) > 0 and len(jurisdiction) < 100


def extract_none(match: re.Match) -> Dict[str, Any]:
    """No parameters to extract"""
    return {}


def validate_always_true(params: Dict[str, Any]) -> bool:
    """Always valid (for patterns with no parameters)"""
    return True


# ============================================================================
# PATTERN REGISTRY - ALL RULES IN PRIORITY ORDER
# ============================================================================

PATTERN_REGISTRY: List[PatternRule] = [
    # PRIORITY 1: PROP_ID (Most specific, highest priority)
    PatternRule(
        intent=IntentType.PROP_ID,
        priority=100,
        name="PROP_ID - Direct property lookup",
        patterns=[
            r'property\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
            r'prop(?:erty)?\s*(?:id|#|number)?\s*:?\s*(\d{6,8})',
            r'find\s+property\s*(?:id)?\s+(\d{6,8})',
            r'show\s+property\s+(?:details?\s+for\s+)?(\d{6,8})',
            r'^(\d{6,8})(?:\s+property)?$',
        ],
        extractor=extract_prop_id,
        validator=validate_prop_id,
    ),
    
    # PRIORITY 2: LAND_SEG_ID
    PatternRule(
        intent=IntentType.LAND_SEG_ID,
        priority=95,
        name="LAND_SEG_ID - Land segment lookup",
        patterns=[
            r'land\s+(?:segment|seg)\s*(?:id)?\s*:?\s*(\d+)',
            r'segment\s*(\d+)',
        ],
        extractor=extract_land_seg_id,
        validator=validate_land_seg_id,
    ),
    
    # PRIORITY 3-7: AGGREGATE (COUNT, AVG, SUM, MIN, MAX)
    PatternRule(
        intent=IntentType.AGGREGATE,
        priority=90,
        name="AGGREGATE:COUNT - Count items",
        patterns=[
            r'how\s+many\s+(?:properties|parcels|owners|land\s+segments)',
            r'count\s+(?:all\s+)?(?:properties|parcels|owners)',
            r'total\s+(?:number\s+of\s+)?(?:properties|parcels|owners)',
        ],
        extractor=lambda m: extract_aggregate(m, "COUNT"),
        validator=validate_aggregate,
    ),
    
    PatternRule(
        intent=IntentType.AGGREGATE,
        priority=89,
        name="AGGREGATE:AVG - Average value",
        patterns=[
            r'average\s+(?:market\s+)?(?:value|price)',
            r'mean\s+(?:value|price)',
        ],
        extractor=lambda m: extract_aggregate(m, "AVG"),
        validator=validate_aggregate,
    ),
    
    PatternRule(
        intent=IntentType.AGGREGATE,
        priority=88,
        name="AGGREGATE:SUM - Total sum",
        patterns=[
            r'total\s+(?:value|price|market\s+value)',
            r'combined\s+(?:value|price)',
        ],
        extractor=lambda m: extract_aggregate(m, "SUM"),
        validator=validate_aggregate,
    ),
    
    # PRIORITY 8-11: SPATIAL QUERIES
    PatternRule(
        intent=IntentType.SPATIAL_PARCELS_IN_ZIPCODE,
        priority=80,
        name="SPATIAL:ZIPCODE - Parcels in zipcode",
        patterns=[
            r'(?:parcels|properties)\s+(?:in|inside)\s+zip(?:code)?\s*:?\s*(\d{5})',
            r'zip(?:code)?\s*:?\s*(\d{5})',
        ],
        extractor=extract_zipcode,
        validator=validate_zipcode,
    ),
    
    PatternRule(
        intent=IntentType.SPATIAL_PARCELS_IN_JURISDICTION,
        priority=79,
        name="SPATIAL:JURISDICTION - Parcels in city",
        patterns=[
            r'(?:parcels|properties)\s+(?:in|inside)\s+(?:city|jurisdiction|municipality)\s+(\w+)',
            r'(?:in|inside)\s+(?:the\s+)?(?:city|jurisdiction)\s+(?:of\s+)?(\w+)',
        ],
        extractor=extract_jurisdiction,
        validator=validate_jurisdiction,
    ),
    
    PatternRule(
        intent=IntentType.SPATIAL_PARCELS_INTERSECT_WATER,
        priority=78,
        name="SPATIAL:WATER - Parcels touching water",
        patterns=[
            r'(?:parcels|properties)\s+(?:intersect|touching|near)\s+(?:water|waterbody)',
            r'which\s+(?:parcels|properties)\s+(?:intersect|touch)\s+water',
        ],
        extractor=extract_none,
        validator=validate_always_true,
    ),
    
    # PRIORITY 12: SELECT (Lowest priority - Safe fallback)
    PatternRule(
        intent=IntentType.SELECT,
        priority=1,
        name="SELECT - Safe fallback",
        patterns=[r'.*'],  # Matches everything
        extractor=extract_none,
        validator=validate_always_true,
    ),
]


# ============================================================================
# MAIN REGISTRY-BASED PLANNER FUNCTION
# ============================================================================

def plan_query_with_registry(text: str) -> tuple[Optional[QueryPlan], PlannerMetrics]:
    """
    Use registry-based pattern matching to detect intent.
    
    Returns:
        (QueryPlan, PlannerMetrics) - Plan and execution metrics
    
    Example:
        plan, metrics = plan_query_with_registry("property 252634")
        print(f"Intent: {plan.intent.value}")
        print(f"Confidence: {metrics.match_confidence}")
    """
    import time
    timer_start = time.time()
    
    text_lower = text.lower().strip()
    patterns_checked = 0
    patterns_matched = 0
    matched_rule = None
    matched_pattern_str = None
    
    # Sort by priority (lower priority value = checked first)
    for rule in sorted(PATTERN_REGISTRY, key=lambda r: r.priority, reverse=True):
        for pattern_str in rule.patterns:
            patterns_checked += 1
            
            try:
                match = re.search(pattern_str, text_lower)
                if match:
                    patterns_matched += 1
                    
                    # Extract and validate parameters
                    try:
                        params = rule.extractor(match)
                        if rule.validator(params):
                            matched_rule = rule
                            matched_pattern_str = pattern_str
                            break
                    except (ValueError, IndexError):
                        continue
            except re.error as e:
                logger.warning(f"Regex error in pattern '{pattern_str}': {e}")
                continue
        
        if matched_rule:
            break
    
    # Build QueryPlan from matched rule
    if matched_rule:
        query_plan = _build_query_plan_from_rule(matched_rule, text_lower)
        confidence = 1.0 if matched_rule.intent != IntentType.SELECT else 0.0
    else:
        query_plan = QueryPlan(intent=IntentType.SELECT)
        confidence = 0.0
    
    elapsed_ms = (time.time() - timer_start) * 1000
    
    metrics = PlannerMetrics(
        text_length=len(text),
        patterns_checked=patterns_checked,
        patterns_matched=patterns_matched,
        intent=query_plan.intent if query_plan else IntentType.SELECT,
        match_confidence=confidence,
        execution_time_ms=elapsed_ms,
        matched_pattern=matched_pattern_str,
        rule_name=matched_rule.name if matched_rule else None,
    )
    
    return query_plan, metrics


def _build_query_plan_from_rule(rule: PatternRule, text: str) -> QueryPlan:
    """Build appropriate QueryPlan based on matched rule"""
    
    if rule.intent == IntentType.PROP_ID:
        # Extract property ID
        for pattern in rule.patterns:
            if match := re.search(pattern, text):
                prop_id = int(match.group(1))
                return QueryPlan(
                    intent=IntentType.PROP_ID,
                    from_table=TableReference("non_spatial", "property_details"),
                    select=["prop_id", "py_owner_name", "market_value"],
                    filters=[Filter(column="prop_id", operator="=", value=prop_id)],
                )
    
    elif rule.intent == IntentType.LAND_SEG_ID:
        for pattern in rule.patterns:
            if match := re.search(pattern, text):
                seg_id = int(match.group(1))
                return QueryPlan(
                    intent=IntentType.LAND_SEG_ID,
                    from_table=TableReference("non_spatial", "land_segments"),
                    select=["land_seg_id", "land_type", "size_acres"],
                    filters=[Filter(column="land_seg_id", operator="=", value=seg_id)],
                )
    
    elif rule.intent == IntentType.AGGREGATE:
        # Determine which aggregate function
        if any(re.search(p, text) for p in rule.patterns if "COUNT" not in rule.name):
            fn_type = "COUNT"
        elif "AVG" in rule.name:
            fn_type = "AVG"
        elif "SUM" in rule.name:
            fn_type = "SUM"
        else:
            fn_type = "COUNT"
        
        return QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference("non_spatial", "property_details"),
            aggregates=[Aggregate(fn=fn_type, column="*" if fn_type == "COUNT" else "market_value")],
        )
    
    elif rule.intent == IntentType.SPATIAL_PARCELS_IN_ZIPCODE:
        for pattern in rule.patterns:
            if match := re.search(pattern, text):
                zipcode = match.group(1)
                return QueryPlan(
                    intent=IntentType.SPATIAL_PARCELS_IN_ZIPCODE,
                    from_table=TableReference("spatial", "parcels"),
                    select=["parcel_id", "prop_id", "owner_name"],
                    spatial_op=SpatialOperation(
                        relation="within",
                        target_table=TableReference("spatial", "zipcode"),
                        filter_column="zipcode",
                        filter_value=zipcode,
                    ),
                )
    
    elif rule.intent == IntentType.SPATIAL_PARCELS_IN_JURISDICTION:
        for pattern in rule.patterns:
            if match := re.search(pattern, text):
                jurisdiction = match.group(1).strip()
                return QueryPlan(
                    intent=IntentType.SPATIAL_PARCELS_IN_JURISDICTION,
                    from_table=TableReference("spatial", "parcels"),
                    select=["parcel_id", "prop_id", "owner_name"],
                    spatial_op=SpatialOperation(
                        relation="within",
                        target_table=TableReference("spatial", "jurisdiction"),
                        filter_column="jurisdiction_name",
                        filter_value=jurisdiction,
                    ),
                )
    
    elif rule.intent == IntentType.SPATIAL_PARCELS_INTERSECT_WATER:
        return QueryPlan(
            intent=IntentType.SPATIAL_PARCELS_INTERSECT_WATER,
            from_table=TableReference("spatial", "parcels"),
            select=["parcel_id", "prop_id"],
            spatial_op=SpatialOperation(
                relation="intersects",
                target_table=TableReference("spatial", "waterbodies"),
            ),
        )
    
    # Default: SELECT
    return QueryPlan(
        intent=IntentType.SELECT,
        from_table=TableReference("non_spatial", "property_details"),
        select=["prop_id", "py_owner_name", "market_value"],
    )
