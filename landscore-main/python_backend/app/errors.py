"""
errors.py - Centralized Error Definitions (CRITICAL)

Single source of truth for all application errors.
Every error has a unique code that frontend can reliably parse.

BENEFITS:
  - Consistent error semantics across codebase
  - Frontend can provide targeted error messages
  - Easier to audit for security (error messages don't leak schema)
  - Single place to control error message detail level
"""

from typing import Optional, Dict, Any
from app.config import settings


class AppError(Exception):
    """
    Base application error.
    
    All other errors inherit from this.
    
    Attributes:
        code: Machine-readable error code (e.g., "VALIDATION_ERROR")
        message: Human-readable error message
        status_code: HTTP status code to return
        details: Optional detailed context (only in DEBUG mode)
    """
    
    code: str = "APP_ERROR"
    status_code: int = 500
    
    def __init__(
        self,
        message: str,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.code = code or self.__class__.code
        self.status_code = status_code or self.__class__.status_code
        self.details = details or {}
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert error to JSON-serializable dictionary.
        
        In production: only includes code and generic message
        In DEBUG: includes detailed context
        """
        response = {
            "error": self.message if settings.DEBUG else "An error occurred",
            "code": self.code,
        }
        
        if settings.DEBUG and self.details:
            response["details"] = self.details
        
        return response


# ============================================================================
# VALIDATION ERRORS (HTTP 400)
# ============================================================================

class ValidationError(AppError):
    """Input validation failed."""
    code = "VALIDATION_ERROR"
    status_code = 400


class QueryValidationError(ValidationError):
    """User query validation failed."""
    code = "QUERY_VALIDATION_ERROR"


class QueryPlanValidationError(ValidationError):
    """Query plan failed validation."""
    code = "PLAN_VALIDATION_ERROR"


class UnauthorizedTableAccessError(ValidationError):
    """User tried to access non-whitelisted table."""
    code = "UNAUTHORIZED_TABLE"


class UnauthorizedColumnAccessError(ValidationError):
    """User tried to access non-whitelisted column."""
    code = "UNAUTHORIZED_COLUMN"


class ParameterizationError(ValidationError):
    """SQL parameterization failed (placeholder count mismatch, etc.)."""
    code = "PARAMETERIZATION_ERROR"


class IdentifierValidationError(ValidationError):
    """SQL identifier validation failed."""
    code = "INVALID_IDENTIFIER"


class LLMInputValidationError(ValidationError):
    """LLM input validation failed (e.g., suspicious characters)."""
    code = "INVALID_LLM_INPUT"


# ============================================================================
# SECURITY ERRORS (HTTP 403 or 500)
# ============================================================================

class SecurityError(AppError):
    """Security violation detected."""
    code = "SECURITY_ERROR"
    status_code = 500  # Don't reveal details to attacker


class GeometryLeakageError(SecurityError):
    """Attempted to return geometry data in results."""
    code = "GEOMETRY_LEAKAGE_ATTEMPT"


class SQLInjectionError(SecurityError):
    """Detected potential SQL injection attempt."""
    code = "SQL_INJECTION_ATTEMPT"


class RateLimitExceededError(AppError):
    """Client exceeded rate limit."""
    code = "RATE_LIMIT_EXCEEDED"
    status_code = 429  # Too Many Requests


# ============================================================================
# DATABASE ERRORS (HTTP 503)
# ============================================================================

class DatabaseError(AppError):
    """Database operation failed."""
    code = "DATABASE_ERROR"
    status_code = 503  # Service Unavailable


class DatabaseConnectionError(DatabaseError):
    """Cannot connect to database."""
    code = "DATABASE_CONNECTION_ERROR"


class QueryExecutionError(DatabaseError):
    """SQL query execution failed."""
    code = "QUERY_EXECUTION_ERROR"


class DatabaseTimeoutError(DatabaseError):
    """Query execution timeout."""
    code = "QUERY_TIMEOUT"


# ============================================================================
# NOT FOUND ERRORS (HTTP 404)
# ============================================================================

class NotFoundError(AppError):
    """Resource not found."""
    code = "NOT_FOUND"
    status_code = 404


# ============================================================================
# INTERNAL ERRORS (HTTP 500)
# ============================================================================

class InternalError(AppError):
    """Internal server error."""
    code = "INTERNAL_ERROR"
    status_code = 500


class ConfigurationError(InternalError):
    """Application configuration error."""
    code = "CONFIGURATION_ERROR"


class LLMError(InternalError):
    """LLM call failed (non-fatal; query continues)."""
    code = "LLM_ERROR"


# ============================================================================
# ERROR MAPPING HELPERS
# ============================================================================

def get_http_status_code(error: AppError) -> int:
    """Get HTTP status code for error."""
    return error.status_code


def get_error_code(error: AppError) -> str:
    """Get machine-readable error code."""
    return error.code
