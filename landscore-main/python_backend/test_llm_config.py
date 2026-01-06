#!/usr/bin/env python
"""Test LLM API key configuration"""
import sys
import os

sys.path.insert(0, '/c/Users/durai/OneDrive/Desktop/ux/landscore-main/landscore-main/python_backend')
os.chdir('C:\\Users\\durai\\OneDrive\\Desktop\\ux\\landscore-main\\landscore-main\\python_backend')

try:
    from app.config import settings
    
    print("\n=== LLM Configuration Check ===\n")
    print(f"ENABLE_LLM: {settings.ENABLE_LLM}")
    print(f"LLM_PROVIDER: {settings.LLM_PROVIDER}")
    print(f"LLM_MODEL: {settings.LLM_MODEL}")
    
    if settings.ENABLE_LLM:
        api_key = settings.LLM_API_KEY
        if api_key:
            print(f"API Key: {api_key[:20]}...{api_key[-10:]}")
            print("✅ API Key configured\n")
            
            # Try to import LLM client
            try:
                if settings.LLM_PROVIDER == 'openai':
                    from openai import OpenAI
                    client = OpenAI(api_key=api_key)
                    print("✅ OpenAI client initialized successfully")
                    
                    # Test the API
                    print("\nTesting LLM API...")
                    response = client.chat.completions.create(
                        model=settings.LLM_MODEL,
                        messages=[
                            {"role": "user", "content": "Hello, just testing the API connection. Reply with 'OK'."}
                        ],
                        max_tokens=10,
                        temperature=0.7
                    )
                    print(f"✅ API Test Successful!")
                    print(f"Response: {response.choices[0].message.content}")
                else:
                    print(f"⚠️ Unsupported LLM provider: {settings.LLM_PROVIDER}")
            except ImportError as e:
                print(f"❌ Missing LLM library: {e}")
                print("Install with: pip install openai")
            except Exception as e:
                print(f"❌ LLM API Error: {e}")
                print("Check your API key and internet connection")
        else:
            print("❌ API Key not configured")
    else:
        print("⚠️ LLM is disabled (ENABLE_LLM=false)")
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
