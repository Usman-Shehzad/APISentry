from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-insecure-secret-change-me-0123456789"
_DEFAULT_SUPERADMIN_PASSWORDS = {"", "Admin@12345678"}


class Settings(BaseSettings):
    app_name: str = "APISentry"
    version: str = "1.0.0"
    environment: str = "dev"  # dev | staging | prod
    database_url: str = "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel"
    cors_origins: list[str] = ["http://localhost:7000"]

    # Auth
    secret_key: str = _DEV_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    refresh_cookie_name: str = "refresh_token"
    refresh_cookie_path: str = "/api/auth"  # path as seen by the browser (behind the /api proxy)
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    # Background scans. "inline" runs a scan inside the web request (no Redis needed: dev and tests);
    # "celery" queues it for a worker so the request returns at once.
    scan_executor: str = "inline"
    celery_broker_url: str = "redis://localhost:6379/0"
    scan_stale_minutes: int = 15  # a queued/running scan with no heartbeat for this long is abandoned
    scan_time_limit_seconds: int = 1800  # hard cap on one scan inside the worker
    schedule_min_interval_minutes: int = 15  # scheduled scans may not run more often than this

    rate_limit_cooldown_seconds: int = 30  # minimum gap between rate-limit bursts against one API

    # Notifications. Email needs SMTP_HOST; webhook URLs must be public https unless private URLs are allowed (lab only).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "apisentry@localhost"
    smtp_starttls: bool = True
    notify_allow_private_urls: bool = False

    # OWASP ZAP daemon for the "zap" scan module / test (spider + passive scan only). Empty = not configured.
    zap_url: str = ""
    zap_api_key: str = ""

    # Bootstrap platform administrator, created on startup if missing (leave the email empty to disable).
    superadmin_email: str = ""
    superadmin_password: str = ""
    superadmin_name: str = "Super Admin"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cookie_secure(self) -> bool:
        return self.environment != "dev"

    @model_validator(mode="after")
    def _require_real_secret_outside_dev(self) -> "Settings":
        if self.environment != "dev" and (self.secret_key == _DEV_SECRET or len(self.secret_key) < 32):
            raise ValueError("SECRET_KEY must be set to a random value of 32+ characters outside dev")
        weak = self.superadmin_password in _DEFAULT_SUPERADMIN_PASSWORDS or len(self.superadmin_password) < 12
        if self.environment != "dev" and self.superadmin_email and weak:
            raise ValueError("SUPERADMIN_PASSWORD must be a unique value of 12+ characters outside dev")
        return self


settings = Settings()
