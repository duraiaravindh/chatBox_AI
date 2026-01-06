"""
tests/test_query_validator.py - Unit tests for centralized query validation

Tests the unified QueryPlanValidator.

Run with:
    pytest tests/test_query_validator.py -v
"""

import pytest
from app.models import QueryPlan, IntentType, TableReference, Filter, Aggregate
from app.query_validator import QueryPlanValidator, ValidationError


class TestQueryPlanValidator:
    """Test centralized query validation"""
    
    def setup_method(self):
        """Setup test fixtures"""
        self.validator = QueryPlanValidator()
    
    def test_valid_simple_query(self):
        """Test validation of valid simple query"""
        plan = QueryPlan(
            intent=IntentType.PROP_ID,
            from_table=TableReference("non_spatial", "property_details"),
            select=["prop_id", "py_owner_name"],
            filters=[Filter(column="prop_id", operator="=", value=252634)],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert is_valid
        assert len(errors) == 0
    
    def test_invalid_schema(self):
        """Test validation catches invalid schema"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("invalid_schema", "property_details"),
            select=["prop_id"],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("schema" in str(e).lower() for e in errors)
    
    def test_invalid_table(self):
        """Test validation catches invalid table"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("non_spatial", "invalid_table"),
            select=["prop_id"],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("table" in str(e).lower() for e in errors)
    
    def test_invalid_column(self):
        """Test validation catches invalid column"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("non_spatial", "property_details"),
            select=["invalid_column"],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("column" in str(e).lower() for e in errors)
    
    def test_invalid_operator(self):
        """Test validation catches invalid operator"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("non_spatial", "property_details"),
            select=["prop_id"],
            filters=[Filter(column="prop_id", operator="INVALID_OP", value=123)],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("operator" in str(e).lower() for e in errors)
    
    def test_invalid_aggregate_function(self):
        """Test validation catches invalid aggregate function"""
        plan = QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference("non_spatial", "property_details"),
            aggregates=[Aggregate(fn="INVALID_FN", column="*")],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("aggregate" in str(e).lower() for e in errors)
    
    def test_count_star_valid(self):
        """Test COUNT(*) is valid"""
        plan = QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference("non_spatial", "property_details"),
            aggregates=[Aggregate(fn="COUNT", column="*")],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert is_valid
    
    def test_sum_star_invalid(self):
        """Test SUM(*) is invalid"""
        plan = QueryPlan(
            intent=IntentType.AGGREGATE,
            from_table=TableReference("non_spatial", "property_details"),
            aggregates=[Aggregate(fn="SUM", column="*")],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert any("Cannot use * with" in str(e) for e in errors)
    
    def test_limit_validation(self):
        """Test LIMIT is validated"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("non_spatial", "property_details"),
            select=["prop_id"],
            limit=500,  # Exceeds max of 100
        )
        
        is_valid, errors = self.validator.validate(plan)
        # Should be valid but have a warning
        assert any("limit" in str(e).lower() for e in errors)
    
    def test_multiple_errors_reported(self):
        """Test all errors are reported, not just first one"""
        plan = QueryPlan(
            intent=IntentType.SELECT,
            from_table=TableReference("invalid_schema", "invalid_table"),
            select=["invalid_column"],
            filters=[Filter(column="prop_id", operator="INVALID", value=123)],
        )
        
        is_valid, errors = self.validator.validate(plan)
        assert not is_valid
        assert len(errors) >= 3  # Multiple errors expected
    
    def test_validation_error_structure(self):
        """Test ValidationError has proper structure"""
        error = ValidationError("error", "table", "Test message")
        
        assert error.severity == "error"
        assert error.category == "table"
        assert error.message == "Test message"
        assert "error" in str(error).lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
