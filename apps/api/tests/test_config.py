import pytest

from agora.config import ConfigError, SecretStore, load_settings


def test_defaults_without_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(environ={})
    assert settings.source == "defaults"
    assert settings.payments.mode.value == "sandbox"


def test_file_and_env_override(tmp_path):
    config = tmp_path / "agora.toml"
    config.write_text('[server]\nport = 9000\n[payments]\ndefault_currency = "usd"\n')
    settings = load_settings(config, environ={"AGORA__SERVER__PORT": "9100"})
    assert settings.server.port == 9100
    assert settings.payments.default_currency == "USD"


def test_unknown_key_is_rejected(tmp_path):
    config = tmp_path / "agora.toml"
    config.write_text("[server]\nprot = 9000\n")
    with pytest.raises(ConfigError, match="prot"):
        load_settings(config, environ={})


def test_missing_explicit_file_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "nope.toml", environ={})


def test_production_cannot_use_sandbox_provider(tmp_path):
    config = tmp_path / "agora.toml"
    config.write_text('[payments]\nmode = "production"\nprovider = "sandbox"\n')
    with pytest.raises(ConfigError, match="sandbox provider"):
        load_settings(config, environ={})


def test_non_postgres_database_is_rejected(tmp_path):
    config = tmp_path / "agora.toml"
    config.write_text('[database]\nurl = "sqlite:///x.db"\n')
    with pytest.raises(ConfigError, match="PostgreSQL"):
        load_settings(config, environ={})


def test_secret_store_prefers_files(tmp_path):
    (tmp_path / "database_password").write_text("from-file\n")
    store = SecretStore(tmp_path, environ={"AGORA_SECRET_DATABASE_PASSWORD": "from-env"})
    assert store.get("database_password") == "from-file"
    assert SecretStore(tmp_path / "missing", environ={"AGORA_SECRET_X": "v"}).get("x") == "v"
    assert SecretStore(tmp_path, environ={}).get("absent") is None
