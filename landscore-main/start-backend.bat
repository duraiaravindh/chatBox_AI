@echo off
cd /d "c:\Users\durai\OneDrive\Desktop\ux\landscore-main\landscore-main\python_backend"
python -m uvicorn app.main:app --port 8000
