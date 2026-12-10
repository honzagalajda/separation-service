import time

import httpx
import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.utils.signing import create_signature, create_signed_headers

VOISEN_API_URL = "https://voisen.test"
GATEWAY_URL = "https://gateway.test/functions/v1"
INTERNAL_SECRET = "internal-secret"
VOISEN_WEBHOOK_SECRET = "voisen-webhook-secret"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("VOISEN_API_URL", VOISEN_API_URL)
    monkeypatch.setenv("VOISEN_API_KEY", "voisen-key")
    monkeypatch.setenv("VOISEN_WEBHOOK_SECRET", VOISEN_WEBHOOK_SECRET)
    monkeypatch.setenv("INTERNAL_SECRET", INTERNAL_SECRET)
    monkeypatch.setenv("GATEWAY_URL", GATEWAY_URL)


@pytest.fixture
def sent():
    """Every request the app sent to VOISEN, the gateway or the audio
    host, in order."""
    return []


def create_audio_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=b"mp3 bytes")


def create_upload_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"upload_id": "up-1"})


def create_part_response(request: httpx.Request) -> httpx.Response:
    part_number = int(request.url.params["part_number"])
    return httpx.Response(
        200, json={"part_number": part_number, "etag": "etag"}
    )


def create_job_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"job_id": "job-1"})


@pytest.fixture
def routes():
    """The fake outside world: "METHOD url" to a handler. Tests replace
    entries to fake failures; the gateway answers 200 to anything."""
    return {
        "GET https://audio.test/a.mp3": create_audio_response,
        f"POST {VOISEN_API_URL}/api/v1/uploads/init": create_upload_response,
        f"PUT {VOISEN_API_URL}/api/v1/uploads/chunk": create_part_response,
        f"POST {VOISEN_API_URL}/api/v1/uploads/complete": (
            create_upload_response
        ),
        f"POST {VOISEN_API_URL}/api/v1/jobs": create_job_response,
    }


@pytest.fixture
def client(sent, routes):
    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        route = f"{request.method} {request.url.copy_with(query=None)}"
        if route in routes:
            return routes[route](request)
        if request.url.host == "gateway.test":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, json={"error": f"No fake for {route}"})

    with TestClient(create_app(httpx.MockTransport(handle))) as client:
        yield client


@pytest.fixture
def sign_internal():
    """Headers the gateway would send for this call."""

    def create_headers(method: str, path: str, body: bytes = b""):
        return create_signed_headers(INTERNAL_SECRET, method, path, body)

    return create_headers


@pytest.fixture
def sign_voisen():
    """Headers VOISEN would send with this webhook body."""

    def create_headers(body: bytes):
        timestamp = str(int(time.time()))
        signature = create_signature(
            VOISEN_WEBHOOK_SECRET, f"{timestamp}.".encode() + body
        )
        return {
            "X-Voisen-Timestamp": timestamp,
            "X-Voisen-Signature": signature,
        }

    return create_headers
