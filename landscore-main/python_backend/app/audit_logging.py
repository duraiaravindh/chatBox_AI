"""
audit_logging.py - Security Audit Logging

Structured logging for security events:
  - Query execution (what, who, when, success/failure)
  - Validation failures
  - Rate limit violations
  - SQL errors
  - LLM invocations

PURPOSE:
  - Forensics: determine who queried what and when
  - Compliance: audit trail for regulations (SOC 2, etc.)
  - Security: detect patterns of abuse

All audit logs go to a separate structured logger so they can be:
  - Shipped to SIEM
  - Monitored for suspicious patterns
  - Retained per compliance requirements
"""

import logging
import json
from datetime import datetime
from typing import Optional, Dict, Any
from dataclasses import asdict, dataclass


# Create separate audit logger
audit_logger = logging.getLogger("audit")


@dataclass
class QueryAuditLog:
    """Audit log for a query execution."""
    timestamp: str
    client_ip: str
    user_id: Optional[str]  # If auth is implemented
    query_text: str  # The user's question
    query_length: int
    intent_detected: Optional[str]  # PROP_ID, AGGREGATE, etc.
    table_accessed: Optional[str]  # Which table was queried
    success: bool
    error_code: Optional[str]
    error_message: Optional[str]
    row_count: int
    execution_time_ms: float
    
    def to_json(self) -> str:
        """Convert to JSON for structured logging."""
        return json.dumps(asdict(self))


def log_query_execution(
    client_ip: str,
    query_text: str,
    intent_detected: Optional[str],
    table_accessed: Optional[str],
    success: bool,
    row_count: int = 0,
    execution_time_ms: float = 0.0,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
    user_id: Optional[str] = None,
) -> None:
    """
    Log a query execution event.
    
    Args:
        client_ip: Client IP address
        query_text: The user's query text
        intent_detected: Detected intent (or None if detection failed)
        table_accessed: Table that was queried (or None if invalid)
        success: Whether query succeeded
        row_count: Number of rows returned
        execution_time_ms: Query execution time in milliseconds
        error_code: Machine-readable error code
        error_message: Human-readable error message
        user_id: User ID (if auth implemented)
    """
    log_entry = QueryAuditLog(
        timestamp=datetime.utcnow().isoformat(),
        client_ip=client_ip,
        user_id=user_id,
        query_text=query_text[:500],  # Truncate for security
        query_length=len(query_text),
        intent_detected=intent_detected,
        table_accessed=table_accessed,
        success=success,
        error_code=error_code,
        error_message=error_message,
        row_count=row_count,
        execution_time_ms=execution_time_ms,
    )
    
    audit_logger.info(log_entry.to_json())


def log_validation_failure(
    client_ip: str,
    query_text: str,
    failure_type: str,
    details: Dict[str, Any],
    user_id: Optional[str] = None,
) -> None:
    """
    Log validation failure (e.g., invalid table, unauthorized column).
    
    Args:
        client_ip: Client IP
        query_text: User's query
        failure_type: Type of validation failure
        details: Additional context
        user_id: User ID
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "event_type": "VALIDATION_FAILURE",
        "client_ip": client_ip,
        "user_id": user_id,
        "query_text": query_text[:500],
        "failure_type": failure_type,
        "details": details,
    }
    audit_logger.warning(json.dumps(log_entry))


def log_rate_limit_violation(
    client_ip: str,
    requests_made: int,
    limit: int,
) -> None:
    """
    Log rate limit violation.
    
    Args:
        client_ip: Client IP
        requests_made: Number of requests made
        limit: Rate limit threshold
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "event_type": "RATE_LIMIT_VIOLATION",
        "client_ip": client_ip,
        "requests_made": requests_made,
        "limit": limit,
    }
    audit_logger.warning(json.dumps(log_entry))


def log_security_event(
    event_type: str,
    client_ip: Optional[str],
    details: Dict[str, Any],
    severity: str = "WARNING",  # INFO, WARNING, CRITICAL
) -> None:
    """
    Log a security event (e.g., SQL injection attempt, geometry leakage).
    
    Args:
        event_type: Type of security event
        client_ip: Client IP (or None)
        details: Event details
        severity: Severity level
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "event_type": event_type,
        "severity": severity,
        "client_ip": client_ip,
        "details": details,
    }
    
    if severity == "CRITICAL":
        audit_logger.critical(json.dumps(log_entry))
    elif severity == "WARNING":
        audit_logger.warning(json.dumps(log_entry))
    else:
        audit_logger.info(json.dumps(log_entry))
