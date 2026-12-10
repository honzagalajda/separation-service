import hashlib
import hmac
import json

import httpx
import pytest

SEPARATION_ID = "0b6f3c2e-6f1a-4c55-9a51-2f7d0d1c9e11"
GATEWAY_PATH = f"/api/internal/separations/{SEPARATION_ID}"
MB = 1024 * 1024


def create_body(**changes) -> bytes:
    separation = {
        "separation_id": SEPARATION_ID,
        "audio_url": "https://audio.test/a.mp3",
        "stems": ["vocals", "drums"],
    }
    return json.dumps({**separation, **changes}).encode()


def post_separation(client, sign_internal, body: bytes):
    headers = {
        "Content-Type": "application/json",
        **sign_internal("POST", "/separations", body),
    }
    return client.post("/separations", content=body, headers=headers)


def find_sent(sent, method: str, url_part: str) -> list[httpx.Request]:
    return [r for r in sent if r.method == method and url_part in str(r.url)]


def test_separation_starts_a_voisen_job_and_reports_it(
    client, sent, sign_internal
):
    body = create_body(title="Café ☕")

    response = post_separation(client, sign_internal, body)

    assert response.status_code == 202
    [job] = find_sent(sent, "POST", "voisen.test/api/v1/jobs")
    assert job.headers["Authorization"] == "Bearer voisen-key"
    assert json.loads(job.content) == {
        "upload_id": "up-1",
        "stems": [
            {"name": "vocals", "dry": False},
            {"name": "drums", "dry": False},
        ],
        "original_name": "Café ☕",
    }
    [report] = find_sent(sent, "POST", "gateway.test")
    assert (
        str(report.url) == f"https://gateway.test/functions/v1{GATEWAY_PATH}"
    )
    assert json.loads(report.content) == {"voisen_job_id": "job-1"}


def test_gateway_report_is_signed_in_the_spec_format(
    client, sent, sign_internal
):
    post_separation(client, sign_internal, create_body())

    [report] = find_sent(sent, "POST", "gateway.test")
    timestamp = report.headers["X-Timestamp"]
    # The signed path starts at /api/, without GATEWAY_URL's /functions/v1
    message = f"{timestamp}.POST {GATEWAY_PATH}.".encode() + report.content
    expected = hmac.new(
        b"internal-secret", message, hashlib.sha256
    ).hexdigest()
    assert report.headers["X-Signature"] == expected
    assert report.headers["Content-Type"] == "application/json"


def test_job_without_a_title_is_named_after_the_separation(
    client, sent, sign_internal
):
    post_separation(client, sign_internal, create_body())

    [job] = find_sent(sent, "POST", "voisen.test/api/v1/jobs")
    assert json.loads(job.content)["original_name"] == SEPARATION_ID


def create_audio_over_8_mb_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=b"a" * (8 * MB + 1))


def test_audio_just_over_8_mb_is_uploaded_as_2_parts(
    client, sent, routes, sign_internal
):
    routes["GET https://audio.test/a.mp3"] = create_audio_over_8_mb_response

    post_separation(client, sign_internal, create_body())

    parts = find_sent(sent, "PUT", "voisen.test/api/v1/uploads/chunk")
    assert [dict(part.url.params) for part in parts] == [
        {"upload_id": "up-1", "part_number": "1"},
        {"upload_id": "up-1", "part_number": "2"},
    ]
    assert [len(part.content) for part in parts] == [8 * MB, 1]
    [complete] = find_sent(sent, "POST", "voisen.test/api/v1/uploads/complete")
    assert json.loads(complete.content) == {"upload_id": "up-1"}


def create_not_found_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(404)


def create_storage_error_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, json={"error": "S3 down"})


def create_runpod_error_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(502, json={"error": "RunPod"})


def refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


@pytest.mark.parametrize(
    ("route", "handler"),
    [
        pytest.param(
            "GET https://audio.test/a.mp3",
            create_not_found_response,
            id="audio download fails",
        ),
        pytest.param(
            "PUT https://voisen.test/api/v1/uploads/chunk",
            create_storage_error_response,
            id="upload fails",
        ),
        pytest.param(
            "POST https://voisen.test/api/v1/uploads/init",
            refuse_connection,
            id="VOISEN unreachable",
        ),
        pytest.param(
            "POST https://voisen.test/api/v1/jobs",
            create_runpod_error_response,
            id="job start fails",
        ),
    ],
)
def test_failed_start_is_reported_as_failed(
    client, sent, routes, sign_internal, route, handler
):
    routes[route] = handler

    response = post_separation(client, sign_internal, create_body())

    assert response.status_code == 202
    [report] = find_sent(sent, "POST", "gateway.test")
    assert report.url.path == f"/functions/v1{GATEWAY_PATH}"
    assert json.loads(report.content) == {
        "status": "failed",
        "error": "The separation could not start. Try again in a minute.",
    }


def test_failed_upload_starts_no_job(client, sent, routes, sign_internal):
    routes["PUT https://voisen.test/api/v1/uploads/chunk"] = (
        create_storage_error_response
    )

    post_separation(client, sign_internal, create_body())

    assert find_sent(sent, "POST", "voisen.test/api/v1/jobs") == []


def test_unsigned_separation_is_refused(client, sent):
    response = client.post("/separations", content=create_body())

    assert response.status_code == 403
    assert sent == []


def test_separation_signed_for_another_body_is_refused(
    client, sent, sign_internal
):
    headers = {
        "Content-Type": "application/json",
        **sign_internal("POST", "/separations", create_body()),
    }

    response = client.post(
        "/separations", content=create_body(stems=["bass"]), headers=headers
    )

    assert response.status_code == 403
    assert sent == []
