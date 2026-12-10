# separation-service

Separator's Python service in front of the VOISEN API. The gateway sends it the MP3 that download-service fetched. The service uploads the MP3 to VOISEN, starts a stem separation and tells the gateway the VOISEN job ID. When VOISEN's webhook arrives, it passes the result (the BPM and each stem's key, or the error) on to the gateway. It also streams finished stems from VOISEN to the gateway.

It stores nothing. The gateway maps each VOISEN job to its separation.

It is a FastAPI app. OpenAPI 3 docs are at `/docs`, and `/openapi.json` is the document.

## Routes

| Route                                                         | Caller          | What it does                                                                                                                                                                   |
| ------------------------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `POST /separations` `{separation_id, audio_url, stems, title}` | gateway, signed | Answers `202`, then uploads the MP3 to VOISEN in 8 MB parts and starts the job. Reports `{voisen_job_id}` to the gateway, or `{status: "failed", error}` if a step fails. `title` is optional. |
| `POST /webhooks/voisen`                                       | VOISEN          | Checks `X-Voisen-Signature` and answers `200`. Then it forwards `done` with `bpm` and `stem_keys`, or `failed` with VOISEN's error, to the gateway.                            |
| `GET /stems/{voisen_job_id}/{stem}`                           | gateway, signed | Streams the stem's FLAC from VOISEN. Passes VOISEN's `404` and `410` through.                                                                                                  |
| `GET /health`                                                 | Render          | `{"ok": true}`                                                                                                                                                                 |
| `GET /docs`                                                   | people          | Swagger UI                                                                                                                                                                     |

Signed routes answer `403` when the signature is missing or wrong, or when `X-Timestamp` is more than 300 s from the service's clock. The spec's "Internal signing" section has the format.

## Environment variables

| Name                    | Value                                                                                                   |
| ----------------------- | ------------------------------------------------------------------------------------------------------- |
| `VOISEN_API_URL`        | VOISEN's base URL, without `/api/v1` and without a trailing slash                                       |
| `VOISEN_API_KEY`        | The API key of Separator's VOISEN account                                                              |
| `VOISEN_WEBHOOK_SECRET` | The secret of that account's VOISEN webhook                                                             |
| `INTERNAL_SECRET`       | The same secret as the gateway's. Both sides sign their calls with it and never send the secret itself. |
| `GATEWAY_URL`           | `https://<project-ref>.supabase.co/functions/v1`                                                        |
| `PORT`                  | Set by Render                                                                                           |

The app reads them at startup and stops if one is missing. It doesn't read a `.env` file.

## Render

- Runtime: Python 3. `.python-version` pins 3.13.
- Build command: `uv sync --locked --no-dev`. Render installs uv itself when `uv.lock` is in the repo root.
- Start command: `uvicorn src.app:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`
- In VOISEN, set the account's webhook URL to `https://<this service>/webhooks/voisen`.

If the deploy log says `uvicorn: command not found`, use `uv run --no-sync uvicorn src.app:app --host 0.0.0.0 --port $PORT` as the start command.

A free instance sleeps when idle, and VOISEN sends its webhook only once. Wake the service before a demo.

## Run locally

```sh
uv sync
VOISEN_API_URL=https://voisen.example VOISEN_API_KEY=key \
VOISEN_WEBHOOK_SECRET=secret INTERNAL_SECRET=secret \
GATEWAY_URL=https://gateway.example/functions/v1 \
uv run uvicorn src.app:app --reload
```

Then open http://127.0.0.1:8000/docs.

## Checks

```sh
uv run black --check -l 79 .
uv run ruff check
uv run pytest
```

The tests fake VOISEN, the gateway and the audio host, so they never call a real service.
