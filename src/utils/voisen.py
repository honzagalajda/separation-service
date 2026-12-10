import gc
import logging
from collections.abc import AsyncIterator
from urllib.parse import quote

import httpx

from src.utils.config import Config

logger = logging.getLogger(__name__)

# VOISEN takes parts of 5 to 64 MB, one at a time
PART_BYTES = 8 * 1024 * 1024


async def call_voisen(
    client: httpx.AsyncClient, config: Config, method: str, path: str, **kwargs
) -> dict:
    """Calls the VOISEN API and returns its JSON. Raises on a non-2xx."""
    response = await client.request(
        method,
        f"{config.voisen_api_url}{path}",
        headers={"Authorization": f"Bearer {config.voisen_api_key}"},
        **kwargs,
    )
    if response.is_error:
        logger.error(
            "VOISEN refused %s %s: %s %s",
            method,
            path,
            response.status_code,
            response.text,
        )
    response.raise_for_status()
    return response.json()


async def split_into_parts(
    chunks: AsyncIterator[bytes], size: int
) -> AsyncIterator[bytes]:
    """Regroups a byte stream into parts of `size` bytes. The last part
    may be smaller."""
    buffer = bytearray()
    async for chunk in chunks:
        buffer += chunk
        while len(buffer) >= size:
            part = bytes(memoryview(buffer)[:size])
            # Keeps only the part being sent in memory
            del buffer[:size]
            yield part
            del part
    if buffer:
        part = bytes(buffer)
        del buffer
        yield part


async def upload_to_voisen(
    client: httpx.AsyncClient,
    config: Config,
    chunks: AsyncIterator[bytes],
    filename: str,
) -> str:
    """Uploads the stream to VOISEN in sequential 8 MB parts. Returns the
    upload_id of the completed upload."""
    upload = await call_voisen(
        client,
        config,
        "POST",
        "/api/v1/uploads/init",
        json={"filename": filename},
    )
    upload_id = upload["upload_id"]
    part_number = 0
    async for part in split_into_parts(chunks, PART_BYTES):
        part_number += 1
        await call_voisen(
            client,
            config,
            "PUT",
            "/api/v1/uploads/chunk",
            params={"upload_id": upload_id, "part_number": part_number},
            content=part,
        )
        # Frees the part now: httpx keeps it in a request/response cycle
        del part
        gc.collect()
    await call_voisen(
        client,
        config,
        "POST",
        "/api/v1/uploads/complete",
        json={"upload_id": upload_id},
    )
    return upload_id


async def start_voisen_job(
    client: httpx.AsyncClient,
    config: Config,
    upload_id: str,
    stems: list[str],
    original_name: str,
) -> str:
    """Starts the separation of a completed upload. Returns the job_id."""
    job = await call_voisen(
        client,
        config,
        "POST",
        "/api/v1/jobs",
        json={
            "upload_id": upload_id,
            "stems": [{"name": stem, "dry": False} for stem in stems],
            "original_name": original_name,
        },
    )
    return job["job_id"]


async def open_stem_stream(
    client: httpx.AsyncClient, config: Config, job_id: str, stem: str
) -> httpx.Response:
    """VOISEN's response for one stem's FLAC, with the body not read yet.
    The caller closes it."""
    request = client.build_request(
        "GET",
        f"{config.voisen_api_url}/api/v1/jobs/{quote(job_id, safe='')}"
        f"/files/{stem}",
        headers={"Authorization": f"Bearer {config.voisen_api_key}"},
    )
    return await client.send(request, stream=True)
