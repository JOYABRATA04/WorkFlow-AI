from app.config import Settings


def test_mysql_dotenv_uses_explicit_values_instead_of_shell_user(tmp_path, monkeypatch):
    for key in ("MYSQL_ENGINE", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_HOST", "MYSQL_PORT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("USER", "macos-login")
    monkeypatch.setenv("HOST", "macos-host")
    config = tmp_path / ".env"
    config.write_text(
        'ENGINE=django.db.backends.mysql\nNAME=company\nUSER=db-user\n'
        'PASSWORD="example@password"\nHOST=127.0.0.1\nPORT=3306\n'
    )
    settings = Settings(_env_file=config)
    assert settings.mysql_engine == "mysql+pymysql"
    assert settings.mysql_database == "company"
    assert settings.mysql_user == "db-user"
    assert settings.mysql_password.get_secret_value() == "example@password"
    assert settings.mysql_host == "127.0.0.1"
    assert settings.mysql_port == 3306


def test_namespaced_mysql_environment_can_override_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("MYSQL_PORT", "3307")
    config = tmp_path / ".env"
    config.write_text("PORT=3306\n")
    assert Settings(_env_file=config).mysql_port == 3307
