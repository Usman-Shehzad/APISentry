from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-insecure-secret-change-me-0123456789"
_DEFAULT_SUPERADMIN_PASSWORDS = {"", "Admin@12345678"}


class Settings(BaseSettings):
    app_name: str = "APISentry"
    version: str = "0.1.0"
    environment: str = "dev"  # dev | staging | prod
    database_url: str = "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Auth
    secret_key: str = _DEV_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    refresh_cookie_name: str = "refresh_token"
    refresh_cookie_path: str = "/api/auth"  # path as seen by the browser (behind the /api proxy)
    max_failed_logins: int = 5
    lockout_minutes: int = 15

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
