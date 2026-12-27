"""
Application Factory
==================
FastAPI application creation and configuration
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from app.core import brand
from app.core.config import settings
from app.core.database import close_database, get_database, init_database
from app.core.rate_limiting import setup_rate_limiting
from app.core.middleware import setup_cors_middleware, setup_logging_middleware
from app.core.routes import setup_routes, setup_additional_endpoints
from app.core.error_handlers import register_error_handlers
from app.core.logging_config import setup_logging, get_logger
from app.core.security import SecurityMiddleware, get_security_headers
from app.api.v1.endpoints.health import router as health_router
from app.modules.assistant import AssistantGate, remote_router as assistant_remote_router
import asyncio
import logging
import json
from bson import ObjectId
from datetime import datetime

# Import SSL configuration to initialize it
try:
    import ssl_config
except ImportError:
    pass


class CustomJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder to handle MongoDB ObjectId and datetime serialization"""
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def custom_jsonable_encoder(obj, _recursion_depth=0, max_depth=10):
    """Custom JSON encoder for FastAPI responses with recursion depth limit"""
    if _recursion_depth > max_depth:
        raise ValueError("Maximum recursion depth exceeded")

    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: custom_jsonable_encoder(v, _recursion_depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [custom_jsonable_encoder(item, _recursion_depth + 1) for item in obj]
    if hasattr(obj, '__dict__'):
        # Convert object to dict and then process
        return custom_jsonable_encoder(obj.__dict__, _recursion_depth + 1)
    return obj


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Initialize production-ready logging
    setup_logging(environment=settings.environment)
    logger = get_logger("core")
    from app.readiness import log_readiness
    await asyncio.to_thread(log_readiness, "api")   # what the marketing pipeline can do here (voice, LLM, ffmpeg, social...)

    # Startup
    try:
        await init_database()
    except Exception as e:
        logger.error(f"❌ Failed to connect to MongoDB: {e}")
        if settings.environment == "production":
            raise  # never serve production without its database: crash so the container restarts once Mongo is up
        logger.warning("⚠️ Continuing without a database (development only)")
    else:
        try:
            logger.info("🚀 MongoDB connected successfully")

            # Initialize database collections and indexes
            from app.utils.database_init import initialize_database
            await initialize_database()
            logger.info("📊 Database collections and indexes initialized")

            # Analytics service will be initialized when needed
            logger.info("📈 Analytics service ready")

            # Background loops. Each runs in one process only, however many processes start it (app/platform/leases.py).
            # With RUN_BACKGROUND_LOOPS=false the worker process runs them instead (python -m app.worker).
            if settings.run_background_loops:
                start_background_loops(app)
            else:
                logger.info("Background loops are left to the worker process (RUN_BACKGROUND_LOOPS=false)")

            from app.modules.tracking import stages, untouched
            await stages.split_lost(get_database())   # last: nothing else waits on these
            await untouched.back_to_new(get_database(), datetime.utcnow())
        except Exception as e:
            logger.error(f"❌ Startup step failed after the database connected: {e}")

    yield
    
    # Shutdown
    from app.worker import stop_loops
    await stop_loops(getattr(app.state, "loop_tasks", None) or {})  # each loop releases its runner lease before the database closes
    await close_database()
    logger.info("📊 Database connection closed")


def start_background_loops(app: FastAPI) -> None:
    """Start every background loop in this (API) process, each under its runner lease: the worker's own table
    (app/worker.py), so development and the RUN_BACKGROUND_LOOPS=true rollback run the same loops as the worker roles."""
    from app.worker import loops, start_loops
    app.state.loop_tasks = start_loops(loops())


def create_application() -> FastAPI:
    """Create and configure FastAPI application"""

    # Initialize production-ready logging
    setup_logging(environment=settings.environment)
    logger = get_logger("core")
    api_logger = get_logger("api")
    security_logger = get_logger("security")

    # Set specific loggers to DEBUG level
    for module in ['app.services.auth_service', 'app.repositories.user_repository', 'app.api.v1.endpoints.auth']:
        logging.getLogger(module).setLevel(logging.DEBUG)

    # Create FastAPI app with custom JSON encoder
    app = FastAPI(
        title=f"{brand.NAME} API",
        description="AI-powered real estate platform API",
        version="2.0.0",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
        lifespan=lifespan,
        default_response_class=JSONResponse,
    )
    
    # Override the default JSON encoder to handle ObjectId serialization
    from fastapi.encoders import jsonable_encoder
    import fastapi.encoders
    
    def custom_jsonable_encoder_wrapper(obj, **kwargs):
        return jsonable_encoder(custom_jsonable_encoder(obj), **kwargs)
    
    fastapi.encoders.jsonable_encoder = custom_jsonable_encoder_wrapper

    # Register error handlers first
    register_error_handlers(app)
    
    # Add security middleware
    app.add_middleware(SecurityMiddleware)
    
    # Setup components
    app = setup_rate_limiting(app)
    setup_cors_middleware(app)
    setup_logging_middleware(app, logger, api_logger, security_logger)
    setup_routes(app)
    setup_additional_endpoints(app)
    
    # Add health check endpoints
    app.include_router(health_router, prefix="/api/v1", tags=["health"])

    # the assistant as a remote MCP server for Claude on the web and the phone, at the site's root (/mcp, /oauth, /.well-known)
    app.include_router(assistant_remote_router, tags=["assistant-remote"])

    # outermost: the owner's assistant's key is checked, logged and turned into a short owner token before anything else
    # (app/modules/assistant/gate.py); a request without the key passes untouched
    app.add_middleware(AssistantGate)

    return app
