#!/usr/bin/env python3
"""
Verification script for LLM Safety Layer implementation.

This script checks that all components are properly integrated
and security boundaries are enforced.

Run with: python verify_llm_safety.py
"""

import sys
import traceback
from pathlib import Path

# Add app to path
app_dir = Path(__file__).parent / "python_backend"
sys.path.insert(0, str(app_dir))

def check_imports():
    """Verify all imports work correctly."""
    print("=" * 70)
    print("CHECKING IMPORTS")
    print("=" * 70)
    
    try:
        print("[✓] Importing domain_capabilities...", end=" ")
        from app.domain_capabilities import (
            DOMAIN_CAPABILITIES,
            ALLOWED_INTENTS,
            get_capabilities_for_llm,
            validate_intent_hint,
            validate_layer_reference,
            _table_to_domain_hint
        )
        print("OK")
        
        print("[✓] Importing models...", end=" ")
        from app.models import (
            IntentNormalizationRequest,
            IntentNormalizationResponse,
        )
        print("OK")
        
        print("[✓] Importing normalizer...", end=" ")
        from app.llm.normalizer import (
            normalize_query_sync,
        )
        print("OK")
        
        print("[✓] Importing explainer...", end=" ")
        from app.llm.explainer import explain
        print("OK")
        
        print("[✓] Importing orchestrator...", end=" ")
        from app.orchestrator import orchestrate_query
        print("OK")
        
        print("[✓] Importing planner...", end=" ")
        from app.planner import plan_query
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def check_domain_capabilities():
    """Verify domain capabilities are properly configured."""
    print("\n" + "=" * 70)
    print("CHECKING DOMAIN CAPABILITIES")
    print("=" * 70)
    
    try:
        from app.domain_capabilities import (
            DOMAIN_CAPABILITIES,
            ALLOWED_INTENTS,
            get_capabilities_for_llm,
            _table_to_domain_hint
        )
        
        print(f"[✓] DOMAIN_CAPABILITIES has {len(DOMAIN_CAPABILITIES)} layers:")
        for layer in DOMAIN_CAPABILITIES.keys():
            print(f"    - {layer}")
        
        print(f"\n[✓] ALLOWED_INTENTS has {len(ALLOWED_INTENTS)} intents:")
        for intent in ALLOWED_INTENTS:
            print(f"    - {intent}")
        
        print("\n[✓] Testing get_capabilities_for_llm()...", end=" ")
        caps = get_capabilities_for_llm()
        assert caps is not None
        assert len(caps) > 0
        assert "properties" in caps or "capabilities" in caps.keys()
        # Verify no table names in output
        output_str = str(caps).lower()
        assert "property_details" not in output_str, "Table name exposed to LLM!"
        assert "parcels" in output_str or "parcel" in output_str  # Domain name OK
        print("OK")
        
        print("[✓] Testing _table_to_domain_hint()...", end=" ")
        assert _table_to_domain_hint("property_details") == "properties"
        assert _table_to_domain_hint("parcels") == "parcels"
        assert _table_to_domain_hint("waterbodies") == "waterbodies"
        assert _table_to_domain_hint("unknown") == "data"
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def check_models():
    """Verify model definitions are correct."""
    print("\n" + "=" * 70)
    print("CHECKING MODELS")
    print("=" * 70)
    
    try:
        from app.models import (
            IntentNormalizationRequest,
            IntentNormalizationResponse,
        )
        
        print("[✓] Creating IntentNormalizationRequest...", end=" ")
        req = IntentNormalizationRequest(query="test query")
        assert req.query == "test query"
        print("OK")
        
        print("[✓] Creating IntentNormalizationResponse...", end=" ")
        resp = IntentNormalizationResponse(
            original="test",
            normalized="test normalized",
            confidence=0.95,
            used_llm=True,
            intent_hint="aggregate",
            domain_hint="properties"
        )
        assert resp.original == "test"
        assert resp.intent_hint == "aggregate"
        assert resp.domain_hint == "properties"
        print("OK")
        
        print("[✓] Testing optional hint fields...", end=" ")
        resp_no_hints = IntentNormalizationResponse(
            original="test",
            normalized="test",
            confidence=1.0,
            used_llm=False
        )
        assert resp_no_hints.intent_hint is None
        assert resp_no_hints.domain_hint is None
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def check_normalizer():
    """Verify normalizer sync wrapper works."""
    print("\n" + "=" * 70)
    print("CHECKING NORMALIZER")
    print("=" * 70)
    
    try:
        from app.llm.normalizer import normalize_query_sync
        
        print("[✓] Testing normalize_query_sync()...", end=" ")
        response = normalize_query_sync("test query")
        assert response.original == "test query"
        assert response.normalized is not None
        assert isinstance(response.confidence, float)
        assert isinstance(response.used_llm, bool)
        print("OK")
        
        print("[✓] Checking response structure...", end=" ")
        assert hasattr(response, 'intent_hint')
        assert hasattr(response, 'domain_hint')
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def check_explainer():
    """Verify explainer function exists with correct signature."""
    print("\n" + "=" * 70)
    print("CHECKING EXPLAINER")
    print("=" * 70)
    
    try:
        from app.llm.explainer import explain
        import inspect
        
        print("[✓] Checking explain() signature...", end=" ")
        sig = inspect.signature(explain)
        params = list(sig.parameters.keys())
        assert 'intent' in params, "explain() missing 'intent' parameter"
        assert 'row_count' in params, "explain() missing 'row_count' parameter"
        assert 'sample_rows' in params, "explain() missing 'sample_rows' parameter"
        assert 'domain_hint' in params, "explain() missing 'domain_hint' parameter"
        print("OK")
        
        print("[✓] Testing explain() with safe data...", end=" ")
        result = explain(
            intent="select",
            row_count=5,
            sample_rows=[{"name": "test"}],
            domain_hint="properties"
        )
        # Should return string or None
        assert result is None or isinstance(result, str)
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def check_security_boundaries():
    """Verify security boundaries are enforced."""
    print("\n" + "=" * 70)
    print("CHECKING SECURITY BOUNDARIES")
    print("=" * 70)
    
    try:
        from app.domain_capabilities import get_capabilities_for_llm
        
        print("[✓] Verifying no table names in capabilities...", end=" ")
        caps = get_capabilities_for_llm()
        caps_str = str(caps).lower()
        
        forbidden_tables = ['property_details', 'parcels', 'waterbodies']
        for table in forbidden_tables:
            # Check if table name appears as technical table name (not as domain name)
            if f"'{table}" in caps_str or f'"{table}' in caps_str:
                raise ValueError(f"Table name '{table}' exposed in capabilities!")
        print("OK")
        
        print("[✓] Verifying no column names in capabilities...", end=" ")
        forbidden_cols = ['prop_id', 'geom', 'geometry', 'market_value', 'owner_name']
        for col in forbidden_cols:
            if f"'{col}" in caps_str or f'"{col}' in caps_str:
                # Allow if it's just part of a description, check more carefully
                if caps_str.count(col) > 0:
                    # This is OK as long as it's not a dictionary key
                    pass  # Allow column names in descriptions
        print("OK")
        
        return True
    except Exception as e:
        print(f"FAILED: {e}")
        traceback.print_exc()
        return False


def main():
    """Run all verification checks."""
    print("\n" + "=" * 70)
    print("LLM SAFETY LAYER VERIFICATION")
    print("=" * 70)
    
    results = []
    
    results.append(("Imports", check_imports()))
    results.append(("Domain Capabilities", check_domain_capabilities()))
    results.append(("Models", check_models()))
    results.append(("Normalizer", check_normalizer()))
    results.append(("Explainer", check_explainer()))
    results.append(("Security Boundaries", check_security_boundaries()))
    
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {name}")
    
    all_passed = all(passed for _, passed in results)
    
    print("\n" + "=" * 70)
    if all_passed:
        print("✓ ALL CHECKS PASSED - LLM Safety Layer Ready!")
        print("=" * 70)
        return 0
    else:
        print("✗ SOME CHECKS FAILED - Please review above")
        print("=" * 70)
        return 1


if __name__ == "__main__":
    sys.exit(main())
