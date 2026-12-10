from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from src.constants.schemas import VoisenJobResult
from src.utils.gateway import report_to_gateway
from src.utils.signing import require_voisen_signature

router = APIRouter()

JOB_FAILED_ERROR = "The separation failed."


@router.post(
    "/webhooks/voisen",
    dependencies=[Depends(require_voisen_signature)],
    summary="VOISEN's job webhook",
    description=(
        "Checks X-Voisen-Signature, the hex HMAC-SHA256 of "
        "`<X-Voisen-Timestamp>.<raw body>` keyed with "
        "VOISEN_WEBHOOK_SECRET.\n\n"
        "Answers 200 before it forwards the result to the gateway at "
        "`POST /api/internal/voisen-jobs/{job_id}`: `done` with `bpm` and "
        "`stem_keys`, or `failed` with VOISEN's error text. VOISEN sends "
        "the webhook once and waits 5 s at most."
    ),
    responses={403: {"description": "Missing, wrong or expired signature."}},
)
def forward_voisen_result(
    job: VoisenJobResult, request: Request, background_tasks: BackgroundTasks
) -> dict:
    background_tasks.add_task(
        report_to_gateway,
        request.app.state.http_client,
        request.app.state.config,
        f"/api/internal/voisen-jobs/{quote(job.job_id, safe='')}",
        create_gateway_result(job),
    )
    return {"ok": True}


def create_gateway_result(job: VoisenJobResult) -> dict:
    """The gateway's body for a finished VOISEN job."""
    if job.status == "completed":
        return {
            "status": "done",
            "bpm": job.bpm,
            "stem_keys": {name: stem.key for name, stem in job.stems.items()},
        }
    return {"status": "failed", "error": job.error or JOB_FAILED_ERROR}
