import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.seed import ADMIN_PASSWORD, ADMIN_USERNAME


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def token(client: TestClient) -> str:
    response = client.post(
        "/api/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
    )
    body = response.json()
    assert body["code"] == 0, body
    return str(body["data"]["access_token"])


@pytest.fixture(scope="session")
def auth(token: str) -> dict[str, str]:
    return {"Authorization": token}
