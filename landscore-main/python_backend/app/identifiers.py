"""
identifiers.py - SQL Identifier Escaping (SECURITY CRITICAL)

Single source of truth for escaping SQL identifiers (schema/table/column names).
All identifier escaping must use these functions.

WHY CENTRALIZED:
  - Single place to audit for security
  - Consistent behavior across codebase
  - Easy to fix bugs (only one place to update)
  - Prevents divergence between implementations
"""

import logging

logger = logging.getLogger(__name__)


def escape_identifier(name: str) -> str:
    """
    Escape SQL identifier (schema, table, or column name).
    
    Uses PostgreSQL standard: double all quotes, wrap in quotes.
    This prevents identifier injection attacks.
    
    Args:
        name: Identifier to escape (e.g., "my_column", "user_data")
    
    Returns:
        Escaped identifier (e.g., '"my_column"', '"user_data"')
    
    Raises:
        ValueError: If name is empty or not a string
    
    Examples:
        escape_identifier("my_column") -> '"my_column"'
        escape_identifier("My Column") -> '"My Column"'
        escape_identifier('my"column') -> '"my""column"'
        escape_identifier('DROP') -> '"DROP"'  # Safe even for keywords
    """
    if not isinstance(name, str):
        raise ValueError(f"Identifier must be string, got {type(name).__name__}")
    
    if len(name) == 0:
        raise ValueError("Identifier cannot be empty")
    
    # PostgreSQL: escape by doubling quotes, then wrap in quotes
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


def unescape_identifier(name: str) -> str:
    """
    Remove escaping from identifier.
    Inverse of escape_identifier.
    
    Args:
        name: Potentially escaped identifier
    
    Returns:
        Unescaped identifier
    
    Examples:
        unescape_identifier('"my_column"') -> 'my_column'
        unescape_identifier('"my""column"') -> 'my"column'
        unescape_identifier('my_column') -> 'my_column'  # No escaping to remove
    """
    if name.startswith('"') and name.endswith('"'):
        # Remove outer quotes and unescape doubled quotes
        return name[1:-1].replace('""', '"')
    return name


def validate_identifier(name: str, allow_empty: bool = False) -> bool:
    """
    Validate that a string is a valid identifier.
    
    Args:
        name: String to validate
        allow_empty: If True, empty string is valid
    
    Returns:
        True if valid identifier, False otherwise
    """
    if not isinstance(name, str):
        return False
    
    if not allow_empty and len(name) == 0:
        return False
    
    # PostgreSQL identifiers: can contain alphanumeric, underscore, non-ASCII
    # For safety, we're conservative: only allow alphanumeric + underscore
    # (This is more restrictive than PostgreSQL but safer)
    import re
    return bool(re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', name))
