"""
Landscore Python Backend - Development & Testing Guide

This file contains helper scripts and instructions for development.
"""

# ============================================================================

# QUICK START

# ============================================================================

## 1. Install Dependencies

pip install -r requirements.txt

## 2. Setup Environment

cp .env.example .env

# Edit .env with your database credentials

## 3. Initialize Database

createdb landscore
psql -d landscore -c "CREATE EXTENSION IF NOT EXISTS postgis;"

## 4. Run Server

python -m uvicorn app.main:app --reload

## 5. Test API

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "How many properties?"}'

# ============================================================================

# DEVELOPMENT COMMANDS

# ============================================================================

# Start dev server with auto-reload

python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Check for errors

python -m py_compile app/\*.py

# Format code (requires black)

black app/

# Lint code (requires flake8)

flake8 app/

# Type check (requires mypy)

mypy app/

# Run tests (requires pytest)

pytest tests/ -v

# View API documentation

# Open: http://localhost:8000/docs

# ============================================================================

# TEST QUERIES

# ============================================================================

## Health Check

curl http://localhost:8000/health

## Direct Property ID

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Property 12345"}'

## Aggregate (COUNT)

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "How many properties in the database?"}'

## Aggregate (AVERAGE)

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Average market value of properties"}'

## Spatial - Zipcode

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Properties in zip code 80202"}'

## Spatial - Jurisdiction

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Properties in Denver"}'

## Spatial - Water

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Parcels intersecting water"}'

## Spatial - Owners

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Who owns properties in Denver?"}'

## Generic Select

curl -X POST http://localhost:8000/api/ai/query \
 -H "Content-Type: application/json" \
 -d '{"message": "Show properties"}'

# ============================================================================

# TROUBLESHOOTING

# ============================================================================

# Check database connection

python -c "from app.db import check_sync_connection; print(check_sync_connection())"

# Test intent detection

python -c "from app.planner import plan_query; print(plan_query('Property 12345'))"

# Test SQL generation

python -c "
from app.planner import plan_query
from app.sql_builder import build_sql
plan = plan_query('How many properties?')
if plan:
query = build_sql(plan)
print(query.sql)
print(query.params)
"

# Enable debug logging

DEBUG=true python -m uvicorn app.main:app --reload

# View PostgreSQL schema

psql -d landscore -c "\\dt spatial._"
psql -d landscore -c "\\dt non_spatial._"

# ============================================================================

# DEPLOYMENT

# ============================================================================

# Production environment variables

export DB_HOST=your_prod_host
export DB_PORT=5432
export DB_NAME=landscore
export DB_USER=landscore_user
export DB_PASSWORD=secure_password
export SERVER_PORT=8000
export DEBUG=false
export ENABLE_CORS=true
export CORS_ORIGINS=https://yourdomain.com

# Run with Gunicorn (production)

gunicorn app.main:app -w 4 -b 0.0.0.0:8000 -k uvicorn.workers.UvicornWorker

# Run with Docker

docker build -t landscore-api:latest .
docker run -p 8000:8000 --env-file .env landscore-api:latest

# Monitor logs

docker logs -f landscore-api

# ============================================================================

# FILE STRUCTURE

# ============================================================================

python_backend/
├── app/
│ ├── **init**.py # Package init
│ ├── main.py # FastAPI app & routes
│ ├── config.py # Configuration (environment)
│ ├── models.py # Pydantic models
│ ├── planner.py # Intent detection
│ ├── sql_builder.py # SQL generation
│ ├── db.py # Database connection pooling
│ ├── allowlists.py # Security allowlists
│ ├── utils.py # Utilities
│ └── llm/ # Optional LLM integration
│ ├── **init**.py
│ ├── normalizer.py # Intent normalization
│ └── explainer.py # Result explanation
├── requirements.txt # Python dependencies
├── .env.example # Config template
├── .env # Actual config (not committed)
└── README.md # Documentation
"""
