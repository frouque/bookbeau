"""Check a running Bookbeau server against the committed OpenAPI contract."""

import argparse
import http.client
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import yaml


HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def operations(document: dict) -> dict[tuple[str, str], dict]:
    return {
        (path, method): operation
        for path, path_item in document["paths"].items()
        for method, operation in path_item.items()
        if method in HTTP_METHODS
    }


def fetch_openapi(base_url: str) -> dict:
    url = f"{base_url.rstrip('/')}/openapi.json"
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with urlopen(url, timeout=10) as response:
                if response.status != 200:
                    raise RuntimeError(f"{url} returned HTTP {response.status}")
                return json.load(response)
        except (URLError, TimeoutError, http.client.RemoteDisconnected) as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(1)
    raise RuntimeError(f"Could not reach live service at {url}: {last_error}") from last_error


def fail(message: str) -> None:
    raise RuntimeError(message)


def check(contract: dict, running: dict) -> None:
    if contract["openapi"] != running["openapi"]:
        fail("OpenAPI version differs")
    if contract["info"]["title"] != running["info"]["title"]:
        fail("API title differs")
    if contract["info"]["version"] != running["info"]["version"]:
        fail("API version differs")
    contract_paths = set(contract["paths"])
    running_paths = set(running["paths"])
    if contract_paths != running_paths:
        only_contract = sorted(contract_paths - running_paths)
        only_live = sorted(running_paths - contract_paths)
        details = []
        if only_contract:
            details.append(f"missing from live service: {', '.join(only_contract)}")
        if only_live:
            details.append(f"only in live service: {', '.join(only_live)}")
        fail("Top-level API paths differ (" + "; ".join(details) + ")")

    contract_operations = operations(contract)
    running_operations = operations(running)
    if set(contract_operations) != set(running_operations):
        fail("Documented operations differ")

    for key, running_operation in running_operations.items():
        contract_operation = contract_operations[key]
        for field in ("operationId", "tags", "summary", "description", "parameters", "requestBody"):
            if contract_operation.get(field) != running_operation.get(field):
                fail(f"{key[1].upper()} {key[0]} differs in {field}")
        if contract_operation.get("security") != running_operation.get("security"):
            fail(f"{key[1].upper()} {key[0]} differs in security requirements")

        running_success = {
            status: definition
            for status, definition in running_operation["responses"].items()
            if status.startswith("2")
        }
        contract_success = {
            status: definition
            for status, definition in contract_operation["responses"].items()
            if status.startswith("2")
        }
        if contract_success != running_success:
            fail(f"{key[1].upper()} {key[0]} differs in successful responses")

    running_schemas = running["components"]["schemas"]
    contract_schemas = contract["components"]["schemas"]
    generated_schemas = set(running_schemas) - {"HTTPValidationError", "ValidationError"}
    if set(contract_schemas) != generated_schemas | {"ErrorResponse"}:
        fail("Component schema names differ")
    for name in set(running_schemas) & set(contract_schemas):
        if contract_schemas[name] != running_schemas[name]:
            fail(f"Schema {name} differs")

    if contract["components"]["securitySchemes"] != running["components"]["securitySchemes"]:
        fail("Security schemes differ")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()

    try:
        contract_path = Path(__file__).resolve().parents[1] / "openapi.yaml"
        with contract_path.open("r", encoding="utf-8") as file:
            contract = yaml.safe_load(file)
        running = fetch_openapi(args.base_url)
        check(contract, running)
    except (OSError, RuntimeError, yaml.YAMLError) as exc:
        print(f"OpenAPI conformance check failed: {exc}", file=sys.stderr)
        return 1

    print("OpenAPI conformance check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
