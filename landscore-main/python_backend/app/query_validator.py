"""
query_validator.py - Unified QueryPlan Validation

Centralizes all QueryPlan validation logic in a single place.
Replaces duplicated validation in orchestrator and sql_builder.

ARCHITECTURE:
  - QueryPlanValidator: Central validation authority
  - Single pass through all validation rules
  - Comprehensive error reporting (all errors at once, not fail-fast)
  - Independently testable

WHY:
  - No duplicated validation logic
  - Clear error reporting
  - Easy to add new validation rules
  - Easier to test and maintain
"""

import logging
from typing import List, Dict, Tuple, Optional
from app.models import QueryPlan, IntentType, Filter, Aggregate
from app.allowlists import (
    validate_schema,
    validate_table,
    validate_column,
    validate_columns,
    validate_operator,
    validate_aggregate_function,
    validate_join_type,
    validate_join,
)

logger = logging.getLogger(__name__)


class ValidationError:
    """Represents a single validation error"""
    def __init__(self, severity: str, category: str, message: str):
        self.severity = severity  # "error", "warning"
        self.category = category  # "table", "column", "operator", etc
        self.message = message
    
    def __str__(self):
        return f"[{self.severity.upper()}] {self.category}: {self.message}"


class QueryPlanValidator:
    """
    Central validation for QueryPlan objects.
    
    Performs comprehensive validation in a single pass,
    collecting all errors before returning.
    """
    
    def validate(self, plan: QueryPlan) -> Tuple[bool, List[ValidationError]]:
        """
        Validate a QueryPlan completely.
        
        Returns:
            (is_valid, errors) - True if valid, plus list of all errors found
        
        Example:
            is_valid, errors = validator.validate(query_plan)
            if not is_valid:
                for error in errors:
                    print(error)
        """
        errors: List[ValidationError] = []
        
        if not plan:
            errors.append(ValidationError("error", "plan", "QueryPlan is None"))
            return False, errors
        
        # 1. Validate intent
        try:
            if plan.intent not in IntentType.__members__.values():
                errors.append(ValidationError(
                    "error", "intent",
                    f"Unknown intent: {plan.intent}. "
                    f"Allowed: {', '.join(i.value for i in IntentType)}"
                ))
        except Exception as e:
            errors.append(ValidationError("error", "intent", str(e)))
        
        # 2. Validate FROM table
        errors.extend(self._validate_from_table(plan))
        
        # 3. Validate SELECT columns
        if plan.select:
            errors.extend(self._validate_select_columns(plan))
        
        # 4. Validate WHERE filters
        if plan.filters:
            errors.extend(self._validate_filters(plan))
        
        # 5. Validate aggregates
        if plan.aggregates:
            errors.extend(self._validate_aggregates(plan))
        
        # 6. Validate GROUP BY columns
        if plan.group_by:
            errors.extend(self._validate_group_by(plan))
        
        # 7. Validate JOINs
        if plan.joins:
            errors.extend(self._validate_joins(plan))
        
        # 8. Validate spatial operations
        if plan.spatial_op:
            errors.extend(self._validate_spatial_op(plan))
        
        # 9. Validate limits
        errors.extend(self._validate_limits(plan))
        
        is_valid = len([e for e in errors if e.severity == "error"]) == 0
        return is_valid, errors
    
    def _validate_from_table(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate FROM table exists and is allowed"""
        errors = []
        
        if not plan.from_table:
            errors.append(ValidationError("error", "table", "FROM table not specified"))
            return errors
        
        schema = plan.from_table.schema_name
        table = plan.from_table.table_name
        
        # Validate schema
        if not schema:
            errors.append(ValidationError("error", "table", "Schema name is empty"))
            return errors
        
        if not validate_schema(schema):
            errors.append(ValidationError(
                "error", "table",
                f"Schema not allowed: {schema}"
            ))
            return errors
        
        # Validate table
        if not table:
            errors.append(ValidationError("error", "table", "Table name is empty"))
            return errors
        
        if not validate_table(schema, table):
            errors.append(ValidationError(
                "error", "table",
                f"Table not allowed: {schema}.{table}"
            ))
        
        return errors
    
    def _validate_select_columns(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate SELECT columns exist and are allowed"""
        errors = []
        
        schema = plan.from_table.schema_name
        table = plan.from_table.table_name
        
        is_valid, error_msg = validate_columns(schema, table, plan.select)
        if not is_valid:
            errors.append(ValidationError(
                "error", "column",
                f"Invalid columns: {error_msg}"
            ))
        
        return errors
    
    def _validate_filters(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate WHERE clause filters"""
        errors = []
        schema = plan.from_table.schema_name
        table = plan.from_table.table_name
        
        for f in plan.filters:
            # Validate column exists
            if not validate_column(schema, table, f.column):
                errors.append(ValidationError(
                    "error", "column",
                    f"Filter column not found: {f.column}"
                ))
                continue
            
            # Validate operator is allowed
            if not validate_operator(f.operator):
                errors.append(ValidationError(
                    "error", "operator",
                    f"Operator not allowed: {f.operator}"
                ))
            
            # Validate value is not None (though this should be caught by models)
            if f.value is None:
                errors.append(ValidationError(
                    "error", "filter",
                    f"Filter value is None for column {f.column}"
                ))
        
        return errors
    
    def _validate_aggregates(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate aggregate functions"""
        errors = []
        schema = plan.from_table.schema_name
        table = plan.from_table.table_name
        
        for agg in plan.aggregates:
            fn = agg.fn.upper()
            col = agg.column
            
            # Validate function is allowed
            if not validate_aggregate_function(fn):
                errors.append(ValidationError(
                    "error", "aggregate",
                    f"Aggregate function not allowed: {fn}"
                ))
                continue
            
            # Validate column (special case for COUNT(*))
            if col == "*":
                if fn != "COUNT":
                    errors.append(ValidationError(
                        "error", "aggregate",
                        f"Cannot use * with {fn} aggregate"
                    ))
            else:
                if not validate_column(schema, table, col):
                    errors.append(ValidationError(
                        "error", "column",
                        f"Aggregate column not found: {col}"
                    ))
        
        return errors
    
    def _validate_group_by(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate GROUP BY columns"""
        errors = []
        schema = plan.from_table.schema_name
        table = plan.from_table.table_name
        
        is_valid, error_msg = validate_columns(schema, table, plan.group_by)
        if not is_valid:
            errors.append(ValidationError(
                "error", "column",
                f"Invalid GROUP BY columns: {error_msg}"
            ))
        
        return errors
    
    def _validate_joins(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate JOIN clauses"""
        errors = []
        from_schema = plan.from_table.schema_name
        from_table = plan.from_table.table_name
        
        for join in plan.joins:
            join_schema = join.schema_name
            join_table = join.table_name
            
            # Validate join table exists
            if not validate_table(join_schema, join_table):
                errors.append(ValidationError(
                    "error", "join",
                    f"Join table not allowed: {join_schema}.{join_table}"
                ))
                continue
            
            # Validate join is allowed
            if not validate_join(from_schema, from_table, join_schema, join_table):
                errors.append(ValidationError(
                    "error", "join",
                    f"Join not allowed between {from_schema}.{from_table} "
                    f"and {join_schema}.{join_table}"
                ))
            
            # Validate join type
            join_type = (join.join_type or "INNER").upper()
            if not validate_join_type(join_type):
                errors.append(ValidationError(
                    "error", "join",
                    f"Join type not allowed: {join_type}"
                ))
            
            # Validate ON clause
            if not join.on or "left" not in join.on or "right" not in join.on:
                errors.append(ValidationError(
                    "error", "join",
                    f"Invalid ON clause structure"
                ))
        
        return errors
    
    def _validate_spatial_op(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate spatial operations"""
        errors = []
        
        spatial = plan.spatial_op
        target_schema = spatial.target_table.schema_name
        target_table = spatial.target_table.table_name
        
        # Validate target table exists
        if not validate_table(target_schema, target_table):
            errors.append(ValidationError(
                "error", "spatial",
                f"Spatial target table not allowed: {target_schema}.{target_table}"
            ))
        
        # Validate spatial relation
        if spatial.relation.upper() not in ["WITHIN", "INTERSECTS"]:
            errors.append(ValidationError(
                "error", "spatial",
                f"Spatial relation not allowed: {spatial.relation}"
            ))
        
        # Validate filter column if present
        if spatial.filter_column:
            if not validate_column(target_schema, target_table, spatial.filter_column):
                errors.append(ValidationError(
                    "error", "column",
                    f"Spatial filter column not found: {spatial.filter_column}"
                ))
        
        return errors
    
    def _validate_limits(self, plan: QueryPlan) -> List[ValidationError]:
        """Validate result limits"""
        errors = []
        
        # LIMIT must be <= 100 (hard-coded limit)
        if plan.limit:
            if plan.limit < 1:
                errors.append(ValidationError(
                    "error", "limit",
                    f"LIMIT must be >= 1, got {plan.limit}"
                ))
            elif plan.limit > 100:
                errors.append(ValidationError(
                    "warning", "limit",
                    f"LIMIT exceeded max (100), will be capped"
                ))
        
        return errors


# ============================================================================
# FACTORY FUNCTION
# ============================================================================

def validate_query_plan(plan: QueryPlan) -> Tuple[bool, List[str]]:
    """
    Convenience function matching old API.
    
    Returns:
        (is_valid, error_messages) - Simple strings for logging
    """
    validator = QueryPlanValidator()
    is_valid, errors = validator.validate(plan)
    error_messages = [str(e) for e in errors if e.severity == "error"]
    return is_valid, error_messages
