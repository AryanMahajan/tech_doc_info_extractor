import pytest

from tdie.config import extract_configs
from tdie.entities import analyze_segment, command_pins
from tdie.errors import extract_errors
from tdie.nlp import build_nlp, get_knowledge_base


@pytest.fixture(scope="module")
def nlp():
    return build_nlp()


def techs(nlp, text, kind="sentence"):
    seg = analyze_segment(nlp(text), 0, kind, "Test")
    return {m.name: m for m in seg.techs}


def test_knowledge_base_loaded():
    kb = get_knowledge_base()
    assert len(kb) > 100
    assert kb.lookup("postgres").name == "PostgreSQL"


def test_gazetteer_with_versions_and_constraints(nlp):
    found = techs(nlp, "DataFlow requires Python 3.9 or later, PostgreSQL 14 and Java 11 or higher.")
    assert found["Python"].constraint == ">=3.9"
    assert found["PostgreSQL"].version == "14"
    assert found["Java"].constraint == ">=11"


def test_version_range(nlp):
    found = techs(nlp, "The SDK supports Python 3.8 through Python 3.12.")
    assert found["Python"].constraint == ">=3.8,<=3.12"


def test_hyphenated_and_cpp_tokens(nlp):
    found = techs(nlp, "Metrics use scikit-learn 1.3 and a compiler supporting C++17.")
    assert found["scikit-learn"].version == "1.3"
    assert found["C++"].version == "17"


def test_unknown_technology_by_version_pattern(nlp):
    found = techs(nlp, "DataFlow Server 3.2.1 requires Django 4.2.")
    assert found["DataFlow Server"].source == "pattern"
    assert found["DataFlow Server"].version == "3.2.1"


def test_ambiguous_word_needs_context(nlp):
    assert "requests" not in techs(nlp, "Each key is limited to 100 requests per minute.")
    assert "requests" in techs(nlp, "It requires the requests library 2.31.")


def test_no_tech_inside_error_messages(nlp):
    assert "psycopg2" not in techs(nlp, "If you see \"ModuleNotFoundError: No module named 'psycopg2'\", reinstall.")


def test_command_pins():
    assert command_pins("install it with pip install visionkit==1.5.0.") == [("visionkit", "==", "1.5.0")]


@pytest.mark.parametrize(
    "text,expected",
    [
        ('we observed "RuntimeError: CUDA out of memory" on GPUs', "RuntimeError: CUDA out of memory"),
        ("ImportError: libGL.so.1: cannot open shared object file.", "ImportError: libGL.so.1: cannot open shared object file"),
        ("The SDK raises paylink.errors.RateLimitError on 429.", "paylink.errors.RateLimitError"),
        ("TypeError: Cannot read properties of undefined (reading 'map') occurs when empty.",
         "TypeError: Cannot read properties of undefined (reading 'map')"),
        ("Kubernetes reported CrashLoopBackOff for the pod.", "CrashLoopBackOff"),
    ],
)
def test_error_extraction(text, expected):
    assert expected in [e.text for e in extract_errors(text, "sentence", 0)]


def test_error_severity_and_http_rows():
    warn = extract_errors("Warning: DeprecationWarning: module x is deprecated.", "sentence", 0)
    assert warn[0].severity == "warning" and warn[0].error_type == "DeprecationWarning"
    http = extract_errors("404 | Not Found: payment does not exist", "table_row", 0)
    assert http[0].error_type == "HTTP 404"
    assert extract_errors("Code | Message", "table_row", 0) == []


def configs(text, kind="sentence"):
    return {(c.config_type, c.name): c.value for c in extract_configs(text, kind, 0)}


def test_config_parameters_and_values():
    found = configs("In config.yaml, set max_workers to 8 and set timeout to 30 seconds.")
    assert found[("parameter", "max_workers")] == "8"
    assert found[("parameter", "timeout")] == "30 seconds"
    assert ("config_file", "config.yaml") in found


def test_env_vars_and_commands():
    found = configs("export DATABASE_URL=postgresql://u:p@localhost:5432/db", kind="code")
    assert found[("env_var", "DATABASE_URL")] == "postgresql://u:p@localhost:5432/db"
    found = configs("Run python manage.py migrate to initialise the schema, then docker compose up -d.")
    assert ("command", "python manage.py migrate") in found
    assert ("command", "docker compose up -d") in found
    assert configs("The SDK reads PAYLINK_BASE_URL to override the endpoint.")[("env_var", "PAYLINK_BASE_URL")] is None
    assert not any(k[0] == "command" for k in configs("Make sure Node.js 20 and npm 10 are installed."))


def test_dotted_spark_keys():
    found = configs("The job used spark.executor.memory=4g and spark.driver.memory=2g.")
    assert found[("parameter", "spark.executor.memory")] == "4g"
