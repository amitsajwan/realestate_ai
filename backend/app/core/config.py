from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional, List
import os
import json
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    # =============================================================================
    # APPLICATION SETTINGS
    # =============================================================================
    app_name: str = "Avasetu"  # same as the brand name (app/core/brand.py)
    app_version: str = "1.0.0"
    debug: bool = False
    environment: str = "development"
    # RUN_BACKGROUND_LOOPS: the API process starts the background loops (engage, newsroom, calendar, listing reels).
    # Set false where `python -m app.worker` runs them (deploy/gcp/docker-compose.yml). Leases keep it safe if both run.
    run_background_loops: bool = True
    # areastats.sheets: property-site price sheets read by MahaRERA number (free, robots.txt-allowed reads, 2 s apart). PRICE_SHEETS=false stops it
    price_sheets: bool = True
    # propertyfacts.brochure_autocheck: a newly read brochure's plans, pictures and facts are ticked, kept off or left for a person
    # by the checks a person makes (owner, 2026-12-29). BROCHURE_AUTOCHECK=false leaves every item for a person, as before
    brochure_autocheck: bool = True
    # the media container's worker role (deploy/gcp/docker-compose.yml): "media" draws reels on the VM, "dispatch" only starts
    # the Cloud Run renderer. The system watch expects the loops of the roles that run (app.worker.deployed_intervals).
    media_role: str = "media"

    # Demo/Sample data settings
    enable_sample_data: bool = False
    create_demo_posts: bool = False
    
    # =============================================================================
    # DATABASE SETTINGS
    # =============================================================================
    mongodb_url: str = "mongodb://localhost:27017"
    database_name: str = "propertyai"

    # Base URL where agent websites are served (used to build the link returned at onboarding)
    public_site_url: str = "http://localhost:3000"

    # Agent signup: "otp" = SMS/console OTP (development), "invite" = personal invite codes (pilot).
    join_mode: str = "otp"
    join_token_days: int = 30  # agents stay signed in on their phone
    
    # =============================================================================
    # SECURITY SETTINGS
    # =============================================================================
    jwt_secret_key: str = "your-secret-key-here-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7
    
    # Password hashing
    password_min_length: int = 8
    password_require_uppercase: bool = True
    password_require_lowercase: bool = True
    password_require_numbers: bool = True
    password_require_special_chars: bool = True
    
    # =============================================================================
    # CORS SETTINGS
    # =============================================================================
    cors_origins: List[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "https://propertyai.com",
        "https://www.propertyai.com"
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Handle CORS origins from environment variable
        if 'CORS_ORIGINS' in os.environ:
            try:
                cors_env = os.environ['CORS_ORIGINS']
                if cors_env.startswith('[') and cors_env.endswith(']'):
                    # JSON array format
                    self.cors_origins = json.loads(cors_env)
                else:
                    # Comma-separated format
                    self.cors_origins = [origin.strip() for origin in cors_env.split(',')]
            except (json.JSONDecodeError, ValueError):
                # Fall back to default if parsing fails
                pass
        
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = ["*"]
    cors_allow_headers: List[str] = ["*"]
    
    # =============================================================================
    # FILE UPLOAD SETTINGS
    # =============================================================================
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    allowed_file_types: str = "image/jpeg,image/png,image/webp,application/pdf"
    upload_directory: str = "uploads"
    
    @property
    def allowed_file_types_list(self) -> List[str]:
        """Parse allowed_file_types string into a list"""
        if isinstance(self.allowed_file_types, str):
            if self.allowed_file_types.startswith('[') and self.allowed_file_types.endswith(']'):
                # JSON array format
                try:
                    return json.loads(self.allowed_file_types)
                except json.JSONDecodeError:
                    pass
            else:
                # Comma-separated format
                return [file_type.strip() for file_type in self.allowed_file_types.split(',') if file_type.strip()]
        return self.allowed_file_types if isinstance(self.allowed_file_types, list) else []

    
    # =============================================================================
    # EMAIL SETTINGS
    # =============================================================================
    smtp_server: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    from_email: Optional[str] = None
    
    # =============================================================================
    # REDIS SETTINGS
    # =============================================================================
    redis_url: str = "redis://localhost:6379"
    redis_password: Optional[str] = None
    redis_db: int = 0
    
    # =============================================================================
    # CACHING SETTINGS
    # =============================================================================
    cache_ttl: int = 300  # 5 minutes
    cache_max_connections: int = 10
    
    # =============================================================================
    # RATE LIMITING SETTINGS
    # =============================================================================
    rate_limit_requests: int = 100
    rate_limit_window: int = 60  # seconds
    
    # =============================================================================
    # LOGGING SETTINGS
    # =============================================================================
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    log_file: Optional[str] = None
    
    # =============================================================================
    # FEATURE FLAGS
    # =============================================================================
    enable_facebook_integration: bool = True
    enable_email_notifications: bool = False
    enable_analytics: bool = True
    enable_ai_features: bool = True
    # project page addresses moved to their selling name each day (areastats.pages.rename_addresses; 0 stops it).
    # docs/plan/one-project-one-page.md 1c: a steady trickle, never a site-wide move
    project_renames_per_day: int = 25

    # =============================================================================
    # EXTERNAL SERVICES
    # =============================================================================
    openai_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None  # Alternative naming for compatibility
    google_maps_api_key: Optional[str] = None
    # Copernicus Data Space (Sentinel Hub) OAuth client: the areas' pictures from above (scripts/area_from_above.py, run by hand)
    copernicus_client_id: Optional[str] = None
    copernicus_client_secret: Optional[str] = None
    # a second account, used when the first one's monthly quota is spent (areastats.fromabove switches by itself)
    copernicus_client_id_2: Optional[str] = None
    copernicus_client_secret_2: Optional[str] = None
    # where the satellite passes get their Sentinel-2 months (areastats.fromabove.source): "aws" (open data, no account, the
    # default) or "copernicus" (the accounts above)
    sentinel_source: str = "aws"
    
    # AI Model Configuration
    ai_model_development: str = "llama-3.1-8b-instant"  # Fast, cheap model for development
    ai_model_production: str = "llama-3.3-70b-versatile"  # High-quality model for production
    ai_max_tokens_development: int = 800  # Reduced token limit for development
    ai_max_tokens_production: int = 1500  # Full token limit for production
    ai_enable_fallback: bool = True  # Enable fallback to cheaper models
    
    # =============================================================================
    # SOCIAL MEDIA INTEGRATIONS
    # =============================================================================
    # Facebook
    facebook_app_id: Optional[str] = None
    facebook_app_secret: Optional[str] = None
    facebook_access_token: Optional[str] = None
    facebook_oauth_redirect_uri: Optional[str] = None
    facebook_graph_api_version: str = "v25.0"
    
    # Instagram
    instagram_app_id: Optional[str] = None
    instagram_app_secret: Optional[str] = None
    instagram_access_token: Optional[str] = None
    
    # LinkedIn
    linkedin_client_id: Optional[str] = None
    linkedin_client_secret: Optional[str] = None
    linkedin_access_token: Optional[str] = None
    
    # Twitter
    twitter_api_key: Optional[str] = None
    twitter_api_secret: Optional[str] = None
    twitter_access_token: Optional[str] = None
    twitter_access_token_secret: Optional[str] = None
    
    # =============================================================================
    # BACKUP CONFIGURATION
    # =============================================================================
    backup_enabled: bool = False
    backup_schedule: str = "0 2 * * *"  # Daily at 2 AM
    backup_retention_days: int = 30
    
    # =============================================================================
    # MONITORING SETTINGS
    # =============================================================================
    enable_metrics: bool = True
    metrics_port: int = 9090
    health_check_interval: int = 30
    
    # =============================================================================
    # DEVELOPMENT SETTINGS
    # =============================================================================
    reload: bool = False
    workers: int = 1
    
    # Development authentication settings
    enable_mock_auth_fallback: bool = True
    development_user_email: str = "test@example.com"
    development_user_password: str = "test123"
    
    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",  # Ignore extra fields from environment
        "env_parse_none_str": "None"
    }

# Create settings instance
settings = Settings()

# =============================================================================
# VALIDATION
# =============================================================================
def validate_settings():
    """Validate critical settings"""
    # Only enforce JWT secret key validation in production
    if settings.environment == "production" and (not settings.jwt_secret_key or settings.jwt_secret_key == "your-secret-key-here"):
        raise ValueError("JWT secret key must be set in production")
    
    # Only enforce debug=False in production, allow debug=True in development
    if settings.environment == "production" and settings.debug:
        raise ValueError("Debug mode should not be enabled in production")
    
    if not settings.mongodb_url:
        raise ValueError("MongoDB URL must be set")
    
    return True

# Validate settings on import
validate_settings()