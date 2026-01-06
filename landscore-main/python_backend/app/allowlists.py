"""
allowlists.py - Security Allowlists

Defines strict allowlists for schemas, tables, columns, joins, and spatial functions.
This is the security layer that prevents SQL injection and unauthorized access.

CRITICAL: All database access MUST validate against these allowlists.
"""

from typing import Dict, Set, List, Tuple

# ============================================================================
# ALLOWED SCHEMAS
# ============================================================================

ALLOWED_SCHEMAS: Set[str] = {
    "spatial",      # Geographic data with PostGIS
    "non_spatial",  # Property and land records
    "public"        # PostgreSQL system tables
}

# ============================================================================
# ALLOWED TABLES (WITH COLUMNS)
# ============================================================================

ALLOWED_TABLES: Dict[str, Dict[str, Set[str]]] = {
    # Spatial schema - geographic data with boundaries and locations
    "spatial": {
        "baselayer": {
            "gid", "prop_id", "lon", "lat", "master_id", "geom"
        },
        "jurisdiction": {
            "gid", "object_id", "jurisdicti", "city_name", "jurisdic_1", "jurisdic_2", "jurisdic_3",
            "shape__are", "shape__len", "geom"
        },
        "waterbodies": {
            "gid", "fid", "waterbodie", "ftype", "fcode", "geom"
        },
        "zipcode": {
            "gid", "object_id", "zipcode", "geom"
        },
        "users": {
            "id", "email", "full_name", "role", "avatar_seed", "created_at", "updated_at"
        }
    },
    
    # Non-spatial schema - property and land records
    "non_spatial": {
        "property_details": {
            # Core identifiers
            "id", "prop_id", "prop_type_cd", "prop_val_yr", "geo_id",
            # Owner information
            "py_owner_id", "py_owner_name", "partial_owner", "udi_group",
            # Owner address
            "py_addr_line1", "py_addr_line2", "py_addr_line3", "py_addr_city", 
            "py_addr_state", "py_addr_country", "py_addr_zip", "py_confidential_flag",
            "py_address_suppress_flag", "py_addr_ml_deliverable",
            # Property location (situs)
            "situs_street_prefx", "situs_street", "situs_street_suffix", "situs_city", "situs_zip",
            "situs_num", "situs_unit",
            # Legal description
            "legal_desc", "legal_acreage", "abs_subdv_cd", "hood_cd", "block", "tract_or_lot",
            # Valuation - Land
            "land_hstd_val", "land_non_hstd_val",
            # Valuation - Improvements
            "imprv_hstd_val", "imprv_non_hstd_val",
            # Valuation - Agriculture
            "ag_use_val", "ag_market",
            # Valuation - Timber
            "timber_use", "timber_market",
            # Valuation - Summary
            "appraised_val", "ten_percent_cap", "assessed_val", "market_value",
            # Exemptions
            "hs_exempt", "ov65_exempt", "ov65s_exempt", "dp_exempt",
            "dv1_exempt", "dv1s_exempt", "dv2_exempt", "dv2s_exempt",
            "dv3_exempt", "dv3s_exempt", "dv4_exempt", "dv4s_exempt",
            "ex_exempt", "lve_exempt", "ab_exempt", "en_exempt", "fr_exempt",
            "ht_exempt", "pro_exempt", "pc_exempt", "so_exempt", "ex366_exempt",
            "ch_exempt", "eco_exempt", "chodo_exempt", "lih_exempt", "git_exempt",
            "dps_exempt", "dvhs_exempt", "clt_exempt", "dvhss_exempt",
            "ex_xd_exempt", "ex_xf_exempt", "ex_xg_exempt", "ex_xh_exempt",
            "ex_xi_exempt", "ex_xj_exempt", "ex_xl_exempt", "ex_xm_exempt",
            "ex_xn_exempt", "ex_xo_exempt", "ex_xp_exempt", "ex_xq_exempt",
            "ex_xr_exempt", "ex_xs_exempt", "ex_xt_exempt", "ex_xu_exempt",
            "ex_xv_exempt", "ex_xa_exempt", "ppv_exempt", "dvch_exempt",
            "dvchs_exempt", "masss_exempt", "frss_exempt", "abmno_exempt",
            "dstr_exempt", "dstrs_exempt", "ccf_exempt", "med_exempt", "jeti_exempt",
            # Exemption years
            "hs_qualify_yr", "ov65_qualify_yr", "ov65s_qualify_yr", "dp_qualify_yr",
            "dv1_qualify_yr", "dv1s_qualify_yr", "dv2_qualify_yr", "dv2s_qualify_yr",
            "dv3_qualify_yr", "dv3s_qualify_yr", "dv4_qualify_yr", "dv4s_qualify_yr",
            "ex_qualify_yr", "ab_qualify_yr", "en_qualify_yr", "fr_qualify_yr",
            "ht_qualify_yr", "pro_qualify_yr", "pc_qualify_yr", "so_qualify_yr",
            "ex366_qualify_yr", "ch_qualify_yr", "eco_qualify_yr", "chodo_qualify_yr",
            "lih_qualify_yr", "git_qualify_yr", "dps_qualify_yr", "dvhs_qualify_yr",
            "clt_qualify_yr", "dvhss_qualify_yr", "lve_qualify_yr", "ppv_qualify_yr",
            "dvch_qualify_yr", "dvchs_qualify_yr", "masss_qualify_yr", "frss_qualify_yr",
            "abmno_qualify_yr", "dstr_qualify_yr", "dstrs_qualify_yr", "ccf_qualify_yr",
            "med_qualify_yr", "jeti_qualify_yr",
            # Proration dates (key exemptions only)
            "hs_prorate_begin", "hs_prorate_end", "ov65_prorate_begin", "ov65_prorate_end",
            "dp_prorate_begin", "dp_prorate_end",
            # Deed information
            "deed_book_id", "deed_book_page", "deed_dt", "deed_num",
            # Mortgage information
            "mortgage_co_id", "mortage_co_name", "mortgage_acct_id",
            # Owner on January 1
            "jan1_owner_id", "jan1_owner_name", "jan1_addr_city", "jan1_addr_state", "jan1_addr_zip",
            # Current appraisal owner
            "appr_owner_id", "appr_owner_name", "appr_addr_city", "appr_addr_state",
            # Agents for various purposes
            "entity_agent_id", "entity_agent_name", "ca_agent_id", "ca_agent_name", "arb_agent_id", "arb_agent_name",
            # Property reference
            "ref_id1", "prop_owner_sequence", "dba",
            # Exemption percentages and flags
            "exemption_percentage", "apply_percent_exemption_flag",
            "local_option_pct_only_flag_hs", "local_option_pct_only_flag_ov65",
            "local_option_pct_only_flag_ov65s", "local_option_pct_only_flag_dp",
            "local_option_pct_only_flag_dps", "freeze_only_flag_ov65",
            "freeze_only_flag_ov65s", "freeze_only_flag_dp", "freeze_only_flag_dps",
            # Supplemental information
            "sup_num", "sup_action", "sup_cd",
            # Rendering and state codes
            "rendition_filed", "imprv_state_cd", "land_state_cd",
            # Minerals
            "mineral_type_of_int", "mineral_int_pct", "mineral_lease_name", "mineral_lease_operator",
            # Productivity
            "productivity_use_code",
            # Flags
            "arb_protest_flag", "vit_flag", "omitted_property_flag",
            # Land
            "land_acres"
        },
        "land_details": {
            # Identifiers
            "id", "prop_id", "prop_val_yr", "land_seg_id",
            # Land classification
            "land_type_cd", "land_type_desc", "state_cd", "land_seg_homesite",
            # Dimensions
            "size_acres", "size_square_feet", "effective_front", "effective_depth",
            # Market evaluation
            "mkt_ls_method", "mkt_ls_class", "land_seg_mkt_val",
            # Agriculture
            "ag_apply", "ag_ls_method", "ag_ls_class", "ag_value",
            # Apportionment
            "land_homesite_pct"
        }
    },
    
    # Public schema - PostgreSQL reference tables
    "public": {
        "spatial_ref_sys": {
            "srid", "auth_name", "auth_srid", "srtext", "proj4text"
        }
    }
}

# ============================================================================
# ALLOWED JOINS
# ============================================================================

ALLOWED_JOINS: List[Dict] = [
    # Non-spatial joins
    {
        "table1": {"schema": "non_spatial", "table": "property_details"},
        "table2": {"schema": "non_spatial", "table": "land_details"},
        "on": {
            "left": "property_details.prop_id",
            "right": "land_details.prop_id"
        }
    },
    # Spatial joins with non-spatial
    {
        "table1": {"schema": "spatial", "table": "baselayer"},
        "table2": {"schema": "non_spatial", "table": "property_details"},
        "on": {
            "left": "baselayer.prop_id",
            "right": "property_details.prop_id"
        }
    },
    {
        "table1": {"schema": "non_spatial", "table": "property_details"},
        "table2": {"schema": "spatial", "table": "jurisdiction"},
        "on": {
            "left": "property_details.geo_id",
            "right": "jurisdiction.gid"
        }
    },
    {
        "table1": {"schema": "non_spatial", "table": "property_details"},
        "table2": {"schema": "spatial", "table": "zipcode"},
        "on": {
            "left": "property_details.geo_id",
            "right": "spatial.zipcode.gid"
        }
    },
    # Spatial joins with spatial
    {
        "table1": {"schema": "spatial", "table": "baselayer"},
        "table2": {"schema": "spatial", "table": "jurisdiction"},
        "on": "spatial_within"
    },
    {
        "table1": {"schema": "spatial", "table": "baselayer"},
        "table2": {"schema": "spatial", "table": "waterbodies"},
        "on": "spatial_intersects"
    },
    {
        "table1": {"schema": "spatial", "table": "baselayer"},
        "table2": {"schema": "spatial", "table": "zipcode"},
        "on": "spatial_within"
    }
]

# ============================================================================
# ALLOWED SPATIAL FUNCTIONS (PostGIS)
# ============================================================================

ALLOWED_SPATIAL_FUNCTIONS: Set[str] = {
    "ST_Within",
    "ST_Intersects"
    # NOT allowed: ST_Contains, ST_DWithin, ST_Buffer, etc.
}

# ============================================================================
# EXCLUDED COLUMNS (NEVER RETURN)
# ============================================================================

EXCLUDED_COLUMNS: Set[str] = {
    "password",
    "confidential",
    "secret",
    "api_key",
    "token",
    "private_key"
}

# ============================================================================
# GEOMETRY COLUMNS (DYNAMICALLY DISCOVERED AT STARTUP)
# ============================================================================

# Initially, hardcoded defaults; these are overwritten at app startup
# by _discover_geometry_columns()
GEOMETRY_COLUMNS: Set[str] = {
    "geom",
    "geometry",
    "shape",
    "location",
    "the_geom",
    "wkb_geometry",
    "geo"
}


def _discover_geometry_columns() -> Set[str]:
    """
    Query PostgreSQL information_schema to find all actual geometry columns.
    
    This is called at app startup to dynamically discover geometry columns
    instead of relying on a hardcoded list.
    
    SECURITY: Prevents accidentally returning geometry if schema uses
    non-standard column names we don't know about.
    
    Returns:
        Set of column names that have geometry/geography type
    """
    try:
        # Import here to avoid circular dependencies
        from app.db import execute_query
        
        # Query to find all geometry columns (with LIMIT for audit compliance)
        sql = """
        SELECT column_name 
        FROM information_schema.columns
        WHERE udt_name IN ('geometry', 'geography')
            OR data_type IN ('geometry', 'geography')
        LIMIT 100
        """
        
        rows = execute_query(sql, [])
        if rows:
            columns = {row['column_name'] for row in rows}
            return columns
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.debug(
            f"Failed to discover geometry columns dynamically: {e}. "
            f"Using hardcoded list."
        )
    
    # Fallback to hardcoded list if discovery fails
    return GEOMETRY_COLUMNS


def discover_geometry_columns_at_startup() -> None:
    """
    Called during app startup to discover actual geometry columns.
    
    This function updates the global GEOMETRY_COLUMNS set with
    columns discovered from the database.
    """
    global GEOMETRY_COLUMNS
    import logging
    logger = logging.getLogger(__name__)
    
    discovered = _discover_geometry_columns()
    if discovered:
        GEOMETRY_COLUMNS = discovered
        logger.info(f"Discovered {len(GEOMETRY_COLUMNS)} geometry columns: {sorted(GEOMETRY_COLUMNS)}")
    else:
        logger.warning("No geometry columns discovered; using hardcoded list")

# ============================================================================
# VALIDATION HELPERS
# ============================================================================

def validate_schema(schema: str) -> bool:
    """Check if schema is allowed."""
    return schema in ALLOWED_SCHEMAS


def validate_table(schema: str, table: str) -> bool:
    """Check if table exists in schema."""
    return schema in ALLOWED_TABLES and table in ALLOWED_TABLES[schema]


def validate_column(schema: str, table: str, column: str) -> bool:
    """Check if column exists in table."""
    if not validate_table(schema, table):
        return False
    
    # Allow COUNT(*) - handled specially in SQL builder
    if column == "*":
        return True
    
    allowed_cols = ALLOWED_TABLES[schema][table]
    return column in allowed_cols


def validate_columns(schema: str, table: str, columns: List[str]) -> tuple[bool, str]:
    """Validate multiple columns. Returns (is_valid, error_message)."""
    for col in columns:
        if col == "*":
            return False, "SELECT * not allowed - use explicit column names"
        
        if not validate_column(schema, table, col):
            return False, f"Invalid column: {col} not in {schema}.{table}"
    
    return True, ""


def validate_aggregate_column(fn: str, column: str) -> tuple[bool, str]:
    """
    Validate aggregate column.
    COUNT can use "*", others cannot.
    """
    if column == "*":
        if fn != "COUNT":
            return False, f"Cannot use * with {fn} - must specify column"
        return True, ""
    
    return True, ""


def validate_join(schema1: str, table1: str, schema2: str, table2: str) -> bool:
    """Check if join between tables is allowed."""
    for allowed_join in ALLOWED_JOINS:
        t1 = allowed_join["table1"]
        t2 = allowed_join["table2"]
        
        if (t1["schema"] == schema1 and t1["table"] == table1 and
            t2["schema"] == schema2 and t2["table"] == table2):
            return True
    
    return False


def validate_spatial_function(func: str) -> bool:
    """Check if spatial function is allowed."""
    return func in ALLOWED_SPATIAL_FUNCTIONS


# ============================================================================
# ALLOWED OPERATORS (prevent unexpected SQL operators)
# ============================================================================

ALLOWED_OPERATORS: Set[str] = {
    "=",      # Equality
    "!=",     # Not equal
    "<>",     # Not equal (alternative)
    "<",      # Less than
    ">",      # Greater than
    "<=",     # Less than or equal
    ">=",     # Greater than or equal
    "LIKE",   # Pattern matching (case-sensitive)
    "ILIKE",  # Pattern matching (case-insensitive, PostgreSQL)
    "IN",     # In list
    "NOT IN", # Not in list
}


# ============================================================================
# ALLOWED AGGREGATE FUNCTIONS (prevent unexpected aggregates)
# ============================================================================

ALLOWED_AGGREGATE_FUNCTIONS: Set[str] = {
    "COUNT",  # Count rows
    "AVG",    # Average
    "SUM",    # Sum
    "MIN",    # Minimum
    "MAX",    # Maximum
}


# ============================================================================
# ALLOWED JOIN TYPES (prevent unexpected join types)
# ============================================================================

ALLOWED_JOIN_TYPES: Set[str] = {
    "INNER",  # Inner join
    "LEFT",   # Left outer join
    "RIGHT",  # Right outer join
    "FULL",   # Full outer join
}


# ============================================================================
# OPERATOR VALIDATION FUNCTIONS
# ============================================================================

def validate_operator(op: str) -> bool:
    """Check if operator is allowed."""
    return op.upper() in ALLOWED_OPERATORS


def validate_aggregate_function(fn: str) -> bool:
    """Check if aggregate function is allowed."""
    return fn.upper() in ALLOWED_AGGREGATE_FUNCTIONS


def validate_join_type(join_type: str) -> bool:
    """Check if join type is allowed."""
    return join_type.upper() in ALLOWED_JOIN_TYPES
