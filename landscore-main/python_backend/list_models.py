#!/usr/bin/env python
"""Check available OpenAI models"""
import sys
import os

sys.path.insert(0, 'C:\\Users\\durai\\OneDrive\\Desktop\\ux\\landscore-main\\landscore-main\\python_backend')
os.chdir('C:\\Users\\durai\\OneDrive\\Desktop\\ux\\landscore-main\\landscore-main\\python_backend')

try:
    from app.config import settings
    from openai import OpenAI
    
    api_key = settings.LLM_API_KEY
    client = OpenAI(api_key=api_key)
    
    print("\n=== Available OpenAI Models ===\n")
    try:
        models = client.models.list()
        gpt_models = [m for m in models if 'gpt' in m.id.lower()]
        
        if gpt_models:
            print("Available GPT models:")
            for model in sorted(gpt_models, key=lambda x: x.id):
                print(f"  ✓ {model.id}")
        else:
            print("No GPT models available")
            print("\nAll available models:")
            for model in models:
                print(f"  • {model.id}")
    except Exception as e:
        print(f"Error listing models: {e}")
        print("\nRecommended models to try:")
        print("  • gpt-4-turbo")
        print("  • gpt-4o")
        print("  • gpt-4o-mini")
        print("  • gpt-3.5-turbo")
    
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
