#!/usr/bin/env python
"""
Direct API test - bypass HTTP layer to test orchestrator directly
"""
import sys
import os

# Add backend to path
sys.path.insert(0, r'C:\Users\durai\OneDrive\Desktop\ux\landscore-main\landscore-main\python_backend')

# Set env var for .env file
os.chdir(r'C:\Users\durai\OneDrive\Desktop\ux\landscore-main\landscore-main\python_backend')

try:
    from app.orchestrator import orchestrate_query
    from app.models import AIQueryRequest
    
    # Test query
    request = AIQueryRequest(query="How many properties are there?")
    
    print("\n=== Testing Orchestrator Directly ===\n")
    print(f"Query: {request.query}\n")
    
    result = orchestrate_query(request)
    
    print(f"Success: {result.success}")
    print(f"Error: {result.error}")
    print(f"Intent: {result.metadata.get('intent') if result.metadata else 'N/A'}")
    print(f"Data rows: {len(result.data) if result.data else 0}")
    
    if result.data:
        print(f"Sample data: {result.data[0] if result.data else 'None'}")
    
    if result.error:
        print(f"\n❌ ERROR DETAILS: {result.error}")
        
except Exception as e:
    import traceback
    print(f"\n❌ Exception: {e}")
    print("\nFull traceback:")
    traceback.print_exc()
