import importlib.util
import json
from pathlib import Path


def test_deployment_secret_uses_rds_endpoint_and_escapes_password(tmp_path):
    helper = Path(__file__).parents[1] / "deploy/aws/ssm_to_k8s_secret.py"
    spec = importlib.util.spec_from_file_location("deployment_secret", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    parameters = tmp_path / "parameters.json"
    parameters.write_text(json.dumps({"Parameters": [
        {"Name": "/genai-stack/SECRET_KEY", "Value": "signing-key"},
        {"Name": "/genai-stack/GEMINI_API_KEY", "Value": "model-key"},
    ]}))
    database = tmp_path / "database.json"
    database.write_text(json.dumps({"DBInstances": [{
        "DBInstanceStatus": "available",
        "DBName": "genaistack",
        "Endpoint": {"Address": "db.internal", "Port": 5432},
    }]}))
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps({"SecretString": json.dumps({
        "username": "genai_owner", "password": "a@b:c/d?e#f",
    })}))
    destination = tmp_path / "secret.json"

    module.main(parameters, database, credentials, destination)

    secret = json.loads(destination.read_text())
    assert secret["stringData"] == {
        "SECRET_KEY": "signing-key",
        "GEMINI_API_KEY": "model-key",
        "DATABASE_URL": "postgresql+psycopg2://genai_owner:a%40b%3Ac%2Fd%3Fe%23f@db.internal:5432/genaistack?sslmode=require",
    }
    assert destination.stat().st_mode & 0o077 == 0
