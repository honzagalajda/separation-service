import logging

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Request

from src.constants.schemas import SeparationRequest
from src.utils.config import Config
from src.utils.gateway import report_to_gateway
from src.utils.signing import require_internal_signature
from src.utils.voisen import start_voisen_job, upload_to_voisen

logger = logging.getLogger(__name__)
router = APIRouter()

START_FAILED_ERROR = "The separation could not start. Try again in a minute."


@router.post(
    "/separations",
    status_code=202,
    dependencies=[Depends(require_internal_signature)],
    summary="Start a separation (called by the gateway)",
    description=(
        "Signed with INTERNAL_SECRET: X-Signature is the hex HMAC-SHA256 "
        "of `<X-Timestamp>.POST /separations.<raw body>`.\n\n"
        "Answers 202 right away. Then the service downloads `audio_url`, "
        "uploads it to VOISEN in 8 MB parts and starts the job. It sends "
        "`{voisen_job_id}` to the gateway at "
        "`POST /api/internal/separations/{separation_id}`, or "
        '`{status: "failed", error}` if any step fails.'
    ),
    responses={
        202: {"description": "Accepted. The result goes to the gateway."},
        403: {"description": "Missing, wrong or expired signature."},
    },
)
def start_separation(
    separation: SeparationRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> None:
    background_tasks.add_task(
        run_separation,
        request.app.state.http_client,
        request.app.state.config,
        separation,
    )


async def run_separation(
    client: httpx.AsyncClient, config: Config, separation: SeparationRequest
) -> None:
    """Uploads the audio to VOISEN, starts the job and reports its ID to
    the gateway, or reports that it failed."""
    separation_id = str(separation.separation_id)
    path = f"/api/internal/separations/{separation_id}"
    try:
        # Download links may redirect to the file's storage
        async with client.stream(
            "GET", str(separation.audio_url), follow_redirects=True
        ) as audio:
            audio.raise_for_status()
            upload_id = await upload_to_voisen(
                client, config, audio.aiter_bytes(), f"{separation_id}.mp3"
            )
        job_id = await start_voisen_job(
            client,
            config,
            upload_id,
            separation.stems,
            separation.title or separation_id,
        )
    # Any error: the row must not wait for a job that never started
    except Exception:
        logger.exception("Separation %s could not start", separation_id)
        await report_to_gateway(
            client,
            config,
            path,
            {"status": "failed", "error": START_FAILED_ERROR},
        )
        return
    await report_to_gateway(client, config, path, {"voisen_job_id": job_id})
