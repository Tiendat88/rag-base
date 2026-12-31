"""The web API and MCP: sign-in, and that both respect it."""

import json

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from ragbase import access, agent, api, auth, llm, mcp_server
from ragbase.config import settings

LOCAL = "http://localhost:8000"


def test_local_mode_answers_this_machine_only(store):
    assert TestClient(api.app, base_url=LOCAL).get("/api/me").json()["email"] == "admin@example.com"
    assert TestClient(api.app, base_url="http://evil.example").get("/api/me").status_code == 403


def test_tokens(store, monkeypatch):
    monkeypatch.setattr(settings(), "auth_mode", "token")
    c = TestClient(api.app, base_url="http://docs.example")
    assert c.get("/api/me").status_code == 401
    token = auth.create("staff@example.com")
    me = {"Authorization": f"Bearer {token}"}
    assert c.get("/api/me", headers=me).json()["email"] == "staff@example.com"
    rows = c.get("/api/documents", headers=me).json()
    assert rows and not any("Salary" in r["path"] for r in rows) and "groups" not in rows[0]
    auth.revoke("staff@example.com")
    assert c.get("/api/me", headers=me).status_code == 401


def test_hidden_and_missing_documents_look_the_same(store, monkeypatch):
    from ragbase import search

    salaries = next(d["id"] for d in search.documents(access.viewer("admin@example.com")) if "Salary" in d["path"])
    monkeypatch.setattr(settings(), "local_user", "staff@example.com")
    c = TestClient(api.app, base_url=LOCAL)
    a, b = c.get(f"/api/documents/{salaries}"), c.get("/api/documents/0000")
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (404, a.json())


def events(text):
    return [(e.split("\n")[0][7:], json.loads(e.split("\n")[1][6:])) for e in text.strip().split("\n\n")]


def test_ask_streams_and_feedback_is_saved(store, monkeypatch):
    def turn(messages, system, tools, may_call, on_text, usage):
        from types import SimpleNamespace as Obj

        on_text("15 days [D1]")
        return Obj(stop_reason="end_turn", content=[Obj(type="text", text="15 days [D1]")])

    monkeypatch.setattr(llm, "turn", turn)
    monkeypatch.setattr(llm, "client", lambda: None)
    c = TestClient(api.app, base_url=LOCAL)
    got = events(c.post("/api/ask", json={"question": "annual leave full-time"}).text)
    assert ("draft", "15 days [D1]") in got and got[-1][0] == "done"
    done = got[-1][1]
    assert done["sources"][0]["path"].startswith("Handbook")
    assert c.post("/api/feedback", json={"question_id": done["question_id"], "verdict": "bad"}).json() == {"ok": True}
    monkeypatch.setattr(settings(), "local_user", "staff@example.com")
    assert c.post("/api/feedback", json={"question_id": done["question_id"], "verdict": "good"}).status_code == 404


def test_errors_reach_the_page_as_text(store, monkeypatch):
    def broken(*_, **__):
        raise agent.Failed("no luck")

    monkeypatch.setattr(agent, "answer", broken)
    c = TestClient(api.app, base_url=LOCAL)
    assert events(c.post("/api/ask", json={"question": "x"}).text) == [("error", "no luck")]


def test_mcp_tools(store, monkeypatch):
    monkeypatch.setattr(settings(), "local_user", "staff@example.com")

    async def go():
        async with Client(mcp_server.build()) as c:
            tools = {t.name for t in (await c.list_tools()).tools}
            assert tools == {"search", "read_document", "query_table", "find_files", "browse"}
            found = (await c.call_tool("search", {"query": "swollen battery"})).content[0].text
            assert "Workshop manual" in found and "url: file:///" in found
            files = (await c.call_tool("find_files", {"query": "repair orders"})).content[0].text
            doc_id = files.split("document_id: ")[1].split(" ")[0]
            where = [{"column": "Status", "op": "is", "value": "Waiting for parts"}]
            assert (
                "14 rows match"
                in (await c.call_tool("query_table", {"document_id": doc_id, "where": where})).content[0].text
            )
            assert "Salary" not in (await c.call_tool("find_files", {"query": "salary bands"})).content[0].text

    anyio.run(go)


@pytest.mark.parametrize("signed_in", [True, False])
def test_mcp_over_http_needs_a_token(store, monkeypatch, signed_in):
    from starlette.applications import Starlette
    from starlette.routing import Mount

    monkeypatch.setattr(settings(), "auth_mode", "token")
    server = mcp_server.build(http=True)
    app = Starlette(routes=[Mount("/", mcp_server.http_app(server))], lifespan=lambda _: server.session_manager.run())
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "find_files", "arguments": {"query": "salary leave"}},
    }
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
    if signed_in:
        headers["Authorization"] = f"Bearer {auth.create('staff@example.com')}"
    with TestClient(app, base_url=LOCAL) as c:
        r = c.post("/mcp", json=body, headers=headers)
    if not signed_in:
        assert r.status_code == 401
        return
    text = r.json()["result"]["content"][0]["text"]
    assert "Leave policy" in text and "Salary" not in text
