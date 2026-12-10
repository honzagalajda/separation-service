import httpx
import pytest

VOISEN_FILE_URL = "https://voisen.test/api/v1/jobs/job-1/files/vocals"


def create_flac_response(request: httpx.Request) -> httpx.Response:
    # stream=, not content=: httpx would read content= up front, unlike a
    # real response, and the raw stream would count as used
    return httpx.Response(
        200,
        stream=httpx.ByteStream(b"fLaC stem"),
        headers={"Content-Type": "audio/flac", "Content-Length": "9"},
    )


def get_stem(client, sign_internal, path: str):
    return client.get(path, headers=sign_internal("GET", path))


def test_stem_is_streamed_from_voisen(client, sent, routes, sign_internal):
    routes[f"GET {VOISEN_FILE_URL}"] = create_flac_response

    response = get_stem(client, sign_internal, "/stems/job-1/vocals")

    assert response.status_code == 200
    assert response.content == b"fLaC stem"
    assert response.headers["Content-Type"] == "audio/flac"
    assert response.headers["Content-Length"] == "9"
    [voisen] = sent
    assert str(voisen.url) == VOISEN_FILE_URL
    assert voisen.headers["Authorization"] == "Bearer voisen-key"


def test_stem_signature_covers_the_path_as_sent(
    client, sent, routes, sign_internal
):
    # The gateway encodes the job ID: the check must use the raw path
    routes["GET https://voisen.test/api/v1/jobs/job%3A1/files/vocals"] = (
        create_flac_response
    )

    response = get_stem(client, sign_internal, "/stems/job%3A1/vocals")

    assert response.status_code == 200
    [voisen] = sent
    assert voisen.url.raw_path == b"/api/v1/jobs/job%3A1/files/vocals"


@pytest.mark.parametrize(
    ("voisen_status", "status"),
    [
        pytest.param(404, 404, id="unknown job or stem"),
        pytest.param(410, 410, id="files deleted after 24 h"),
        pytest.param(500, 502, id="VOISEN error"),
    ],
)
def test_voisen_refusal_is_passed_on(
    client, routes, sign_internal, voisen_status, status
):
    def refuse_stem(request: httpx.Request) -> httpx.Response:
        return httpx.Response(voisen_status, json={"error": "VOISEN's reason"})

    routes[f"GET {VOISEN_FILE_URL}"] = refuse_stem

    response = get_stem(client, sign_internal, "/stems/job-1/vocals")

    assert response.status_code == status


def test_unsigned_stem_request_is_refused(client, sent):
    response = client.get("/stems/job-1/vocals")

    assert response.status_code == 403
    assert sent == []


def test_stem_signed_for_another_stem_is_refused(client, sent, sign_internal):
    headers = sign_internal("GET", "/stems/job-1/vocals")

    response = client.get("/stems/job-1/drums", headers=headers)

    assert response.status_code == 403
    assert sent == []
