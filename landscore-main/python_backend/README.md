# Landscore Python FastAPI Backend

**Production-grade AI query engine for geographic land data**

- 🚀 **FastAPI** - Modern async Python web framework
- 🧠 **Intent-based Query Planning** - AI understanding of natural language queries
- 🔒 **Security-First Design** - Allowlists, parameterized queries, SQL injection prevention
- 📊 **PostGIS Integration** - Spatial queries with ST_Within, ST_Intersects
- 🗄️ **Connection Pooling** - Efficient database resource management
- 📈 **Production Ready** - Logging, error handling, health checks

## Quick Start

### 1. Prerequisites

- Python 3.11+
- PostgreSQL 13+ with PostGIS
- pip or poetry

### 2. Installation

```bash
# Clone repository
cd python_backend

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env

# Edit .env with your database credentials
# DB_HOST=your_postgres_host
# DB_NAME=landscore
# DB_USER=your_user
# DB_PASSWORD=your_password
```

### 3. Database Setup

```bash
# Create PostgreSQL database
createdb landscore

# Enable PostGIS extension
psql -d landscore -c "CREATE EXTENSION IF NOT EXISTS postgis;"

# Load schema (if schema.sql exists)
psql -d landscore -f data/schema.sql

# Create tables (use SQL from documentation)
# See ../ARCHITECTURE.md for schema details
```

### 4. Run Server

```bash
# Development (with auto-reload)
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Server runs at: http://localhost:8000
API Docs: http://localhost:8000/docs (Swagger UI)
Health Check: http://localhost:8000/health

## Project Structure

```
python_backend/
├── app/
│   ├── __init__.py          # Package initialization
│   ├── main.py              # FastAPI application & routes
│   ├── config.py            # Configuration management (environment variables)
│   ├── models.py            # Pydantic data models
│   ├── planner.py           # Intent detection (NLP pattern matching)
│   ├── sql_builder.py       # SQL generation (safe, parameterized)
│   ├── db.py                # Database connection pooling
│   ├── allowlists.py        # Security allowlists (schemas, tables, columns)
│   ├── utils.py             # Utility functions (validation, formatting)
│   └── llm/                 # Optional LLM integration
│       ├── __init__.py
│       ├── normalizer.py    # Intent normalization (optional)
│       └── explainer.py     # Result explanation (optional)
├── requirements.txt         # Python package dependencies
├── .env.example            # Environment configuration template
├── .env                    # Actual configuration (NOT committed)
└── README.md               # This file
```

## API Endpoints

### POST /api/ai/query

Main endpoint for AI-powered queries.

**Request:**

```json
{
  "message": "How many properties in Denver?"
}
```

**Response (Success):**

```json
{
  "success": true,
  "data": {
    "rows": [{ "count": 12345 }],
    "row_count": 1,
    "limited": false
  },
  "query_info": {
    "intent": "aggregate",
    "table": "property_details",
    "rows_returned": 1,
    "execution_time_ms": 45.23
  }
}
```

**Response (Error):**

```json
{
  "success": false,
  "error": "Could not understand query. Try asking for properties by ID, city, or zipcode.",
  "query_info": {
    "intent": "unknown",
    "table": "",
    "rows_returned": 0,
    "execution_time_ms": 12.5
  }
}
```

### GET /health

Health check endpoint.

**Response:**

```json
{
  "status": "healthy",
  "database": "connected",
  "version": "1.0.0"
}
```

## Query Types & Examples

The planner supports 7 intent types:

### 1. PROP_ID - Direct Property Lookup

```
"Property 12345"
"prop id: 50001"
"find property 12345"
```

### 2. AGGREGATE - Statistics

```
"How many properties?"
"Count all properties in Denver"
"Average market value"
"Total assessed value"
```

### 3. SPATIAL_PARCELS_IN_ZIPCODE - Geographic Filter

```
"Properties in 80202"
"Parcels in zip code 80202"
```

### 4. SPATIAL_PARCELS_IN_JURISDICTION - City Filter

```
"Properties in Denver"
"Parcels in Denver"
```

### 5. SPATIAL_PARCELS_INTERSECT_WATER - Water Features

```
"Properties intersecting water"
"Parcels near waterbodies"
```

### 6. SPATIAL_OWNERS_IN_JURISDICTION - Owner Lookup

```
"Who owns properties in Denver?"
"Owners in jurisdiction Denver"
```

### 7. SELECT - Generic Lookup

```
"Show properties"
"Find land parcels"
"Display property details"
```

## Architecture

### Query Pipeline

1. **User Message** → "How many properties in Denver?"
2. **Intent Detection** (planner.py) → `AGGREGATE` intent
3. **Query Plan** (models.py) → QueryPlan object
4. **SQL Generation** (sql_builder.py) → `SELECT COUNT(*) FROM non_spatial.property_details WHERE ...`
5. **Database Execution** (db.py) → Execute with parameters
6. **Response Formatting** (main.py) → AIQueryResponse with results

### Security Layers

1. **Allowlists** (allowlists.py)
   - Schemas: spatial, non_spatial, public
   - Tables: 9 total with explicit column sets
   - Joins: Predefined allowed table pairs
   - Spatial functions: ST_Within, ST_Intersects only

2. **Parameterization** (sql_builder.py)
   - All user values in params array
   - Column/table/schema names validated
   - No string concatenation in SQL

3. **Hard Limits** (models.py)
   - Maximum 100 rows returned
   - Query timeout (configurable)
   - No SELECT \* (explicit columns only)

### Data Models

**QueryPlan** - What to query

```python
{
    "intent": "aggregate",
    "from_table": {"schema_name": "non_spatial", "table_name": "property_details"},
    "select": [],
    "aggregates": [{"fn": "COUNT", "column": "*", "alias": "total"}],
    "filters": [],
    "limit": 100
}
```

**SQLQuery** - How to query (generated)

```python
{
    "sql": "SELECT COUNT(*) AS total FROM \"non_spatial\".\"property_details\" LIMIT 100",
    "params": []
}
```

## Configuration

### Environment Variables

```env
# Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=landscore
DB_USER=landscore
DB_PASSWORD=secure_password
DB_POOL_SIZE=10

# Server
SERVER_HOST=0.0.0.0
SERVER_PORT=8000
DEBUG=false

# Security
MAX_QUERY_LIMIT=100
ENABLE_CORS=true
CORS_ORIGINS=http://localhost:5173

# Optional LLM
ENABLE_LLM=false
LLM_PROVIDER=openai
LLM_API_KEY=...
```

See `.env.example` for all options.

## Database Schema

### Spatial Schema

- **parcels** - Land parcels with geometry
- **jurisdiction** - City boundaries with geometry
- **waterbodies** - Water bodies with geometry
- **zipcode** - Zip codes with geometry

### Non-Spatial Schema

- **property_details** - Property records (owner, address, values)
- **land_details** - Land characteristics (size, type, agricultural info)

### Public Schema

- **spatial_ref_sys** - PostGIS reference systems

## Testing

### Manual Tests

```bash
# Test health check
curl http://localhost:8000/health

# Test query
curl -X POST http://localhost:8000/api/ai/query \
  -H "Content-Type: application/json" \
  -d '{"message": "How many properties?"}'

# Test with specific property
curl -X POST http://localhost:8000/api/ai/query \
  -H "Content-Type: application/json" \
  -d '{"message": "Property 12345"}'

# Test spatial query
curl -X POST http://localhost:8000/api/ai/query \
  -H "Content-Type: application/json" \
  -d '{"message": "Properties in Denver"}'
```

### Automated Tests (TODO)

```bash
pytest tests/
```

## Performance & Monitoring

### Logging

All operations logged to stdout with:

- Timestamp
- Log level (INFO, WARNING, ERROR, DEBUG)
- Component (planner, sql_builder, db, main)
- Execution time in milliseconds

### Metrics

Each response includes execution time:

```json
{
  "execution_time_ms": 45.23,
  "rows_returned": 100,
  "limited": true
}
```

### Connection Pooling

- Min connections: 1
- Max connections: 10 (configurable via DB_POOL_SIZE)
- Automatic reuse and cleanup

## Production Deployment

### Environment Variables

Create `.env` file (never commit):

```env
DB_HOST=prod-postgres.example.com
DB_PORT=5432
DB_NAME=landscore_prod
DB_USER=prod_user
DB_PASSWORD=very_secure_password
DB_POOL_SIZE=20
SERVER_PORT=8000
DEBUG=false
ENABLE_CORS=true
CORS_ORIGINS=https://yourdomain.com
MAX_QUERY_LIMIT=100
```

### Run with Production Server

```bash
# With Gunicorn (recommended)
gunicorn app.main:app -w 4 -b 0.0.0.0:8000 -k uvicorn.workers.UvicornWorker

# With Docker
docker build -t landscore-api .
docker run -p 8000:8000 --env-file .env landscore-api
```

### Monitoring

- Health check endpoint: `/health`
- Log aggregation: Configure stdout logging
- Error tracking: Review logs for DATABASE_ERROR, VALIDATION_ERROR
- Performance: Monitor execution_time_ms in response

## Development

### Code Structure

- **planner.py** - Edit regex patterns to improve intent detection
- **sql_builder.py** - Modify builders to support new query types
- **allowlists.py** - Add tables/columns as database schema changes
- **config.py** - Add configuration options as needed

### Adding New Intent Type

1. Add to IntentType enum in models.py
2. Add regex patterns in planner.py
3. Add builder method in sql_builder.py
4. Test with POST /api/ai/query

### Adding New Table

1. Add to ALLOWED_TABLES in allowlists.py
2. Update patterns in planner.py if needed
3. Test with queries

## Troubleshooting

### Database Connection Error

```
Error: could not connect to server
```

**Solution:**

- Check DB_HOST, DB_PORT, DB_NAME in .env
- Verify PostgreSQL is running: `psql -l`
- Check credentials: `psql -U landscore -d landscore`

### Query Returns No Results

**Check:**

1. Intent detection: Verify from query_info.intent
2. SQL syntax: Enable DEBUG=true, check logs
3. Table allowlist: Verify table in ALLOWED_TABLES
4. Column names: Ensure columns match exact schema names

### Slow Queries

**Check:**

1. Database indexes on spatial columns
2. Query timeout: Increase if needed
3. Connection pool size: Increase DB_POOL_SIZE
4. Enable query logging: DEBUG=true

## Optional: LLM Integration

### Enable LLM

```env
ENABLE_LLM=true
LLM_PROVIDER=openai
LLM_MODEL=gpt-4
LLM_API_KEY=sk-...
```

### LLM Features

1. **Intent Normalization** - Improve intent detection using LLM
2. **Result Explanation** - Generate natural language explanation of results

### Implementation

See `app/llm/normalizer.py` and `app/llm/explainer.py` for details.

**Important:** LLM NEVER generates SQL, never accesses database directly.

## Contributing

1. Fork repository
2. Create feature branch: `git checkout -b feature/my-feature`
3. Make changes with tests
4. Commit: `git commit -am 'Add new feature'`
5. Push: `git push origin feature/my-feature`
6. Create pull request

## License

Apache 2.0

## Support

- Documentation: See parent directory README
- Issues: GitHub Issues
- Email: support@landscore.com

---

**Version 1.0.0** - January 2024
