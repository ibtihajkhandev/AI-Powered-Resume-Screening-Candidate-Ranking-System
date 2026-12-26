from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app


def test_settings_load_groq_model_and_json_cors_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-placeholder")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-placeholder")
    monkeypatch.setenv("GROQ_API_KEY", "groq-placeholder")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("CORS_ORIGINS", '["https://myapp.vercel.app"]')

    settings = Settings(_env_file=None)

    assert settings.supabase_url == "https://project.supabase.co"
    assert settings.supabase_anon_key == "public-placeholder"
    assert settings.supabase_service_role_key == "server-placeholder"
    assert settings.groq_api_key == "groq-placeholder"
    assert settings.groq_model == "openai/gpt-oss-120b"
    assert settings.cors_origins == ["https://myapp.vercel.app"]


def test_groq_model_default(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    settings = Settings(
        _env_file=None,
        supabase_url="https://project.supabase.co",
        supabase_anon_key="public-placeholder",
        supabase_service_role_key="server-placeholder",
    )

    assert settings.groq_model == "openai/gpt-oss-120b"


def test_health_is_independent_of_supabase_and_groq_clients(monkeypatch) -> None:
    def fail_if_called():
        raise AssertionError("health must not initialize external clients")

    monkeypatch.setattr("app.core.supabase.get_admin_client", fail_if_called)
    monkeypatch.setattr("app.core.supabase.get_supabase_client", fail_if_called)

    with TestClient(app) as client:
        response = client.get("/health")
        preflight = client.options(
            "/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
