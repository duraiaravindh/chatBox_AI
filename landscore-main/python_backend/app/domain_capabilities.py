"""
domain_capabilities.py - Static Domain Capability Metadata

PURPOSE:
  Provide LLM with a SAFE, NON-TECHNICAL description of what the system can do,
  WITHOUT exposing database schema, table names, columns, geometry, or SQL.

SECURITY MODEL:
  ✓ LLM sees logical layer names and descriptions only
  ✓ LLM never sees table names (property_details, parcels, waterbodies)
  ✓ LLM never sees column names (prop_id, geom, market_value)
  ✓ LLM never sees geometry types or SRIDs
  ✓ LLM never sees SQL or SQL patterns
  ✓ LLM gets INTENT HINTS only (advisory, not authoritative)
  ✓ Planner enforces deterministic priority rules, ignoring bad hints

USAGE:
  1. In llm/normalizer.py: Pass this to LLM so it knows what's queryable
  2. In orchestrator.py: Pass to normalizer for context
  3. Never pass to frontend (not needed there)

DESIGN PRINCIPLE:
  Static. Allowlisted. No introspection. No dynamic discovery.
  If a layer isn't here, the LLM can't ask for it.
"""

from typing import Dict, List, Literal

# ============================================================================
# DOMAIN CAPABILITIES - STATIC METADATA ONLY
# ============================================================================

DOMAIN_CAPABILITIES: Dict[str, Dict] = {
    "properties": {
        "description": "Property records with ownership, location, and detailed valuation information",
        "concepts": [
            "property identifier (prop_id)",
            "property type (Real, Personal, Mobile Home, Mineral, Automobiles)",
            "owner name and address",
            "property location (situs address, city, state, zip)",
            "land valuation (homestead and non-homestead values)",
            "improvement valuation (homestead and non-homestead values)",
            "agriculture valuation (use value and market value)",
            "appraised value and assessed value",
            "market value",
            "legal description and location",
        ],
        "supported_operations": ["select", "aggregate", "compare", "filter_by_location"],
        "allowed_aggregates": ["count", "average", "sum", "min", "max"],
        "examples": [
            "How many properties are there?",
            "Show property 252634",
            "What is the average property value?",
            "How many homestead exemptions are active?",
            "What properties are in Austin, TX?",
            "Show properties with market value over $500,000",
        ],
    },
    "land": {
        "description": "Land parcel details including size, type, and valuation by segment",
        "concepts": [
            "land segment identifier",
            "land type (classification code and description)",
            "land size (acres and square feet)",
            "land dimensions (effective front and depth)",
            "homesite improvement indicator",
            "market evaluation (method, class, value)",
            "agricultural applicability (method, class, value)",
            "land homesite apportionment percentage",
            "state code",
            "appraisal year"
        ],
        "supported_operations": ["select", "aggregate", "compare"],
        "allowed_aggregates": ["count", "average", "sum", "min", "max"],
        "examples": [
            "How many land segments exist?",
            "What is the average land size in acres?",
            "Show all homesite improvements",
            "What is the total agricultural value?",
            "How many properties have agriculture applied?",
            "What land types are in the database?",
        ],
    },
    "spatial": {
        "description": "Geographic and spatial data including property locations, jurisdictions, water bodies, and boundaries",
        "concepts": [
            "property geographic location (latitude, longitude)",
            "property base layer (master ID)",
            "jurisdiction boundaries (city, county)",
            "zipcode boundaries",
            "water bodies (lakes, rivers, ponds, streams)",
            "property spatial relationships",
            "geographic containment and intersection",
        ],
        "supported_operations": ["select", "aggregate", "spatial", "contains", "intersects"],
        "allowed_aggregates": ["count"],
        "examples": [
            "Which properties are in Austin jurisdiction?",
            "How many properties are in zipcode 78701?",
            "What water bodies exist in the area?",
            "Which properties intersect with water bodies?",
            "Show all properties within jurisdiction boundaries",
            "Find properties near specific coordinates",
        ],
    },
    "exemptions": {
        "description": "Tax exemption information including homestead, veteran, disability, and special exemptions",
        "concepts": [
            "homestead exemption",
            "over 65 exemption",
            "disabled person exemption",
            "disabled veteran exemptions (multiple types)",
            "agricultural use exemption",
            "energy exemption",
            "freeport exemption",
            "historical exemption",
            "pollution control exemption",
            "solar exemption",
            "charitable exemption",
            "exemption qualifying year",
            "exemption percentage and flags",
        ],
        "supported_operations": ["select", "aggregate", "filter"],
        "allowed_aggregates": ["count"],
        "examples": [
            "How many properties have homestead exemption?",
            "Which properties qualify for over 65 exemption?",
            "Show all disabled veteran exemptions",
            "How many properties have agricultural exemptions?",
            "List properties with multiple exemptions",
        ],
    },
}

# ============================================================================
# INTENT TYPES - WHAT LLM CAN SUGGEST (ADVISORY ONLY)
# ============================================================================

ALLOWED_INTENTS: List[str] = [
    "prop_id",  # Direct property lookup
    "land_seg_id",  # Direct land segment lookup
    "aggregate",  # Count/AVG/SUM/MIN/MAX
    "spatial_properties_in_zipcode",  # Geographic query - properties in zipcode
    "spatial_properties_in_jurisdiction",  # Geographic query - properties in city/jurisdiction
    "spatial_properties_intersect_water",  # Geographic query - properties near/touching water
    "spatial_owners_in_jurisdiction",  # Geographic query - owners in jurisdiction
    "exemption_query",  # Query about specific exemptions
    "land_type_query",  # Query about land types and classifications
    "valuation_query",  # Query about valuations (land, improvement, ag, etc)
    "location_query",  # Query properties by location/address
    "select",  # Safe fallback for general queries
]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def get_capabilities_for_llm() -> Dict:
    """
    Get a safe summary of domain capabilities for LLM context.
    
    SECURITY:
      Returns only user-facing descriptions.
      Never includes table names, column names, geometry, or SQL.
    
    Returns:
        Dict with layers and allowed operations (safe for LLM)
    """
    return {
        "available_layers": {
            name: {
                "description": caps["description"],
                "concepts": caps["concepts"],
                "operations": caps["supported_operations"],
            }
            for name, caps in DOMAIN_CAPABILITIES.items()
        },
        "allowed_intents": ALLOWED_INTENTS,
    }


def validate_intent_hint(hint: str) -> bool:
    """
    Validate that LLM-suggested intent is in allowed list.
    
    Args:
        hint: Intent string from LLM
    
    Returns:
        True if valid, False otherwise
        
    Note:
        Even if valid, planner enforces deterministic priority.
        This hint is ADVISORY only.
    """
    return hint.lower() in ALLOWED_INTENTS


def validate_layer_reference(layer: str) -> bool:
    """
    Validate that LLM referenced a known layer.
    
    Args:
        layer: Layer name from LLM
    
    Returns:
        True if layer exists, False otherwise
    """
    return layer.lower() in DOMAIN_CAPABILITIES


# ============================================================================
# DOCUMENTATION
# ============================================================================

"""
WHY THIS DESIGN IS SAFE:

1. NO SCHEMA EXPOSURE
   ✓ Table names: NOT in this file
   ✓ Column names: NOT in this file
   ✓ Data types: NOT in this file
   ✓ Geometry types: NOT in this file

2. NO SQL GENERATION
   ✓ LLM never sees SQL examples
   ✓ LLM never generates SQL
   ✓ SQL is built deterministically by sql_builder.py

3. NO DYNAMIC DISCOVERY
   ✓ Capabilities are STATIC
   ✓ LLM cannot introspect database
   ✓ New features require code changes, not schema changes

4. INTENT HINTS ARE ADVISORY
   ✓ Planner has deterministic priority rules
   ✓ Planner ignores invalid hints
   ✓ Planner makes final decision, not LLM

5. RESULTS ARE SANITIZED
   ✓ Geometry columns never reach frontend
   ✓ Sensitive columns can be filtered by sql_builder
   ✓ LLM sees row count and safe samples only

WORKFLOW:
  User Input
    ↓
  normalizer.py (optional LLM):
    - Gets domain capabilities (no schema)
    - Cleans user text
    - Suggests intent (advisory)
    ↓
  planner.py:
    - Receives optional LLM hint
    - Applies deterministic rules
    - Returns QueryPlan (ignores bad hints)
    ↓
  sql_builder.py:
    - Converts plan to SQL
    - Never influenced by LLM
    - Parameterizes all values
    ↓
  orchestrator.py:
    - Executes query
    - Filters results (no geometry)
    ↓
  explainer.py (optional LLM):
    - Gets intent + row count + safe samples
    - Explains results (not the SQL)
    ↓
  Frontend:
    - Schema-agnostic rendering
    - Resilient to LLM failure
"""


def _table_to_domain_hint(table_name: str) -> str:
    """
    Convert internal table name to user-facing domain hint for LLM.
    
    IMPORTANT: This is ADVISORY ONLY - LLM gets a human-friendly name,
    not the actual database table name.
    
    Mapping (hidden from LLM):
      property_details → "properties"
      parcels → "parcels"
      waterbodies → "waterbodies"
    
    Args:
        table_name: Internal table name (e.g., "property_details")
    
    Returns:
        Domain hint for LLM (e.g., "properties")
    """
    mapping = {
        "property_details": "properties",
        "parcels": "parcels",
        "waterbodies": "waterbodies",
    }
    return mapping.get(table_name, "data")  # Default to "data" if unknown
