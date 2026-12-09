"""KB similar-ticket tests (mocked embeddings, isolated tmp DB/Chroma)."""

from __future__ import annotations

import hashlib
import os
from typing import Any

# test-only secret before app import
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")
os.environ.setdefault("KB_AUTOINDEX", "false")
os.environ.setdefault("GEMINI_API_KEY", "")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.seed as seed_module
from app.database import Base, get_db
from app.kb.store import KBStore, get_kb_store, reset_kb_store_for_tests
from app.main import app
from app.models import Comment, Ticket, User, utc_now
from app.sla import calculate_sla_due_at

PROBLEM_MEDIA_TYPE = "application/problem+json"
EMPLOYEE_PASSWORD = "employee-pass-2026"
AGENT_PASSWORD = "agent-pass-2026"


class FakeEmbeddingProvider:
    """Deterministic hash bag-of-words embeddings for tests (no network)."""

    def __init__(self, dims: int = 64) -> None:
        self.dims = dims
        self.document_calls: list[list[str]] = []
        self.query_calls: list[str] = []

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dims
        for token in (text or "").lower().split():
            digest = hashlib.md5(token.encode("utf-8")).digest()  # nosec B324 - test-only deterministic vector
            idx = int.from_bytes(digest[:2], "little") % self.dims
            vec[idx] += 1.0
        norm = sum(v * v for v in vec) ** 0.5
        if norm == 0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.document_calls.append(list(texts))
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return self._embed(text)


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_user(client: TestClient, *, email: str, password: str, name: str = "User") -> dict[str, Any]:
    res = client.post("/auth/register", json={"name": name, "email": email, "password": password})
    assert res.status_code == 201, res.text
    return res.json()


def login(client: TestClient, *, email: str, password: str) -> str:
    res = client.post("/auth/token", data={"username": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def make_agent(db: Session, *, email: str = "agent@example.com", password: str = AGENT_PASSWORD) -> User:
    from app.auth import hash_password

    user = User(name="Agent", email=email, password_hash=hash_password(password), role="agent")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_ticket(
    db: Session,
    *,
    reporter: User,
    title: str,
    description: str,
    status: str = "resolved",
    category: str = "it",
    priority: str = "medium",
    suggested_reply: str | None = None,
) -> Ticket:
    now = utc_now()
    t = Ticket(
        title=title,
        description=description,
        status=status,
        priority=priority,
        category=category,
        suggested_reply=suggested_reply,
        reporter_id=reporter.id,
        created_at=now,
        updated_at=now,
        sla_due_at=calculate_sla_due_at(now, priority),
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def add_comment(db: Session, *, ticket: Ticket, author: User, body: str) -> Comment:
    c = Comment(ticket_id=ticket.id, author_id=author.id, body=body)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def assert_problem(response: Any, *, status_code: int, instance: str) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["status"] == status_code
    assert body["instance"] == instance
    return body


@pytest.fixture()
def test_engine(tmp_path) -> Engine:
    engine = create_engine(
        f"sqlite+pysqlite:///{(tmp_path / 'kb_test.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def fake_provider() -> FakeEmbeddingProvider:
    return FakeEmbeddingProvider()


@pytest.fixture()
def kb_store(tmp_path, fake_provider: FakeEmbeddingProvider) -> KBStore:
    return KBStore(
        persist_path=tmp_path / "chroma",
        collection_name="test_resolved_tickets",
        embedding_provider=fake_provider,
        top_k=3,
        embed_batch_size=100,
    )


@pytest.fixture()
def client(session_factory: sessionmaker[Session], kb_store: KBStore) -> TestClient:
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    reset_kb_store_for_tests()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_kb_store] = lambda: kb_store
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_kb_store, None)
        reset_kb_store_for_tests()


def seed_basic(db: Session) -> dict[str, Any]:
    agent = make_agent(db, email="grace@example.com")
    ada = User(name="Ada", email="ada@example.com", password_hash="x", role="employee")
    db.add(ada)
    db.commit()
    db.refresh(ada)

    vpn = create_ticket(
        db,
        reporter=ada,
        title="VPN disconnects every few minutes on hotel Wi-Fi",
        description="VPN drops after 2-3 minutes when using hotel wifi.",
        status="resolved",
        category="it",
    )
    add_comment(db, ticket=vpn, author=agent, body="Switch VPN client to TCP 443 and re-import profile.")

    pw = create_ticket(
        db,
        reporter=ada,
        title="Cannot reset SSO password",
        description="Password reset link fails for SSO account.",
        status="resolved",
        category="access",
    )
    add_comment(db, ticket=pw, author=agent, body="Reset SSO account and clear stale sessions.")

    billing = create_ticket(
        db,
        reporter=ada,
        title="Invoice total incorrect",
        description="Invoice shows wrong total after discount.",
        status="resolved",
        category="billing",
    )
    add_comment(db, ticket=billing, author=agent, body="Reissued corrected invoice and applied credit.")

    open_ticket = create_ticket(
        db,
        reporter=ada,
        title="VPN still disconnecting now",
        description="Open ticket about VPN disconnects on wifi.",
        status="open",
        category="it",
    )

    return {"agent": agent, "ada": ada, "vpn": vpn, "pw": pw, "billing": billing, "open": open_ticket}


# ---------------------------------------------------------------------------
# US1 - POST /kb/similar
# ---------------------------------------------------------------------------


def test_similar_requires_auth(client: TestClient) -> None:
    res = client.post("/kb/similar", json={"query": "vpn disconnects"})
    assert_problem(res, status_code=401, instance="/kb/similar")


def test_similar_validates_query(client: TestClient) -> None:
    register_user(client, email="u1@example.com", password=EMPLOYEE_PASSWORD)
    token = login(client, email="u1@example.com", password=EMPLOYEE_PASSWORD)
    for payload in [{"query": ""}, {"query": "   "}, {"query": "x" * 2001}, {}]:
        res = client.post("/kb/similar", headers=auth_headers(token), json=payload)
        assert res.status_code == 422, res.text


def test_similar_returns_top_matches_excludes_open_and_orders(
    client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore
) -> None:
    with session_factory() as db:
        data = seed_basic(db)
        kb_store.reindex(db)
        vpn_id = data["vpn"].id
        open_id = data["open"].id

    register_user(client, email="u2@example.com", password=EMPLOYEE_PASSWORD)
    token = login(client, email="u2@example.com", password=EMPLOYEE_PASSWORD)
    res = client.post(
        "/kb/similar",
        headers=auth_headers(token),
        json={"query": "VPN disconnects every few minutes on hotel wifi"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert "items" in body
    items = body["items"]
    assert 1 <= len(items) <= 3
    # best match is VPN ticket
    assert items[0]["ticket_id"] == vpn_id
    # no open tickets
    assert all(item["status"] in {"resolved", "closed"} for item in items)
    assert open_id not in [item["ticket_id"] for item in items]
    # shape/bounds
    for item in items:
        assert set(item.keys()) == {
            "ticket_id", "title", "category", "status", "resolution_snippet", "similarity", "navigable"
        }
        assert 0.0 <= item["similarity"] <= 1.0
        assert isinstance(item["navigable"], bool)
        assert item["resolution_snippet"]
    # deterministic ordering
    sims = [(-i["similarity"], i["ticket_id"]) for i in items]
    assert sims == sorted(sims)


def test_similar_excludes_ticket_and_handles_unknown_exclusion(
    client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore
) -> None:
    with session_factory() as db:
        data = seed_basic(db)
        kb_store.reindex(db)
        vpn_id = data["vpn"].id

    register_user(client, email="u3@example.com", password=EMPLOYEE_PASSWORD)
    token = login(client, email="u3@example.com", password=EMPLOYEE_PASSWORD)
    res = client.post(
        "/kb/similar",
        headers=auth_headers(token),
        json={"query": "VPN disconnects every few minutes on hotel wifi", "exclude_ticket_id": vpn_id},
    )
    assert res.status_code == 200, res.text
    ids = [i["ticket_id"] for i in res.json()["items"]]
    assert vpn_id not in ids

    # unknown exclusion is no-op
    res2 = client.post(
        "/kb/similar",
        headers=auth_headers(token),
        json={"query": "VPN disconnects every few minutes on hotel wifi", "exclude_ticket_id": 999999},
    )
    assert res2.status_code == 200, res2.text
    assert len(res2.json()["items"]) >= 1


def test_similar_masks_pii_in_snippet(client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore) -> None:
    with session_factory() as db:
        data = seed_basic(db)
        pii_ticket = create_ticket(
            db,
            reporter=data["ada"],
            title="Email login issue with contact",
            description="Cannot login to email account.",
            status="resolved",
            category="access",
        )
        add_comment(db, ticket=pii_ticket, author=data["agent"], body="Contact user at person@example.com or +1 555 010 2030 then reset password.")
        kb_store.reindex(db)

    register_user(client, email="u4@example.com", password=EMPLOYEE_PASSWORD)
    token = login(client, email="u4@example.com", password=EMPLOYEE_PASSWORD)
    res = client.post(
        "/kb/similar",
        headers=auth_headers(token),
        json={"query": "email login issue contact reset password"},
    )
    assert res.status_code == 200
    snippets = " ".join(i["resolution_snippet"] for i in res.json()["items"])
    assert "person@example.com" not in snippets
    assert "555-010-2030" not in snippets
    assert "+1 555 010 2030" not in snippets


def test_similar_returns_503_problem_when_provider_unavailable(
    client: TestClient, session_factory: sessionmaker[Session], tmp_path, kb_store: KBStore
) -> None:
    class BrokenProvider:
        def embed_documents(self, texts):
            raise RuntimeError("boom")
        def embed_query(self, text):
            raise RuntimeError("boom")

    good = KBStore(
        persist_path=tmp_path / "chroma_broken",
        collection_name="broken",
        embedding_provider=FakeEmbeddingProvider(),
        top_k=3,
        embed_batch_size=100,
    )
    with session_factory() as db:
        seed_basic(db)
        good.reindex(db)

    broken = KBStore(
        persist_path=tmp_path / "chroma_broken",
        collection_name="broken",
        embedding_provider=BrokenProvider(),
        top_k=3,
        embed_batch_size=100,
    )
    previous = app.dependency_overrides.get(get_kb_store)
    app.dependency_overrides[get_kb_store] = lambda: broken
    try:
        register_user(client, email="u5@example.com", password=EMPLOYEE_PASSWORD)
        token = login(client, email="u5@example.com", password=EMPLOYEE_PASSWORD)
        res = client.post("/kb/similar", headers=auth_headers(token), json={"query": "vpn disconnects"})
        body = assert_problem(res, status_code=503, instance="/kb/similar")
        assert body["title"] == "Service Unavailable"
        assert "temporarily unavailable" in body["detail"].lower()
    finally:
        if previous is not None:
            app.dependency_overrides[get_kb_store] = previous
        else:
            app.dependency_overrides.pop(get_kb_store, None)


def test_similar_navigable_for_agent_and_not_for_other_employee(
    client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore
) -> None:
    with session_factory() as db:
        agent = make_agent(db, email="grace2@example.com", password=AGENT_PASSWORD)
        owner = User(name="Owner", email="owner@example.com", password_hash="x", role="employee")
        db.add(owner); db.commit(); db.refresh(owner)
        t = create_ticket(db, reporter=owner, title="VPN disconnects on wifi", description="VPN drops on hotel wifi", status="resolved", category="it")
        add_comment(db, ticket=t, author=agent, body="Use TCP 443 profile.")
        kb_store.reindex(db)
        tid = t.id

    # other employee
    register_user(client, email="other@example.com", password=EMPLOYEE_PASSWORD, name="Other")
    other_token = login(client, email="other@example.com", password=EMPLOYEE_PASSWORD)
    res = client.post("/kb/similar", headers=auth_headers(other_token), json={"query": "vpn disconnects wifi hotel"})
    assert res.status_code == 200
    item = next(i for i in res.json()["items"] if i["ticket_id"] == tid)
    assert item["navigable"] is False
    # no reporter identity fields
    assert "reporter" not in item
    assert "reporter_id" not in item
    assert "reporter_name" not in item
    assert "owner@example.com" not in str(item)

    # agent sees navigable
    agent_token = login(client, email="grace2@example.com", password=AGENT_PASSWORD)
    res2 = client.post("/kb/similar", headers=auth_headers(agent_token), json={"query": "vpn disconnects wifi hotel"})
    item2 = next(i for i in res2.json()["items"] if i["ticket_id"] == tid)
    assert item2["navigable"] is True


# ---------------------------------------------------------------------------
# US3 - reindex / lifecycle
# ---------------------------------------------------------------------------


def test_reindex_requires_auth_and_agent_role(client: TestClient) -> None:
    res = client.post("/kb/reindex")
    assert_problem(res, status_code=401, instance="/kb/reindex")

    register_user(client, email="emp@example.com", password=EMPLOYEE_PASSWORD)
    token = login(client, email="emp@example.com", password=EMPLOYEE_PASSWORD)
    res2 = client.post("/kb/reindex", headers=auth_headers(token))
    assert_problem(res2, status_code=403, instance="/kb/reindex")


def test_reindex_returns_counts_and_is_idempotent(
    client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore
) -> None:
    with session_factory() as db:
        agent = make_agent(db, email="agent-reindex@example.com", password=AGENT_PASSWORD)
        ada = User(name="Ada", email="ada-r@example.com", password_hash="x", role="employee")
        db.add(ada); db.commit(); db.refresh(ada)
        for i in range(2):
            t = create_ticket(db, reporter=ada, title=f"VPN issue {i}", description="vpn disconnects wifi", status="resolved", category="it")
            add_comment(db, ticket=t, author=agent, body="Fixed vpn profile.")
        # ineligible
        create_ticket(db, reporter=ada, title="Open vpn", description="vpn disconnects", status="open", category="it")

    token = login(client, email="agent-reindex@example.com", password=AGENT_PASSWORD)
    res = client.post("/kb/reindex", headers=auth_headers(token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["indexed"] == 2
    assert body["skipped"] == 0
    assert body["removed"] == 0
    assert body["total"] == 2

    res2 = client.post("/kb/reindex", headers=auth_headers(token))
    body2 = res2.json()
    assert body2["indexed"] == 0
    assert body2["skipped"] == 2
    assert body2["removed"] == 0
    assert body2["total"] == 2


def test_lifecycle_removes_reopened_and_updates_on_resolution_comment(
    client: TestClient, session_factory: sessionmaker[Session], kb_store: KBStore
) -> None:
    # use API to exercise hooks
    agent_email = "agent-life@example.com"
    with session_factory() as db:
        agent_user = make_agent(db, email=agent_email, password=AGENT_PASSWORD)
        ada = User(name="Ada", email="ada-life@example.com", password_hash="x", role="employee")
        db.add(ada); db.commit(); db.refresh(ada)
        t = create_ticket(db, reporter=ada, title="Printer jam", description="Printer jams on every page", status="resolved", category="it")
        add_comment(db, ticket=t, author=agent_user, body="Cleared paper path.")
        kb_store.reindex(db)
        tid = t.id

    agent_token = login(client, email=agent_email, password=AGENT_PASSWORD)
    # confirm searchable
    res = client.post("/kb/similar", headers=auth_headers(agent_token), json={"query": "printer jams paper"})
    assert any(i["ticket_id"] == tid for i in res.json()["items"])

    # reopen -> should be removed by sync hook via API patch
    patch = client.patch(f"/tickets/{tid}", headers=auth_headers(agent_token), json={"status": "open"})
    assert patch.status_code == 200
    res2 = client.post("/kb/similar", headers=auth_headers(agent_token), json={"query": "printer jams paper"})
    assert all(i["ticket_id"] != tid for i in res2.json()["items"])

    # resolve again with new resolution comment
    patch2 = client.patch(f"/tickets/{tid}", headers=auth_headers(agent_token), json={"status": "resolved"})
    assert patch2.status_code == 200
    comment = client.post(f"/tickets/{tid}/comments", headers=auth_headers(agent_token), json={"body": "Replaced roller assembly and tested."})
    assert comment.status_code == 201
    res3 = client.post("/kb/similar", headers=auth_headers(agent_token), json={"query": "printer jams roller assembly"})
    assert any(i["ticket_id"] == tid for i in res3.json()["items"])


def test_store_remove_on_delete_and_hash_skip(
    session_factory: sessionmaker[Session], kb_store: KBStore, tmp_path
) -> None:
    with session_factory() as db:
        agent = make_agent(db, email="agent-del@example.com", password=AGENT_PASSWORD)
        ada = User(name="Ada", email="ada-del@example.com", password_hash="x", role="employee")
        db.add(ada); db.commit(); db.refresh(ada)
        t = create_ticket(db, reporter=ada, title="Billing refund", description="refund not received", status="resolved", category="billing")
        add_comment(db, ticket=t, author=agent, body="Refund processed.")
        r1 = kb_store.reindex(db)
        assert r1.indexed == 1
        r2 = kb_store.reindex(db)
        assert r2.indexed == 0
        assert r2.skipped == 1
        # delete ticket then reindex removes it
        db.delete(t)
        db.commit()
        r3 = kb_store.reindex(db)
        assert r3.removed == 1
        assert r3.total == 0


def test_seed_contains_18_eligible_kb_tickets_across_topics(
    session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)
    monkeypatch.setattr(seed_module.settings, "kb_autoindex", False)

    first = seed_module.seed()
    assert first["users"] == 4
    assert first["tickets"] == 26
    assert first["comments"] == 27

    topics: dict[str, set[str]] = {
        "Authentication/SSO": {
            "SSO login fails after password reset",
            "MFA code not accepted during sign-in",
            "Locked out of account after too many attempts",
        },
        "Network/VPN": {
            "VPN disconnects every few minutes on hotel Wi-Fi",
            "Cannot connect to VPN from home network",
            "VPN connected but internal sites unreachable",
        },
        "Hardware": {
            "Laptop battery drains quickly",
            "External monitor not detected over HDMI",
            "Keyboard keys repeating randomly",
        },
        "Billing": {
            "Invoice total incorrect after discount",
            "Duplicate charge on monthly statement",
            "Refund not received after cancellation",
        },
        "Email": {
            "Outlook cannot send or receive email",
            "Shared mailbox not visible in Outlook",
            "Email stuck in outbox and not delivering",
        },
        "Software Access": {
            "Need access to GitHub repository",
            "Request Jira project permission",
            "Slack channel access request for support team",
        },
    }
    expected_titles = set().union(*topics.values())
    assert len(expected_titles) == 18

    with session_factory() as db:
        tickets = db.scalars(
            select(Ticket).where(Ticket.status.in_(["resolved", "closed"]))
        ).all()
        by_title = {t.title: t for t in tickets}

        for topic, titles in topics.items():
            matches = [by_title[title] for title in titles]
            assert len(matches) == 3, topic
            for ticket in matches:
                assert ticket.status in {"resolved", "closed"}
                assert ticket.category

        # all 18 present
        assert expected_titles.issubset(set(by_title.keys()))

        # each has at least one agent-authored resolution comment
        agent_comments = db.scalars(
            select(Comment).join(User, Comment.author_id == User.id).where(User.role == "agent")
        ).all()
        agent_ticket_ids = {c.ticket_id for c in agent_comments}
        for title in expected_titles:
            ticket = by_title[title]
            assert ticket.id in agent_ticket_ids, title

        # total eligible tickets include the 18 plus the 3 pre-existing resolved/closed
        assert len(by_title) >= 18
