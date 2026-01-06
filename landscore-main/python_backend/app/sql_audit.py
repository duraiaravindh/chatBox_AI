"""
sql_audit.py - SQL Safety Auditing (SECURITY CRITICAL)

Verifies that generated SQL is safe before execution.
This is a defense-in-depth layer to catch sql_builder bugs.

WHAT IT CHECKS:
  1. Placeholder count matches parameter count
  2. No dangerous SQL keywords (DROP, DELETE, etc.)
  3. No SQL comments (-- or /* */)
  4. Only SELECT queries allowed
  5. LIMIT clause is present
  6. LIMIT value is reasonable
  7. No multiple statements (semicolon followed by keywords)

WHY IMPORTANT:
  - sql_builder could have bugs
  - This layer catches them before database execution
  - Prevents accidental SQL injection
"""

import logging
import re
from typing import List, Tuple, Any

from app.errors import ParameterizationError, SQLInjectionError, SecurityError

logger = logging.getLogger(__name__)


class SQLAudit:
    """Audit SQL queries for safety before execution."""
    
    # SQL keywords that indicate dangerous operations
    # These should NOT appear in user-facing queries
    DANGEROUS_KEYWORDS = {
        "DROP", "DELETE", "UPDATE", "INSERT", "TRUNCATE",
        "ALTER", "VACUUM", "ANALYZE", "REINDEX",
        "CREATE", "RENAME", "GRANT", "REVOKE",
        "EXECUTE", "EXEC", "CALL", "DYNAMIC",
        "PRAGMA",  # SQLite
    }
    
    # Patterns that indicate SQL comments or multiple statements
    FORBIDDEN_PATTERNS = [
        (r"--\s", "SQL comment detected"),                    # Line comment
        (r"/\*", "Block comment detected"),                   # Block comment
        (r";\s*(?:DROP|DELETE|UPDATE|INSERT|ALTER|CREATE)",   # Multiple statements
         "Multiple SQL statements detected"),
    ]
    
    @staticmethod
    def audit(sql: str, params: List[Any], max_limit: int = 100) -> Tuple[bool, str]:
        """
        Audit SQL query for safety.
        
        Args:
            sql: SQL query string (should have %s placeholders)
            params: List of parameters
            max_limit: Maximum allowed LIMIT value
        
        Returns:
            (is_safe: bool, error_message: str)
            is_safe=True means query is safe to execute
            is_safe=False means error_message explains why
        """
        
        # 1. CHECK PLACEHOLDER COUNT
        placeholder_count = sql.count("%s")
        param_count = len(params)
        if placeholder_count != param_count:
            msg = (f"SQL placeholder/parameter mismatch: "
                   f"SQL has {placeholder_count} %s placeholders, "
                   f"but got {param_count} parameters")
            return False, msg
        
        # 2. CHECK FOR DANGEROUS KEYWORDS
        # Only check parts that are NOT likely in string literals
        # (String literals would be in params, not in SQL)
        sql_parts = sql.split("%s")
        for i, part in enumerate(sql_parts):
            part_upper = part.upper()
            for keyword in SQLAudit.DANGEROUS_KEYWORDS:
                # Use word boundary to avoid matching "UPDATED" for "UPDATE"
                if re.search(rf"\b{keyword}\b", part_upper):
                    msg = f"Dangerous SQL keyword detected: {keyword}"
                    return False, msg
        
        # 3. CHECK FOR SQL COMMENTS AND MULTIPLE STATEMENTS
        for pattern, reason in SQLAudit.FORBIDDEN_PATTERNS:
            if re.search(pattern, sql, re.IGNORECASE):
                return False, reason
        
        # 4. CHECK QUERY TYPE (must be SELECT)
        sql_upper = sql.strip().upper()
        if not sql_upper.startswith("SELECT"):
            return False, "Only SELECT queries are allowed"
        
        # 5. CHECK FOR LIMIT CLAUSE
        if "LIMIT" not in sql_upper:
            return False, "LIMIT clause is required"
        
        # 6. CHECK LIMIT VALUE
        # Find LIMIT clause and validate the value
        limit_match = re.search(r"LIMIT\s+(%s|\d+)", sql, re.IGNORECASE)
        if limit_match:
            limit_placeholder = limit_match.group(1)
            
            # If LIMIT uses %s placeholder, validate the parameter value
            if limit_placeholder == "%s":
                # The last parameter should typically be the limit
                # Extract it from params
                if params:
                    limit_value = params[-1]
                    if isinstance(limit_value, int):
                        if limit_value < 1:
                            return False, f"LIMIT must be >= 1, got {limit_value}"
                        if limit_value > max_limit:
                            return False, f"LIMIT exceeds maximum ({max_limit}): {limit_value}"
            elif limit_placeholder.isdigit():
                # LIMIT is hardcoded in SQL
                limit_value = int(limit_placeholder)
                if limit_value > max_limit:
                    return False, f"Hardcoded LIMIT exceeds maximum ({max_limit}): {limit_value}"
        
        # 7. ADDITIONAL CHECK: No semicolons in main SQL
        # (Semicolons are allowed in parameters)
        sql_before_params = sql.split("%s")[0]  # Check first part
        if ";" in sql_before_params.strip():
            return False, "Unexpected semicolon in SQL structure"
        
        return True, ""
    
    @staticmethod
    def audit_strict(sql: str, params: List[Any], max_limit: int = 100) -> None:
        """
        Audit SQL and raise exception if unsafe.
        
        Args:
            sql: SQL query
            params: Query parameters
            max_limit: Maximum LIMIT value
        
        Raises:
            ParameterizationError: If placeholder/parameter mismatch
            SQLInjectionError: If dangerous SQL detected
            SecurityError: If query structure is invalid
        """
        is_safe, error_msg = SQLAudit.audit(sql, params, max_limit)
        
        if not is_safe:
            logger.error(f"SQL audit failed: {error_msg}\nSQL: {sql[:200]}...")
            
            # Categorize error
            if "placeholder" in error_msg.lower():
                raise ParameterizationError(error_msg)
            elif any(word in error_msg.upper() for word in ["DROP", "DELETE", "UPDATE", "INSERT"]):
                raise SQLInjectionError(error_msg)
            else:
                raise SecurityError(error_msg)
