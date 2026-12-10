import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from src.constants.schemas import Stem
from src.utils.signing import require_internal_signature
from src.utils.voisen import open_stem_stream

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/stems/{voisen_job_id}/{stem}",
    dependencies=[Depends(require_internal_signature)],
    response_class=StreamingResponse,
    summary="Stream one stem (called by the gateway)",
    description=(
        "Signed with INTERNAL_SECRET over the path as sent, with its "
        "percent-encoding, and an empty body: X-Signature is the hex "
        "HMAC-SHA256 of `<X-Timestamp>.GET <path>.`.\n\n"
        "Streams the stem's FLAC from VOISEN with the API key. VOISEN "
        "deletes the files 24 h after the job starts."
    ),
    responses={
        200: {
            "content": {"audio/flac": {}},
            "description": "The stem as FLAC.",
        },
        403: {"description": "Missing, wrong or expired signature."},
        404: {"description": "VOISEN has no such job or stem."},
        410: {"description": "VOISEN has deleted the job's files."},
        502: {"description": "VOISEN answered with another error."},
    },
)
async def stream_stem(
    voisen_job_id: str, stem: Stem, request: Request
) -> StreamingResponse:
    voisen = await open_stem_stream(
        request.app.state.http_client,
        request.app.state.config,
        voisen_job_id,
        stem,
    )
    if voisen.is_success:
        headers = {}
        if "Content-Length" in voisen.headers:
            headers["Content-Length"] = voisen.headers["Content-Length"]
        return StreamingResponse(
            voisen.aiter_raw(),
            media_type="audio/flac",
            headers=headers,
            background=BackgroundTask(voisen.aclose),
        )

    await voisen.aclose()
    if voisen.status_code in (404, 410):
        raise HTTPException(voisen.status_code)
    logger.error(
        "VOISEN refused stem %s of job %s: %s",
        stem,
        voisen_job_id,
        voisen.status_code,
    )
    raise HTTPException(502)
