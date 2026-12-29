"""Turn fetched SSM parameters into a Kubernetes Secret without printing values."""

import json
import os
import sys
from pathlib import Path


NAMES = {
    "/genai-stack/DATABASE_URL": "DATABASE_URL",
    "/genai-stack/SECRET_KEY": "SECRET_KEY",
    "/genai-stack/GEMINI_API_KEY": "GEMINI_API_KEY",
}


def main(source: Path, destination: Path) -> None:
    response = json.loads(source.read_text())
    values = {item["Name"]: item["Value"] for item in response["Parameters"]}
    missing = set(NAMES) - values.keys()
    if missing or response.get("InvalidParameters"):
        raise SystemExit(f"Missing SSM parameters: {sorted(missing)}")

    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": "genai-secrets", "namespace": "genai-stack"},
        "type": "Opaque",
        "stringData": {key: values[name] for name, key in NAMES.items()},
    }
    destination.write_text(json.dumps(secret))
    os.chmod(destination, 0o600)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
