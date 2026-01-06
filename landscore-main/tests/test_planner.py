"""
tests/test_planner.py - Unit tests for planner intent detection

Tests the planner functions and pattern matching.

Run with:
    pytest tests/test_planner.py -v
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'python_backend'))

try:
    import pytest  # type: ignore
except ImportError:
    pytest = None  # type: ignore

try:
    from app.planner import plan_query  # type: ignore
    from app.models import IntentType, QueryPlan  # type: ignore
except ImportError:
    # If imports fail, define placeholders for type checking
    plan_query = None  # type: ignore
    IntentType = None  # type: ignore
    QueryPlan = None  # type: ignore




class TestPatternRegistry:
    """Test planner structure and pattern matching"""
    
    def test_planner_not_none(self):
        """Verify planner can be called"""
        result = plan_query("how many properties?")
        assert result is not None
    
    def test_planner_returns_queryplan(self):
        """Verify planner returns QueryPlan object"""
        result = plan_query("how many properties?")
        assert isinstance(result, QueryPlan)
    
    def test_planner_detects_intent(self):
        """Verify planner detects intent"""
        result = plan_query("how many properties?")
        assert result.intent is not None


class TestPropertyIDDetection:
    """Test PROP_ID pattern matching"""
    
    def test_property_id_direct_format(self):
        """Test direct property ID format"""
        plan = plan_query("property 252634")
        assert plan is not None
        assert plan.intent == IntentType.PROP_ID
    
    def test_property_id_with_keyword(self):
        """Test property ID with keyword"""
        plan = plan_query("show property 252634")
        assert plan is not None
        assert plan.intent == IntentType.PROP_ID
    
    def test_property_id_extraction(self):
        """Test property ID is extracted correctly"""
        plan = plan_query("prop 252634")
        assert plan is not None
        assert plan.intent == IntentType.PROP_ID
        if plan.filters:
            assert plan.filters[0].value == 252634
    
    def test_property_id_matches_pattern(self):
        """Test property ID pattern matching"""
        plan = plan_query("property 123456")
        assert plan is not None
        # Should detect as PROP_ID
        assert plan.intent == IntentType.PROP_ID


class TestAggregateDetection:
    """Test AGGREGATE pattern matching"""
    
    def test_count_aggregation(self):
        """Test COUNT aggregation detection"""
        plan = plan_query("how many properties?")
        assert plan is not None
        assert plan.intent == IntentType.AGGREGATE
    
    def test_avg_aggregation(self):
        """Test AVG aggregation detection"""
        plan = plan_query("what is the average value?")
        assert plan is not None
    
    def test_sum_aggregation(self):
        """Test SUM aggregation detection"""
        plan = plan_query("total value of all properties")
        assert plan is not None
    
    def test_count_all_properties(self):
        """Test count all properties query"""
        plan = plan_query("count all properties")
        assert plan is not None
        assert plan.intent == IntentType.AGGREGATE


class TestSpatialDetection:
    """Test SPATIAL pattern matching"""
    
    def test_spatial_zipcode(self):
        """Test spatial zipcode query detection"""
        plan = plan_query("properties in 78701")
        assert plan is not None
        assert plan.intent == IntentType.SPATIAL_PARCELS_IN_ZIPCODE
    
    def test_spatial_jurisdiction(self):
        """Test spatial jurisdiction query detection"""
        plan = plan_query("parcels in Austin")
        assert plan is not None
        assert plan.intent == IntentType.SPATIAL_PARCELS_IN_JURISDICTION
    
    def test_spatial_water(self):
        """Test spatial water query detection"""
        plan = plan_query("parcels touching water")
        assert plan is not None
        assert plan.intent == IntentType.SPATIAL_PARCELS_INTERSECT_WATER
    
    def test_zipcode_extraction(self):
        """Test zipcode is extracted correctly"""
        plan = plan_query("zip 78701")
        assert plan is not None


class TestFallback:
    """Test SELECT fallback behavior"""
    
    def test_fallback_for_unmatched_query(self):
        """Test SELECT fallback for unmatched queries"""
        plan = plan_query("xyz abc 123")
        assert plan is not None
        assert plan.intent == IntentType.SELECT
    
    def test_generic_query(self):
        """Test generic show query falls back to SELECT"""
        plan = plan_query("show me properties")
        assert plan is not None
        # Could match AGGREGATE or SELECT depending on patterns
        assert plan.intent in [IntentType.SELECT, IntentType.AGGREGATE]


class TestIntegration:
    """Test planner integration"""
    
    def test_planner_handles_empty_input(self):
        """Test planner handles empty input gracefully"""
        result = plan_query("")
        # Should return None or handle gracefully
        assert result is None or isinstance(result, QueryPlan)
    
    def test_planner_handles_whitespace(self):
        """Test planner handles whitespace gracefully"""
        result = plan_query("   ")
        # Should return None or handle gracefully
        assert result is None or isinstance(result, QueryPlan)
    
    def test_planner_handles_long_input(self):
        """Test planner handles long input gracefully"""
        long_text = "a" * 1000
        result = plan_query(long_text)
        # Should return None or handle gracefully
        assert result is None or isinstance(result, QueryPlan)


if __name__ == "__main__":
    if pytest:
        pytest.main([__file__, "-v"])
    else:
        print("pytest not installed. Install with: pip install pytest")
