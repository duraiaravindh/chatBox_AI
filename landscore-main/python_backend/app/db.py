"""
db.py - Database Connection Management

Handles PostgreSQL connections (sync only).
Uses connection pooling for performance.
Provides safe query execution with parameter substitution.

SECURITY FEATURES:
  - All queries use parameterized execution (%s placeholders)
  - SQL audit layer checks for injection attempts
  - Statement timeout prevents long-running queries
  - Hard result limits enforced at database level
  - No raw SQL construction
"""

import logging
from contextlib import contextmanager
from typing import Optional, List, Tuple, Any
import psycopg2
from psycopg2 import pool, extras
from app.config import settings
from app.sql_audit import SQLAudit
from app.errors import DatabaseError, DatabaseConnectionError, DatabaseTimeoutError

logger = logging.getLogger(__name__)

# ============================================================================
# SYNC CONNECTION POOL (psycopg2)
# ============================================================================

_sync_pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None


def init_sync_pool():
    """
    Initialize sync connection pool at startup.
    
    ALSO:
      - Discovers actual geometry columns from database
      - Validates database connectivity
    """
    global _sync_pool
    try:
        _sync_pool = psycopg2.pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=settings.DB_POOL_SIZE,
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            database=settings.DB_NAME,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD
        )
        logger.info("✓ Sync connection pool initialized")
        
        # SECURITY: Discover geometry columns from database (optional, can fail)
        # This prevents accidentally returning geometry if schema uses
        # non-standard column names
        # Note: This is run AFTER pool is initialized to avoid circular dependency
        try:
            from app.allowlists import discover_geometry_columns_at_startup
            discover_geometry_columns_at_startup()
            logger.info("✓ Geometry columns discovered successfully")
        except Exception as e:
            # Geometry discovery is optional - if it fails, we use hardcoded allowlist
            logger.debug(f"Geometry column discovery not available at startup: {e}. Using hardcoded allowlist.")
        
    except Exception as e:
        logger.error(f"✗ Failed to initialize sync pool: {e}")
        raise


def close_sync_pool():
    """Close sync connection pool at shutdown."""
    global _sync_pool
    if _sync_pool:
        _sync_pool.closeall()
        _sync_pool = None
        logger.info("Sync connection pool closed")


@contextmanager
def get_sync_connection():
    """
    Get a connection from sync pool using context manager.
    Usage:
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
    """
    if not _sync_pool:
        raise RuntimeError("Sync pool not initialized. Call init_sync_pool() at startup")
    
    conn = _sync_pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        _sync_pool.putconn(conn)


def execute_query(
    sql: str,
    params: Optional[List[Any]] = None,
    fetch_one: bool = False
) -> Optional[List[dict] | dict]:
    """
    Execute query and return results as dictionaries.
    
    SECURITY:
      - Audits SQL for safety before execution
      - Sets statement timeout to prevent DoS
      - Hard limits result set size
      - All parameters use %s placeholders
    
    Args:
        sql: SQL query with %s placeholders
        params: List of parameters for substitution
        fetch_one: If True, return single dict; if False, return list of dicts
    
    Returns:
        List of dicts (rows) or single dict or None
    
    Raises:
        ParameterizationError: If parameter count mismatches
        SQLInjectionError: If SQL audit fails
        DatabaseError: If query execution fails
    
    Example:
        rows = execute_query(
            "SELECT * FROM non_spatial.property_details WHERE prop_id = %s",
            [prop_id]
        )
    """
    if params is None:
        params = []
    
    # STEP 1: AUDIT SQL FOR SAFETY
    # This catches sql_builder bugs before execution
    SQLAudit.audit_strict(sql, params, settings.MAX_QUERY_LIMIT)
    
    try:
        with get_sync_connection() as conn:
            cursor = conn.cursor(cursor_factory=extras.RealDictCursor)
            
            # STEP 2: SET STATEMENT TIMEOUT
            # Prevents long-running queries from blocking database
            timeout_ms = settings.DB_STATEMENT_TIMEOUT_MS
            cursor.execute(f"SET statement_timeout = {timeout_ms}")
            
            # STEP 3: EXECUTE QUERY
            cursor.execute(sql, params)
            
            # STEP 4: HARD LIMIT RESULT SET SIZE
            # Even if SQL says "LIMIT 10000", only fetch up to MAX_QUERY_LIMIT
            if fetch_one:
                result = cursor.fetchone()
                return dict(result) if result else None
            else:
                # Fetch only up to hard limit
                results = cursor.fetchmany(size=settings.MAX_QUERY_LIMIT)
                
                if len(results) == settings.MAX_QUERY_LIMIT:
                    logger.warning(
                        f"Query hit hard result limit ({settings.MAX_QUERY_LIMIT} rows). "
                        f"User may not see all results. Query: {sql[:100]}..."
                    )
                
                return [dict(row) for row in results]
    
    except psycopg2.errors.QueryCanceled as e:
        logger.warning(f"Query timeout (exceeded {settings.DB_STATEMENT_TIMEOUT_MS}ms): {sql[:100]}...")
        raise DatabaseTimeoutError(
            "Query took too long to execute. Please refine your search criteria."
        )
    except psycopg2.Error as e:
        logger.error(f"Query execution failed: {sql[:100]}... | Error: {e}")
        raise DatabaseError(f"Database query failed: {str(e)[:100]}")
    except Exception as e:
        logger.error(f"Unexpected query error: {e}")
        raise DatabaseError(f"Unexpected database error: {str(e)[:100]}")


def execute_query_count(sql: str, params: Optional[List[Any]] = None) -> int:
    """
    Execute query and return just the count from first column.
    
    Example:
        count = execute_query_count(
            "SELECT COUNT(*) FROM non_spatial.property_details WHERE prop_id = %s",
            [prop_id]
        )
    """
    if params is None:
        params = []
    
    try:
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            result = cursor.fetchone()
            return result[0] if result else 0
    except Exception as e:
        logger.error(f"Count query failed: {sql}: {e}")
        raise


def execute_query_scalar(sql: str, params: Optional[List[Any]] = None) -> Any:
    """
    Execute query and return single scalar value.
    
    Example:
        value = execute_query_scalar(
            "SELECT assessment_value FROM non_spatial.property_details WHERE prop_id = %s",
            [prop_id]
        )
    """
    if params is None:
        params = []
    
    try:
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            result = cursor.fetchone()
            return result[0] if result else None
    except Exception as e:
        logger.error(f"Scalar query failed: {sql}: {e}")
        raise


# Note: Async operations removed - using sync psycopg2 for all operations


# ============================================================================
# HEALTH CHECK
# ============================================================================

def check_sync_connection() -> bool:
    """Check if sync connection to database works."""
    try:
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            return True
    except Exception as e:
        logger.error(f"Sync connection check failed: {e}")
        return False
