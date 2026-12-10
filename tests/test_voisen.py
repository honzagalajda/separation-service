import asyncio
import gc

import httpx

from src.utils import voisen
from src.utils.config import create_config


def test_each_part_is_freed_without_waiting_for_the_cycle_collector(
    monkeypatch,
):
    freed = []

    class TrackedPart(bytes):
        def __del__(self):
            freed.append(bytes(self))

    freed_before_part_2_was_built = []

    async def split_into_tracked_parts(chunks, size):
        yield TrackedPart(b"part 1")
        freed_before_part_2_was_built.extend(freed)
        yield TrackedPart(b"part 2")

    def answer_upload(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"upload_id": "up-1"})

    async def upload() -> None:
        transport = httpx.MockTransport(answer_upload)
        async with httpx.AsyncClient(transport=transport) as client:
            await voisen.upload_to_voisen(
                client, create_config(), None, "a.mp3"
            )

    monkeypatch.setattr(voisen, "split_into_parts", split_into_tracked_parts)
    # Off, so only the upload's own gc.collect() can free the part
    gc.disable()
    try:
        asyncio.run(upload())
    finally:
        gc.enable()

    assert freed_before_part_2_was_built == [b"part 1"]
    assert freed == [b"part 1", b"part 2"]
