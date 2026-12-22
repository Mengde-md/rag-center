import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_first_env_setting_with_optional_bom(tmp_path, monkeypatch, encoding):
    monkeypatch.delenv("EMBEDDING_BATCH_SIZE", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("EMBEDDING_BATCH_SIZE=17\n", encoding=encoding)
    assert Settings(_env_file=env_file).embedding_batch_size == 17


@pytest.mark.parametrize(
    "values",
    [
        {"chunk_size": 100, "chunk_overlap": 100},
        {"database_url": "sqlite:///test.db"},
        {"embedding_dimensions": 2001},
        {"top_k": 0},
        {"vector_store": "unsupported"},
        {"model_base_url": "file:///tmp/model"},
    ],
)
def test_invalid_configuration_fails_early(values):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "database_url",
    [
        "not-a-database-url-secret",
        "postgresql+psycopg://user:secret@example.test:private-port/rag",
        "postgresql+psycopg://user:secret@example.test:0/rag",
        "postgresql+psycopg://user:secret@example.test:65536/rag",
    ],
)
def test_malformed_database_urls_raise_safe_validation_errors(database_url):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, database_url=database_url)
    message = str(error.value)
    assert "DATABASE_URL" in message
    assert database_url not in message
    assert "secret" not in message
    assert "private-port" not in message
    assert "input_value" not in message


@pytest.mark.parametrize(
    "base_url",
    [
        "https://user:example@example.test/v1",
        "https://user@example.test/v1",
        "https://bad host.test/v1",
        "https://example.test/v1\n",
        "https://example.test:invalid/v1",
        "https://example.test:0/v1",
        "https://example.test:70000/v1",
        "https://:443/v1",
        "https://example.test/v1?",
        "https://example.test/v1#",
        "\x01https://example.test/v1",
        "https://example.test/v1\x00extra",
        "https://example.test/v1\x7f",
    ],
)
def test_invalid_model_endpoints_are_rejected_before_requests(base_url):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, model_base_url=base_url)
    assert "MODEL_BASE_URL" in str(error.value)
    assert base_url not in str(error.value)
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize(
    "base_url,expected",
    [
        ("https://example.test/v1/", "https://example.test/v1"),
        ("http://localhost:8080/v1", "http://localhost:8080/v1"),
        ("http://[::1]:8080/v1/", "http://[::1]:8080/v1"),
    ],
)
def test_model_endpoints_preserve_supported_hosts_and_path_prefixes(base_url, expected):
    assert Settings(_env_file=None, model_base_url=base_url).model_base_url == expected


@pytest.mark.parametrize("model", ["", " ", "\t\r\n"])
def test_blank_embedding_model_is_rejected(model):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, embedding_model=model)
    assert "EMBEDDING_MODEL must not be blank" in str(error.value)
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize("model", ["text-embedding-3-small", "BAAI/bge-m3", "custom:model-v2"])
def test_embedding_model_identifiers_are_preserved(model):
    assert Settings(_env_file=None, embedding_model=model).embedding_model == model


def test_embedding_model_trims_surrounding_whitespace():
    settings = Settings(_env_file=None, embedding_model=" \tBAAI/bge-m3\n")

    assert settings.embedding_model == "BAAI/bge-m3"
