"""The server: a small JSON API for your own interface, and MCP at /mcp. There is no web page on purpose; see docs/06-api.md."""

from __future__ import annotations

import json
import logging
import queue
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Any, Literal

import anthropic
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ragbase import access, agent, auth, db, llm, mcp_server, search
from ragbase.config import settings

log = logging.getLogger(__name__)
mcp = mcp_server.build(http=True)
mcp_app = mcp_server.http_app(mcp)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():  # a mounted app does not start its own session manager
        yield
    db.close()


app = FastAPI(title="ragbase", lifespan=lifespan)


def person(request: Request) -> access.Viewer:
    if settings().auth_mode == "local":
        if not auth.here(request.headers.get("host", "")):
            raise HTTPException(403, "AUTH_MODE=local serves this machine only. Set AUTH_MODE=token to share it.")
        return access.viewer(settings().local_user)
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    email = auth.email_of(token.strip()) if kind.lower() == "bearer" else None
    if not email:
        raise HTTPException(401, "Sign in with your token.", headers={"WWW-Authenticate": "Bearer"})
    return access.viewer(email)


Person = Annotated[access.Viewer, Depends(person)]


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=50_000)


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    history: list[Message] = Field(default=[], max_length=50)


class Verdict(BaseModel):
    question_id: int
    verdict: Literal["good", "bad"]
    comment: str = Field("", max_length=2000)


@app.get("/healthz")
def health() -> dict[str, bool]:
    with db.connect() as c:
        c.execute("select 1")
    return {"ok": True}


@app.get("/api/me")
def me(who: Person) -> dict[str, Any]:
    return {"email": who.email, "groups": who.groups, "documents": len(search.documents(who)), "answers": llm.ready()}


@app.post("/api/ask")
def ask(body: Ask, who: Person) -> StreamingResponse:
    """Server-sent events: step (what it is doing), draft (text so far, null = start over), done or error."""
    events: queue.Queue[tuple[str, Any] | None] = queue.Queue()

    def work() -> None:
        try:
            on = agent.Events(step=lambda t: events.put(("step", t)), draft=lambda t: events.put(("draft", t)))
            history = [m.model_dump() for m in body.history]
            res = agent.answer(who, body.question, history, on, channel="api")
            done = {"text": res.text, "sources": [asdict(s) for s in res.sources], "question_id": res.question_id}
            events.put(("done", done | {"seconds": res.seconds, "unsupported": res.unsupported}))
        except (llm.NoKey, agent.Failed) as e:
            events.put(("error", str(e)))
        except anthropic.APIError as e:
            log.exception("Claude API")
            events.put(("error", f"The model service failed ({type(e).__name__}). Try again in a moment."))
        except Exception:
            log.exception("ask")
            events.put(("error", "Something went wrong on the server. The details are in its log."))
        finally:
            events.put(None)

    def stream() -> Iterator[str]:
        threading.Thread(target=work, daemon=True).start()
        while (e := events.get()) is not None:
            yield f"event: {e[0]}\ndata: {json.dumps(e[1], ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/api/search")
def find(q: str, who: Person, limit: int = 10) -> list[dict[str, Any]]:
    return [asdict(h) for h in search.search(who, q[:2000], max(1, min(limit, 30)))]


@app.get("/api/documents")
def documents(who: Person) -> list[dict[str, Any]]:
    rows = search.documents(who)
    return rows if who.admin else [{k: v for k, v in r.items() if k != "groups"} for r in rows]


@app.get("/api/documents/{doc_id}")
def document(doc_id: str, who: Person, start: int = 0) -> dict[str, Any]:
    page = search.read(who, doc_id, start=start, max_chars=60_000)
    if not page:
        raise HTTPException(404, "No such document, or you may not read it.")
    return asdict(page)


@app.post("/api/feedback")
def feedback(body: Verdict, who: Person) -> dict[str, bool]:
    """Only on one's own questions."""
    with db.connect() as c:
        n = c.execute(
            "update questions set verdict = %s, comment = %s where id = %s and email = %s",
            (body.verdict, body.comment, body.question_id, who.email),
        ).rowcount
    if not n:
        raise HTTPException(404, "No such question.")
    return {"ok": True}


app.mount("/", mcp_app)  # last: it matches every path that is left, and serves /mcp
