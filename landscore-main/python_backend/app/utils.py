"""
utils.py - Utility Functions

Shared helper functions for validation, formatting, error handling, etc.
"""

import logging
import time
from typing import Any, Dict, List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# ============================================================================
# TIMING & METRICS
# ============================================================================

class Timer:
    """Context manager for measuring execution time."""
    
    def __init__(self, name: str = "Operation"):
        self.name = name
        self.start_time = None
        self.elapsed_ms = 0
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            self.elapsed_ms = (time.time() - self.start_time) * 1000
            logger.info(f"{self.name} took {self.elapsed_ms:.2f}ms")


# ============================================================================
# STRING UTILITIES
# ============================================================================

def sanitize_string(value: str, max_length: int = 1000) -> str:
    """
    Sanitize string input.
    - Trim whitespace
    - Enforce max length
    - Remove null bytes
    """
    if not isinstance(value, str):
        return ""
    
    value = value.strip()
    value = value.replace("\0", "")
    
    if len(value) > max_length:
        value = value[:max_length]
    
    return value


def normalize_query(query: str) -> str:
    """
    Normalize user query.
    - Convert to lowercase
    - Remove extra whitespace
    - Strip punctuation
    """
    query = query.lower()
    query = " ".join(query.split())  # Normalize whitespace
    query = query.rstrip("?!.")  # Remove trailing punctuation
    return query


# ============================================================================
# COLUMN/TABLE NAME UTILITIES
# ============================================================================

def quote_identifier(name: str) -> str:
    """
    Quote SQL identifier (column, table, schema name).
    Escapes double quotes by doubling them.
    
    Examples:
        quote_identifier("my_column") -> '"my_column"'
        quote_identifier("My Column") -> '"My Column"'
    """
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


def unquote_identifier(name: str) -> str:
    """
    Remove quotes from identifier.
    Unescape doubled quotes.
    """
    if name.startswith('"') and name.endswith('"'):
        return name[1:-1].replace('""', '"')
    return name


# ============================================================================
# VALIDATION UTILITIES
# ============================================================================

def validate_limit(limit: Optional[int], max_limit: int = 100) -> int:
    """
    Validate and enforce limit.
    - Must be positive
    - Cannot exceed max_limit
    - Defaults to max_limit
    """
    if limit is None:
        return max_limit
    
    if not isinstance(limit, int):
        return max_limit
    
    if limit <= 0:
        return max_limit
    
    return min(limit, max_limit)


def validate_offset(offset: Optional[int]) -> int:
    """
    Validate offset (pagination).
    - Must be >= 0
    - Defaults to 0
    """
    if offset is None:
        return 0
    
    if not isinstance(offset, int):
        return 0
    
    return max(offset, 0)


# ============================================================================
# ERROR HANDLING
# ============================================================================

class AppError(Exception):
    """Base application error."""
    
    def __init__(self, message: str, code: str = "ERROR", status_code: int = 400):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.message,
            "code": self.code,
            "status": self.status_code
        }


class ValidationError(AppError):
    """Validation error (e.g., invalid column)."""
    
    def __init__(self, message: str):
        super().__init__(message, "VALIDATION_ERROR", 400)


class DatabaseError(AppError):
    """Database error."""
    
    def __init__(self, message: str):
        super().__init__(message, "DATABASE_ERROR", 500)


class NotFoundError(AppError):
    """Resource not found error."""
    
    def __init__(self, message: str):
        super().__init__(message, "NOT_FOUND", 404)


# ============================================================================
# RESPONSE FORMATTING
# ============================================================================

def format_timestamp() -> str:
    """Return ISO 8601 timestamp."""
    return datetime.utcnow().isoformat() + "Z"


def format_query_results(
    rows: List[Dict[str, Any]],
    limit: int = 100,
) -> Dict[str, Any]:
    """
    Format query results as standardized response.
    
    Args:
        rows: List of result rows (dicts)
        limit: The query limit applied
    
    Returns:
        Formatted response dict
    """
    return {
        "rows": rows[:limit],
        "row_count": len(rows),
        "limited": len(rows) >= limit,
        "timestamp": format_timestamp()
    }


# ============================================================================
# VALUE CONVERSION
# ============================================================================

def to_string(value: Any) -> str:
    """Convert value to string for SQL parameter."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    
    return str(value)


def to_int(value: Any) -> Optional[int]:
    """Convert value to int, return None if invalid."""
    try:
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            return int(value)
        if isinstance(value, float):
            return int(value)
        return None
    except (ValueError, TypeError):
        return None


def to_float(value: Any) -> Optional[float]:
    """Convert value to float, return None if invalid."""
    try:
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            return float(value)
        return None
    except (ValueError, TypeError):
        return None


# ============================================================================
# LOGGING
# ============================================================================

def log_query(
    intent: str,
    message: str,
    sql: Optional[str] = None,
    params: Optional[List[Any]] = None,
    row_count: int = 0,
    execution_ms: float = 0
):
    """Log a query execution with full context."""
    log_data = {
        "intent": intent,
        "message": message[:100],  # Truncate long messages
        "row_count": row_count,
        "execution_ms": f"{execution_ms:.2f}",
    }
    
    if sql:
        log_data["sql"] = sql[:200]  # Truncate long SQL
    
    if params:
        log_data["param_count"] = len(params)
    
    logger.info(f"Query executed: {log_data}")


def log_error(
    intent: str,
    message: str,
    error: Exception,
):
    """Log an error with context."""
    logger.error(
        f"Query failed for intent '{intent}': {str(error)}",
        extra={"message": message[:100]},
        exc_info=True
    )
