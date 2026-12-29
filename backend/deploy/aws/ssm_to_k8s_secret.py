"""Turn fetched SSM parameters into a Kubernetes Secret without printing values."""

import json
import os
import sys
from pathlib import Path
from urllib.parse import quote


NAMES = {
    "/genai-stack/SECRET_KEY": "SECRET_KEY",
    "/genai-stack/GEMINI_API_KEY": "GEMINI_API_KEY",
}


def main(source: Path, database_source: Path, database_secret_source: Path, destination: Path) -> None:
    response = json.loads(source.read_text())
    values = {item["Name"]: item["Value"] for item in response["Parameters"]}
    missing = set(NAMES) - values.keys()
    if missing or response.get("InvalidParameters"):
        raise SystemExit(f"Missing SSM parameters: {sorted(missing)}")

    database = json.loads(database_source.read_text())["DBInstances"][0]
    if database["DBInstanceStatus"] != "available":
        raise SystemExit("RDS database is not available")
    credentials = json.loads(json.loads(database_secret_source.read_text())["SecretString"])
    username = quote(credentials["username"], safe="")
    password = quote(credentials["password"], safe="")
    host = database["Endpoint"]["Address"]
    port = database["Endpoint"]["Port"]
    name = database["DBName"]
    database_url = f"postgresql+psycopg2://{username}:{password}@{host}:{port}/{name}?sslmode=require"

    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": "genai-secrets", "namespace": "genai-stack"},
        "type": "Opaque",
        "stringData": {**{key: values[name] for name, key in NAMES.items()}, "DATABASE_URL": database_url},
    }
    destination.write_text(json.dumps(secret))
    os.chmod(destination, 0o600)


if __name__ == "__main__":
    main(*(Path(argument) for argument in sys.argv[1:5]))
