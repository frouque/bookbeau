from pathlib import Path

import pytest
import yaml

CONTRACT_PATH = Path(__file__).resolve().parents[1] / "openapi.yaml"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


# These contract checks do not read or modify database state.
@pytest.fixture(scope="session", autouse=True)
def database():
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    yield


def _contract() -> dict:
    with CONTRACT_PATH.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def _operations(document: dict) -> dict[tuple[str, str], dict]:
    return {
        (path, method): operation
        for path, path_item in document["paths"].items()
        for method, operation in path_item.items()
        if method in HTTP_METHODS
    }


def _resolve_local_ref(document: dict, reference: str) -> dict:
    assert reference.startswith("#/"), f"Only local references are supported: {reference}"
    value = document
    for part in reference[2:].split("/"):
        value = value[part.replace("~1", "/").replace("~0", "~")]
    return value


def _assert_refs_resolve(document: dict, value: object) -> None:
    if isinstance(value, dict):
        if "$ref" in value:
            _resolve_local_ref(document, value["$ref"])
        for child in value.values():
            _assert_refs_resolve(document, child)
    elif isinstance(value, list):
        for child in value:
            _assert_refs_resolve(document, child)


def test_contract_matches_running_openapi(client):
    contract = _contract()
    response = client.get("/openapi.json")
    assert response.status_code == 200
    running = response.json()

    assert contract["openapi"] == running["openapi"]
    assert contract["info"]["title"] == running["info"]["title"]
    assert contract["info"]["version"] == running["info"]["version"]
    assert set(contract["paths"]) == set(running["paths"])

    contract_operations = _operations(contract)
    running_operations = _operations(running)
    assert set(contract_operations) == set(running_operations)

    for key, running_operation in running_operations.items():
        contract_operation = contract_operations[key]
        for field in ("operationId", "tags", "summary", "description", "parameters", "requestBody"):
            assert contract_operation.get(field) == running_operation.get(field), (
                f"{key[1].upper()} {key[0]} differs in {field}"
            )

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
        assert contract_success == running_success, f"Success responses differ for {key}"

        if "422" in running_operation["responses"]:
            assert "400" in contract_operation["responses"], (
                f"Validation response is missing for {key}"
            )
            assert "422" not in contract_operation["responses"], (
                f"Stale FastAPI validation response documented for {key}"
            )
            assert contract_operation["responses"]["400"]["content"]["application/json"][
                "schema"
            ] == {"$ref": "#/components/schemas/ErrorResponse"}

        if key == ("/users/signup", "post"):
            assert contract_operation["security"] == [{}, {"HTTPBearer": []}]
        else:
            assert contract_operation.get("security") == running_operation.get("security"), (
                f"Security requirements differ for {key}"
            )

    running_schemas = running["components"]["schemas"]
    contract_schemas = contract["components"]["schemas"]
    assert set(contract_schemas) == (
        set(running_schemas) - {"HTTPValidationError", "ValidationError"}
    ) | {"ErrorResponse"}
    for name in set(running_schemas) & set(contract_schemas):
        assert contract_schemas[name] == running_schemas[name], f"Schema differs: {name}"
    assert contract["components"]["securitySchemes"] == running["components"]["securitySchemes"]

    _assert_refs_resolve(contract, contract)


def test_validation_error_response_matches_contract(client):
    contract = _contract()
    error_schema = contract["components"]["schemas"]["ErrorResponse"]
    documented_response = contract["paths"]["/users/signup"]["post"]["responses"]["400"]
    assert documented_response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }

    response = client.post("/users/signup", json={})
    assert response.status_code == 400
    body = response.json()
    assert set(error_schema["required"]) <= body.keys()
    assert isinstance(body["error"], str)
    assert isinstance(body["message"], str)
    assert isinstance(body["details"], list)
    assert all(
        isinstance(detail["loc"], list) and isinstance(detail["msg"], str)
        for detail in body["details"]
    )