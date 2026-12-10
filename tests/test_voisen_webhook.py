import json

import pytest


def create_webhook_body(**changes) -> bytes:
    # The shape VOISEN's worker sends (serverless finish_api_job)
    result = {
        "job_id": "job-1",
        "status": "completed",
        "error": None,
        "bpm": 120.5,
        "stems": {
            "vocals": {
                "name": "vocals",
                "key": "C major",
                "url": "https://voisen.test/api/v1/jobs/job-1/files/vocals",
            },
            "drums": {
                "name": "drums",
                "key": "A minor",
                "url": "https://voisen.test/api/v1/jobs/job-1/files/drums",
            },
        },
        "expires_at": "2026-12-11T10:00:00Z",
    }
    return json.dumps({**result, **changes}).encode()


def post_webhook(client, headers: dict, body: bytes):
    return client.post(
        "/webhooks/voisen",
        content=body,
        headers={"Content-Type": "application/json", **headers},
    )


def test_completed_job_is_forwarded_as_done(client, sent, sign_voisen):
    body = create_webhook_body()

    response = post_webhook(client, sign_voisen(body), body)

    assert response.status_code == 200
    [report] = sent
    assert report.method == "POST"
    assert str(report.url) == (
        "https://gateway.test/functions/v1/api/internal/voisen-jobs/job-1"
    )
    assert json.loads(report.content) == {
        "status": "done",
        "bpm": 120.5,
        "stem_keys": {"vocals": "C major", "drums": "A minor"},
    }


@pytest.mark.parametrize(
    ("error", "forwarded_error"),
    [
        pytest.param(
            "Monthly audio processing limit reached",
            "Monthly audio processing limit reached",
            id="with VOISEN's error",
        ),
        pytest.param(None, "The separation failed.", id="without an error"),
    ],
)
def test_failed_job_is_forwarded_as_failed(
    client, sent, sign_voisen, error, forwarded_error
):
    body = create_webhook_body(
        status="failed", error=error, bpm=None, stems=None, expires_at=None
    )

    response = post_webhook(client, sign_voisen(body), body)

    assert response.status_code == 200
    [report] = sent
    assert report.url.path == "/functions/v1/api/internal/voisen-jobs/job-1"
    assert json.loads(report.content) == {
        "status": "failed",
        "error": forwarded_error,
    }


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="unsigned"),
        pytest.param(
            {"X-Voisen-Timestamp": "1733760000", "X-Voisen-Signature": "0"},
            id="bad signature",
        ),
    ],
)
def test_webhook_with_a_bad_signature_is_refused(client, sent, headers):
    response = post_webhook(client, headers, create_webhook_body())

    assert response.status_code == 403
    assert sent == []


def test_webhook_signed_for_another_body_is_refused(client, sent, sign_voisen):
    headers = sign_voisen(create_webhook_body())

    response = post_webhook(client, headers, create_webhook_body(bpm=90))

    assert response.status_code == 403
    assert sent == []
