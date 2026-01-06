"""
pagination.py - Result Pagination Support

Adds pagination to query results for better UX with large datasets.

FEATURES:
  - Offset/limit based pagination
  - Metadata about total results
  - "Has more" indicator
  - Configurable page sizes

WHY:
  - Faster initial response (first 50 rows instead of 100)
  - Lower memory usage
  - Enables "show more" UX pattern
  - Better perceived performance

USAGE:
    from app.pagination import PaginationParams
    
    params = PaginationParams(offset=0, limit=50)
    sql = add_pagination_to_sql(sql, params)
    rows = execute_query(sql, db_params)
    response = PaginatedResponse(rows=rows, params=params, total=100)
"""

from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from app.models import QueryPlan


@dataclass
class PaginationParams:
    """Pagination parameters"""
    offset: int = 0
    limit: int = 50
    
    def __post_init__(self):
        """Validate pagination parameters"""
        # Clamp offset to >= 0
        if self.offset < 0:
            self.offset = 0
        
        # Clamp limit between 1 and 100
        if self.limit < 1:
            self.limit = 1
        elif self.limit > 100:
            self.limit = 100


@dataclass
class PaginatedResponse:
    """Response with pagination metadata"""
    rows: List[Dict[str, Any]]
    offset: int
    limit: int
    total: Optional[int] = None  # Total available rows (if known)
    has_more: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dict"""
        return {
            "rows": self.rows,
            "offset": self.offset,
            "limit": self.limit,
            "total": self.total,
            "has_more": self.has_more,
            "row_count": len(self.rows),
        }


def add_pagination_to_sql(sql: str, params: PaginationParams) -> tuple[str, List[int]]:
    """
    Add LIMIT and OFFSET to SQL query.
    
    Args:
        sql: Original SQL string
        params: Pagination parameters
    
    Returns:
        (modified_sql, pagination_params) for execute_query()
    
    Example:
        sql, offset_limit_params = add_pagination_to_sql(
            "SELECT * FROM table WHERE id > %s",
            PaginationParams(offset=50, limit=25)
        )
        # Result: "SELECT * FROM table WHERE id > %s LIMIT 25 OFFSET 50", [25, 50]
    """
    # Ensure params are valid
    params.offset = max(0, params.offset)
    params.limit = max(1, min(100, params.limit))
    
    # Add LIMIT and OFFSET
    pagination_sql = sql.rstrip()
    if not pagination_sql.endswith(";"):
        pagination_sql = pagination_sql.rstrip()
    
    pagination_sql += f" LIMIT {params.limit} OFFSET {params.offset}"
    
    return pagination_sql, [params.limit, params.offset]


def detect_has_more(result_count: int, limit: int) -> bool:
    """Detect if there are more results available"""
    return result_count >= limit
