"""
main.py - FastAPI Application (PRODUCTION-READY)

Main entry point for the landscore API.
This is a THIN API LAYER that only handles HTTP concerns.

All business logic is delegated to orchestrator.py

Routes:
  POST /api/ai/query - Main AI query endpoint
  GET /health - Health check
  GET / - Root redirect to documentation

Environment:
  - DATABASE_URL: PostgreSQL connection string
  - MAX_QUERY_LIMIT: Maximum rows to return (default 100)
  - DEBUG: Enable debug mode
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.config import settings
from app.models import (
    AIQueryRequest,
    AIQueryResponse,
    HealthCheckResponse,
)
from app.orchestrator import orchestrate_query
from app.db import (
    init_sync_pool,
    close_sync_pool,
    check_sync_connection,
)
from app.errors import (
    AppError,
    ValidationError,
    DatabaseError,
    RateLimitExceededError,
)
from app.rate_limiting import check_rate_limit

# ============================================================================
# LOGGING SETUP
# ============================================================================

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ============================================================================
# LIFESPAN EVENTS (Startup/Shutdown)
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handle startup and shutdown events.
    
    Startup:
      - Initialize database connection pool
      - Check database connectivity
    
    Shutdown:
      - Close database connections
      - Cleanup resources
    """
    
    # Startup
    try:
        logger.info("🚀 Starting landscore AI API...")
        try:
            init_sync_pool()
            is_healthy = check_sync_connection()
            if is_healthy:
                logger.info("✓ Database connection successful")
            else:
                logger.warning("⚠ Database connection check failed - will retry on first request")
        except Exception as db_error:
            logger.error(f"❌ CRITICAL: Database initialization failed: {db_error}")
            logger.error("The API requires a working database connection to function.")
            raise  # Re-raise to prevent app startup
        logger.info("✓ Startup complete")
    except Exception as e:
        logger.error(f"✗ Startup failed: {e}")
        raise
    
    yield  # Application runs here
    
    # Shutdown
    try:
        logger.info("🛑 Shutting down landscore AI API...")
        close_sync_pool()
        logger.info("✓ Shutdown complete")
    except Exception as e:
        logger.error(f"✗ Shutdown error: {e}")


# ============================================================================
# FASTAPI APP SETUP
# ============================================================================

app = FastAPI(
    title="Landscore AI API",
    description="AI-powered geographic land data query engine",
    version="1.0.0",
    lifespan=lifespan,
)

# Add CORS middleware if enabled
if settings.ENABLE_CORS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

# ============================================================================
# MIDDLEWARE
# ============================================================================

@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Log all incoming requests with timing.
    
    WHY: Provides visibility into API usage and performance.
    """
    import time
    start_time = time.time()
    
    response = await call_next(request)
    
    process_time = (time.time() - start_time) * 1000
    logger.info(
        f"{request.method} {request.url.path} - "
        f"Status {response.status_code} - {process_time:.2f}ms"
    )
    
    return response


@app.middleware("http")
async def error_handler(request: Request, call_next):
    """
    Catch and format application errors consistently.
    
    WHY: Provides uniform error responses across all endpoints.
    
    SECURITY:
      - Generic error messages in production (no schema leakage)
      - Detailed errors only in DEBUG mode
      - Rate limit errors special handling
    """
    try:
        return await call_next(request)
    except RateLimitExceededError as e:
        logger.warning(f"Rate limit exceeded from {request.client.host}")
        return JSONResponse(
            status_code=e.status_code,
            content=e.to_dict()
        )
    except AppError as e:
        logger.warning(f"{e.code}: {e.message}")
        return JSONResponse(
            status_code=e.status_code,
            content=e.to_dict()
        )
    except Exception as e:
        logger.error(f"Unhandled error: {e}", exc_info=True)
        error_response = {
            "error": "An error occurred" if not settings.DEBUG else str(e),
            "code": "INTERNAL_ERROR"
        }
        return JSONResponse(
            status_code=500,
            content=error_response
        )


# ============================================================================
# ROUTES
# ============================================================================

@app.get("/", tags=["root"])
async def root():
    """Redirect to API documentation."""
    return RedirectResponse(url="/docs")


@app.get("/health", response_model=HealthCheckResponse, tags=["health"])
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        HealthCheckResponse with status, database, and version info
    """
    try:
        is_healthy = check_sync_connection()
        return HealthCheckResponse(
            status="healthy" if is_healthy else "degraded",
            database="connected" if is_healthy else "disconnected",
            version="1.0.0"
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return HealthCheckResponse(
            status="unhealthy",
            database="error",
            version="1.0.0"
        )


@app.post("/api/ai/query", response_model=AIQueryResponse, tags=["ai"])
async def ai_query(request: AIQueryRequest, client_request: Request, debug: bool = False) -> AIQueryResponse:
    """
    Main AI query endpoint (THIN LAYER).
    
    This endpoint ONLY handles HTTP concerns:
      - Validate request body
      - Rate limit check (DDoS protection)
      - Call orchestrator
      - Return response
    
    ALL business logic is in orchestrator.py:
      - Intent detection
      - SQL generation
      - Query execution
      - Result formatting
    
    Args:
        request: AIQueryRequest with user message
        client_request: FastAPI Request object (for rate limiting)
        debug: Query parameter (?debug=true) to include execution trace (DEV-ONLY)
    
    Returns:
        AIQueryResponse with results or error
        Trace is included ONLY when debug=true
        
    WHY this is thin:
      - Separation of concerns (HTTP vs business logic)
      - Easier testing (orchestrator can be tested independently)
      - Better error handling (orchestrator handles domain errors)
      
    SECURITY:
      - Rate limit checked before processing (early rejection)
      - Debug flag restricted in production
    """
    # SECURITY: Check rate limit first (before expensive processing)
    client_ip = client_request.client.host if client_request.client else "unknown"
    check_rate_limit(client_ip)
    
    # Set debug flag in request if passed as query parameter
    # SECURITY: Restrict debug mode in production
    request.debug = debug and settings.DEBUG
    
    # Delegate EVERYTHING to orchestrator
    return orchestrate_query(request)


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle FastAPI HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "code": "HTTP_ERROR"
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "code": "SERVER_ERROR"
        }
    )


# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        reload=settings.DEBUG,
        log_level="info" if not settings.DEBUG else "debug"
    )
