import hashlib
import hmac
import time

from fastapi import HTTPException, Request, status

SIGNATURE_MAX_AGE_SECONDS = 300


def create_signature(key: str, message: bytes) -> str:
    """Lowercase hex HMAC-SHA256, keyed with the UTF-8 bytes of `key`."""
    return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


def create_internal_signature(
    secret: str, timestamp: str, method: str, path: str, body: bytes
) -> str:
    """Signature of `<timestamp>.<METHOD> <path>.<body>` (spec: Internal
    signing)."""
    message = f"{timestamp}.{method.upper()} {path}.".encode() + body
    return create_signature(secret, message)


def is_signature_fresh(timestamp: str) -> bool:
    """True when the Unix-seconds timestamp is within 300 s of now."""
    try:
        return abs(time.time() - int(timestamp)) <= SIGNATURE_MAX_AGE_SECONDS
    except (ValueError, OverflowError):
        return False


def is_same_signature(given: str, expected: str) -> bool:
    # Bytes: compare_digest raises on a non-ASCII str from a header
    return hmac.compare_digest(given.encode(), expected.encode())


def is_valid_internal_signature(
    secret: str,
    timestamp: str | None,
    signature: str | None,
    method: str,
    path: str,
    body: bytes,
) -> bool:
    """Checks X-Timestamp and X-Signature of a call from the gateway."""
    return (
        timestamp is not None
        and signature is not None
        and is_signature_fresh(timestamp)
        and is_same_signature(
            signature,
            create_internal_signature(secret, timestamp, method, path, body),
        )
    )


def is_valid_voisen_signature(
    secret: str, timestamp: str | None, signature: str | None, body: bytes
) -> bool:
    """Checks X-Voisen-Timestamp and X-Voisen-Signature of VOISEN's
    webhook: the HMAC of `<timestamp>.<raw body>`."""
    return (
        timestamp is not None
        and signature is not None
        and is_signature_fresh(timestamp)
        and is_same_signature(
            signature,
            create_signature(secret, f"{timestamp}.".encode() + body),
        )
    )


def create_signed_headers(
    secret: str, method: str, path: str, body: bytes
) -> dict[str, str]:
    """X-Timestamp and X-Signature for a call to the gateway. The secret
    itself is never sent."""
    timestamp = str(int(time.time()))
    signature = create_internal_signature(
        secret, timestamp, method, path, body
    )
    return {"X-Timestamp": timestamp, "X-Signature": signature}


async def require_internal_signature(request: Request) -> None:
    """Dependency that answers 403 unless the gateway signed this call."""
    if not is_valid_internal_signature(
        request.app.state.config.internal_secret,
        request.headers.get("X-Timestamp"),
        request.headers.get("X-Signature"),
        request.method,
        # The path as sent: request.url.path is percent-decoded. latin-1
        # never fails, and a non-ASCII path can't match the signature.
        request.scope["raw_path"].decode("latin-1"),
        await request.body(),
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid signature")


async def require_voisen_signature(request: Request) -> None:
    """Dependency that answers 403 unless VOISEN signed this webhook."""
    if not is_valid_voisen_signature(
        request.app.state.config.voisen_webhook_secret,
        request.headers.get("X-Voisen-Timestamp"),
        request.headers.get("X-Voisen-Signature"),
        await request.body(),
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid signature")
