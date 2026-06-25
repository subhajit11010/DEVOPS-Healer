"""Centralized settings, loaded from environment variables (.env in local dev)."""
import os


class Settings:
    APP_NAME: str = "Autonomous DevOps Infrastructure Healer"

    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./devops_healer.db")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # If false (e.g. no Redis/worker available in local dev), incident processing
    # runs inline in the webhook request instead of being queued -- see
    # services/tasks.py dispatch_incident_processing(). Keep true in any real
    # deployment so webhooks return immediately.
    USE_CELERY: bool = os.getenv("USE_CELERY", "false").lower() == "true"

    ANTHROPIC_API_KEY: str | None = os.getenv("ANTHROPIC_API_KEY")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "Qwen/Qwen2.5-Coder-32B-Instruct:nscale")
    GITHUB_TOKEN: str | None = os.getenv("GITHUB_TOKEN")
    GITHUB_REPO: str | None = os.getenv("GITHUB_REPO")  # e.g. "org/service-repo"
    SLACK_WEBHOOK_URL: str | None = os.getenv("SLACK_WEBHOOK_URL")

    # Dashboard origins allowed to call this API (comma-separated). Defaults cover
    # the Vite dev server's default port for local development.
    CORS_ALLOWED_ORIGINS: list[str] = os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")

    # Safety switch (Deployment Plan: "Keep command execution disabled until
    # enough testing is completed"). Must be explicitly set to "true" to allow
    # the Action Layer to actually call Kubernetes/Docker APIs.
    AUTOMATION_ENABLED: bool = os.getenv("AUTOMATION_ENABLED", "false").lower() == "true"

    # Confidence threshold below which the agent still creates a recommendation,
    # but flags it as low-confidence in the rationale rather than withholding it.
    MIN_CONFIDENCE_TO_FLAG_HIGH: int = 70


settings = Settings()
