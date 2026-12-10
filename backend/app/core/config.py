from pydantic_settings import BaseSettings, SettingsConfigDict

# Значення за замовчуванням, які допустимі лише для локальної розробки.
DEFAULT_JWT_SECRET = "dev-only-secret-replace-me-before-deploy"
DEFAULT_SEED_ADMIN_PASSWORD = "admin12345"
MIN_JWT_SECRET_BYTES = 32
PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # development | production. У production застосунок відмовляється стартувати
    # з небезпечними значеннями за замовчуванням (див. validate_production_settings).
    environment: str = "development"

    database_url: str = "postgresql+psycopg://rozklad:rozklad@localhost:5432/rozklad"
    redis_url: str = "redis://localhost:6379/0"
    # Вимикач кешу (у тестах вимкнено): з ним усі операції з Redis — no-op.
    cache_enabled: bool = True
    # Короткі таймаути: якщо Redis недоступний, запит не має чекати довго.
    redis_connect_timeout: float = 0.3
    redis_socket_timeout: float = 0.5
    redis_health_check_interval: int = 30
    # Після збою Redis не перепідключаємося стільки секунд (backoff).
    redis_retry_backoff_seconds: float = 30.0

    # TTL публічного кешу, секунди.
    public_cache_ttl_schedule: int = 300
    public_cache_ttl_reference: int = 600
    public_cache_ttl_calendar: int = 300
    # Cache-Control: max-age для публічних GET-відповідей (браузер і nginx).
    public_http_max_age: int = 15  # коротко, щоб диспетчер одразу бачив свої зміни

    # HS256 вимагає ключ від 32 байтів (RFC 7518); у production замінити на openssl rand -hex 32.
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 480

    seed_admin_email: str = "admin@chnu.edu.ua"
    seed_admin_password: str = DEFAULT_SEED_ADMIN_PASSWORD
    # Демо-розклад і демо-користувачі (dispatcher/teacher/student). Вимкнено за замовчуванням;
    # docker-compose вмикає його для локальної розробки (SEED_DEMO=1).
    seed_demo: bool = False
    # Разовий перезапис демо-розкладу при старті, навіть якщо групи вже є
    # (для хостингів без консолі). Діє лише разом із SEED_DEMO=1.
    seed_demo_refresh: bool = False

    # Опублікований розклад можна дивитися без входу: студент відкриває
    # посилання й одразу бачить пари. Вимикається одним прапорцем, якщо
    # університет вирішить закрити розклад за автентифікацією.
    public_schedule_enabled: bool = True

    # Джерела, яким дозволено звертатися до API з браузера: dev-сервер Vite,
    # його preview і контейнер з Nginx.
    cors_origins: str = "http://localhost:5180,http://localhost:4173,http://localhost:8080"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


def production_config_errors(config: Settings) -> list[str]:
    """Список порушень для production; порожній список означає, що конфігурація безпечна."""
    if config.environment.strip().lower() != PRODUCTION:
        return []

    errors: list[str] = []
    if config.jwt_secret == DEFAULT_JWT_SECRET:
        errors.append("JWT_SECRET має бути задано (зараз значення за замовчуванням)")
    elif len(config.jwt_secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
        errors.append(f"JWT_SECRET має містити щонайменше {MIN_JWT_SECRET_BYTES} байтів")
    if config.seed_admin_password == DEFAULT_SEED_ADMIN_PASSWORD:
        errors.append("SEED_ADMIN_PASSWORD має бути змінено (зараз значення за замовчуванням)")
    if config.seed_demo:
        errors.append("SEED_DEMO має бути 0 (демо-користувачі з відомими паролями)")
    return errors


def validate_production_settings(config: Settings | None = None) -> None:
    """Відмовляє в запуску, якщо ENVIRONMENT=production з небезпечними значеннями."""
    errors = production_config_errors(config or settings)
    if errors:
        raise RuntimeError(
            "Небезпечна конфігурація для ENVIRONMENT=production: " + "; ".join(errors)
        )


settings = Settings()
