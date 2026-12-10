import hashlib
import hmac
import time

import pytest

from src.utils.signing import (
    create_internal_signature,
    is_valid_internal_signature,
    is_valid_voisen_signature,
)

SECRET = "internal-secret"
WEBHOOK_SECRET = "voisen-webhook-secret"
BODY = b'{"separation_id":"1"}'

# The spec's test vector (spec.md, "Internal signing")
VECTOR_KEY = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
VECTOR_PATH = "/api/internal/downloads/0b6f3c2e-6f1a-4c55-9a51-2f7d0d1c9e11"
VECTOR_BODY = (
    '{"status":"done","audio_url":"https://x/a.mp3","title":"Café ☕"}'
).encode()
VECTOR_SIGNATURE = (
    "d4553088b4e83453cd939762397240d4a65419540e63f7802c9f30461aa2e230"
)


def test_internal_signature_reproduces_the_spec_test_vector():
    signature = create_internal_signature(
        VECTOR_KEY, "1733760000", "POST", VECTOR_PATH, VECTOR_BODY
    )

    assert signature == VECTOR_SIGNATURE


def create_expected_signature(timestamp: str, path: str, body: bytes) -> str:
    # Built from the spec's format by hand, not with the code under test
    message = f"{timestamp}.POST {path}.".encode() + body
    return hmac.new(SECRET.encode(), message, hashlib.sha256).hexdigest()


def test_internal_signature_check_accepts_a_fresh_valid_signature():
    timestamp = str(int(time.time()))
    signature = create_expected_signature(timestamp, "/separations", BODY)

    assert is_valid_internal_signature(
        SECRET, timestamp, signature, "POST", "/separations", BODY
    )


# Read at collection: the suite runs well within the 300 s window. 310,
# not 301: seconds pass between collection and the check
NOW = str(int(time.time()))
OLD = str(int(NOW) - 310)
AHEAD = str(int(NOW) + 310)


@pytest.mark.parametrize(
    ("timestamp", "signature"),
    [
        pytest.param(None, None, id="missing headers"),
        pytest.param(NOW, None, id="missing signature"),
        pytest.param(
            None,
            create_expected_signature(NOW, "/separations", BODY),
            id="missing timestamp",
        ),
        pytest.param(NOW, "0" * 64, id="wrong signature"),
        pytest.param(NOW, "é" * 64, id="non-ASCII signature"),
        pytest.param(
            OLD,
            create_expected_signature(OLD, "/separations", BODY),
            id="timestamp over 300 s old",
        ),
        pytest.param(
            AHEAD,
            create_expected_signature(AHEAD, "/separations", BODY),
            id="timestamp over 300 s ahead",
        ),
        pytest.param(
            "soon",
            create_expected_signature("soon", "/separations", BODY),
            id="timestamp not a number",
        ),
        pytest.param(
            "9" * 400,
            create_expected_signature("9" * 400, "/separations", BODY),
            id="timestamp too big for a float",
        ),
    ],
)
def test_internal_signature_check_refuses(timestamp, signature):
    assert not is_valid_internal_signature(
        SECRET, timestamp, signature, "POST", "/separations", BODY
    )


def test_internal_signature_check_refuses_another_path_or_body():
    timestamp = str(int(time.time()))
    signature = create_expected_signature(timestamp, "/separations", BODY)

    assert not is_valid_internal_signature(
        SECRET, timestamp, signature, "POST", "/stems/a/vocals", BODY
    )
    assert not is_valid_internal_signature(
        SECRET, timestamp, signature, "POST", "/separations", BODY + b" "
    )


def create_voisen_signature(timestamp: str, body: bytes) -> str:
    # As VOISEN signs its webhook: hex HMAC-SHA256 of "<timestamp>.<body>"
    message = timestamp.encode() + b"." + body
    return hmac.new(
        WEBHOOK_SECRET.encode(), message, hashlib.sha256
    ).hexdigest()


def test_voisen_signature_check_accepts_a_fresh_valid_signature():
    signature = create_voisen_signature(NOW, BODY)

    assert is_valid_voisen_signature(WEBHOOK_SECRET, NOW, signature, BODY)


@pytest.mark.parametrize(
    ("timestamp", "signature", "body"),
    [
        pytest.param(None, None, BODY, id="missing headers"),
        pytest.param(NOW, None, BODY, id="missing signature"),
        pytest.param(
            None, create_voisen_signature(NOW, BODY), BODY, id="no timestamp"
        ),
        pytest.param(NOW, "0" * 64, BODY, id="wrong signature"),
        pytest.param(
            NOW,
            create_voisen_signature(NOW, BODY),
            BODY + b" ",
            id="changed body",
        ),
        pytest.param(
            OLD,
            create_voisen_signature(OLD, BODY),
            BODY,
            id="timestamp over 300 s old",
        ),
    ],
)
def test_voisen_signature_check_refuses(timestamp, signature, body):
    assert not is_valid_voisen_signature(
        WEBHOOK_SECRET, timestamp, signature, body
    )
