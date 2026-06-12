import asyncio
import json
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.cdp.adapter import LanguageModelAdapter

router = APIRouter()
_adapter: LanguageModelAdapter | None = None


def set_adapter(adapter: LanguageModelAdapter) -> None:
    global _adapter
    _adapter = adapter


class ChatRequest(BaseModel):
    prompt: str


@router.post("/api/chat")
async def post_chat(req: ChatRequest) -> StreamingResponse:
    """Fire the prompt then stream SSE events until the model responds."""
    _adapter.fire_prompt(req.prompt)

    async def generator():
        for _ in range(150):           # up to 5 minutes
            await asyncio.sleep(2)
            state = _adapter.poll_result()

            if state.get("error"):
                yield f"event: error\ndata: {json.dumps({'error': state['error']})}\n\n"
                return

            if state.get("result") is not None:
                yield f"data: {json.dumps({'text': state['result']})}\n\n"
                yield "event: done\ndata: {}\n\n"
                return

            yield "event: thinking\ndata: {}\n\n"

        yield f"event: error\ndata: {json.dumps({'error': 'Timed out after 5 minutes'})}\n\n"

    return StreamingResponse(generator(), media_type="text/event-stream")
