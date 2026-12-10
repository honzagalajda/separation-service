import json
import logging

import httpx

from src.utils.config import Config
from src.utils.signing import create_signed_headers

logger = logging.getLogger(__name__)


async def report_to_gateway(
    client: httpx.AsyncClient, config: Config, path: str, result: dict
) -> None:
    """POSTs a signed result to the gateway and logs a failure. `path`
    starts at /api/: Supabase strips GATEWAY_URL's /functions/v1 before
    the gateway sees the call."""
    # Serialized once: the signed bytes are the bytes sent
    body = json.dumps(result).encode()
    headers = {
        "Content-Type": "application/json",
        **create_signed_headers(config.internal_secret, "POST", path, body),
    }
    try:
        response = await client.post(
            f"{config.gateway_url}{path}", content=body, headers=headers
        )
    except httpx.HTTPError:
        logger.exception("The gateway could not be reached: POST %s", path)
        return
    if response.is_error:
        logger.error(
            "The gateway refused POST %s: %s %s",
            path,
            response.status_code,
            response.text,
        )
