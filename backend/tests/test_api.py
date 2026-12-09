"""Integration and authorization tests for the Ticket API.

Every test runs against a fresh database created under pytest's ``tmp_path``.
``app.database.get_db`` is overridden with a session bound to that engine, so
the real ``tickets.db`` file is never opened or mutated.

A test-only ``SECRET_KEY`` is installed before any application module is
imported so the suite runs without a local ``.env`` file.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

os.environ.setdefault(
    "SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long"
)

import jwt
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.seed as seed_module
from alembic import command
from app.auth import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Comment, Ticket, User
from app.sla import calculate_sla_due_at

PROBLEM_PREFIX = "https://example.com/problems"
PROBLEM_MEDIA_TYPE = "application/problem+json"

ADMIN_PASSWORD = "agent-bootstrap-2026"
EMPLOYEE_A_PASSWORD = "employee-alice-2026"
EMPLOYEE_B_PASSWORD = "employee-bob-2026"


# ---------------------------------------------------------------------------
# Assertion and payload helpers
# ---------------------------------------------------------------------------


def assert_utc_datetime(value: str) -> datetime:
    """Parse a JSON timestamp and assert it carries an explicit UTC offset."""
    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None, f"{value!r} has no explicit UTC offset"
    assert parsed.utcoffset() == timedelta(0), f"{value!r} is not UTC"
    return parsed


def assert_problem_details(
    response,
    *,
    status_code: int,
    problem_type: str,
    instance: str,
    title: str | None = None,
    detail_contains: str | None = None,
) -> dict:
    """Assert that a response is a well-formed RFC 7807 Problem Details body."""
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)

    problem = response.json()
    assert set(problem) >= {"type", "title", "status", "detail", "instance"}
    assert problem["type"] == f"{PROBLEM_PREFIX}/{problem_type}"
    assert problem["status"] == status_code
    assert problem["instance"] == instance

    if title is not None:
        assert problem["title"] == title
    if detail_contains is not None:
        assert detail_contains in problem["detail"]
    return problem


def assert_unauthorized(response, *, instance: str) -> dict:
    """Assert a 401 with a Bearer challenge rendered as Problem Details."""
    assert response.status_code == 401, response.text
    assert response.headers.get("www-authenticate") == "Bearer"
    return assert_problem_details(
        response,
        status_code=401,
        problem_type="unauthorized",
        instance=instance,
        title="Unauthorized",
    )


def assert_forbidden(response, *, instance: str, detail_contains: str | None = None) -> dict:
    """Assert a 403 Problem Details response."""
    return assert_problem_details(
        response,
        status_code=403,
        problem_type="forbidden",
        instance=instance,
        title="Forbidden",
        detail_contains=detail_contains,
    )


def assert_validation_problem(response, *, instance: str) -> dict:
    """Assert a 422 Problem Details response with a non-empty errors array."""
    problem = assert_problem_details(
        response,
        status_code=422,
        problem_type="validation-error",
        instance=instance,
        title="Validation Error",
    )

    errors = problem["errors"]
    assert isinstance(errors, list)
    assert errors
    for error in errors:
        assert set(error) == {"field", "message", "type"}
    return problem


def auth_headers(token: str) -> dict[str, str]:
    """Build a Bearer authorization header."""
    return {"Authorization": f"Bearer {token}"}


def register_user(
    client: TestClient,
    *,
    name: str,
    email: str,
    password: str,
    **extra: object,
) -> dict:
    """Register a public account and return the response body."""
    payload = {"name": name, "email": email, "password": password, **extra}
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email: str, password: str) -> str:
    """Exchange credentials for a bearer token."""
    response = client.post(
        "/auth/token",
        data={"username": email, "password": password},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    return body["access_token"]


def create_user(
    client: TestClient,
    agent_token: str,
    *,
    name: str = "Ada Example",
    email: str = "ada@example.com",
    password: str = "created-user-2026",
    role: str = "employee",
) -> dict:
    """Create a user through the agent-only endpoint."""
    response = client.post(
        "/users",
        headers=auth_headers(agent_token),
        json={"name": name, "email": email, "password": password, "role": role},
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_ticket(client: TestClient, token: str, **overrides) -> dict:
    """Create a ticket for the authenticated user and return the response body."""
    payload = {
        "title": "Cannot reset password",
        "description": "The reset link in the email expires immediately.",
    }
    payload.update(overrides)
    response = client.post(
        "/tickets",
        headers=auth_headers(token),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_comment(
    client: TestClient,
    token: str,
    ticket_id: int,
    *,
    body: str = "I can reproduce this consistently.",
    **extra: object,
) -> dict:
    """Create a comment as the authenticated user and return the response body."""
    response = client.post(
        f"/tickets/{ticket_id}/comments",
        headers=auth_headers(token),
        json={"body": body, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


def set_ticket_sla(
    session_factory: sessionmaker[Session],
    ticket_id: int,
    *,
    status: str | None = None,
    sla_due_at: datetime | None = None,
) -> None:
    """Set deterministic status/SLA values directly in the isolated test DB."""
    with session_factory() as db:
        ticket = db.get(Ticket, ticket_id)
        assert ticket is not None
        if status is not None:
            ticket.status = status
        if sla_due_at is not None:
            ticket.sla_due_at = sla_due_at
        db.commit()


# ---------------------------------------------------------------------------
# Isolated database and client fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def test_engine(tmp_path: Path) -> Engine:
    """Create a disposable file-backed SQLite engine with foreign keys enabled."""
    database_path = tmp_path / "test_tickets.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Bind a session factory to the isolated test engine."""
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def client(session_factory: sessionmaker[Session]) -> TestClient:
    """Return a TestClient whose database dependency points at the test engine."""

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def agent_account(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> dict:
    """Bootstrap the first agent directly in the DB, then log in via the API.

    Public registration always forces ``employee``, so an agent cannot be
    created through ``/auth/register``. Seeding one directly mirrors the
    production bootstrap path used by ``app.seed``.
    """
    with session_factory() as db:
        agent = User(
            name="Grace Agent",
            email="grace.agent@example.com",
            password_hash=hash_password(ADMIN_PASSWORD),
            role="agent",
        )
        db.add(agent)
        db.commit()
        db.refresh(agent)
        agent_id = agent.id

    token = login(client, "grace.agent@example.com", ADMIN_PASSWORD)
    return {
        "id": agent_id,
        "email": "grace.agent@example.com",
        "token": token,
        "headers": auth_headers(token),
    }


@pytest.fixture()
def employee_a(client: TestClient) -> dict:
    """Register and authenticate employee A."""
    user = register_user(
        client,
        name="Alice Employee",
        email="alice@example.com",
        password=EMPLOYEE_A_PASSWORD,
    )
    token = login(client, "alice@example.com", EMPLOYEE_A_PASSWORD)
    return {
        "id": user["id"],
        "email": "alice@example.com",
        "token": token,
        "headers": auth_headers(token),
    }


@pytest.fixture()
def employee_b(client: TestClient) -> dict:
    """Register and authenticate employee B."""
    user = register_user(
        client,
        name="Bob Employee",
        email="bob@example.com",
        password=EMPLOYEE_B_PASSWORD,
    )
    token = login(client, "bob@example.com", EMPLOYEE_B_PASSWORD)
    return {
        "id": user["id"],
        "email": "bob@example.com",
        "token": token,
        "headers": auth_headers(token),
    }


@pytest.fixture()
def ticket_set(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> list[dict]:
    """Create a deterministic mix of tickets owned by employee A.

    Employees may only create ``open`` tickets, so non-open statuses are applied
    afterward by an agent through the PATCH endpoint.
    """
    specs = [
        ("First open ticket", "open", "high"),
        ("Second open ticket", "open", "low"),
        ("Third in-progress ticket", "in_progress", "high"),
        ("Fourth resolved ticket", "resolved", "medium"),
        ("Fifth closed ticket", "closed", "low"),
    ]

    tickets = []
    for title, ticket_status, priority in specs:
        ticket = create_ticket(
            client,
            employee_a["token"],
            title=title,
            description=f"Description for {title}.",
            priority=priority,
        )
        if ticket_status != "open":
            patched = client.patch(
                f"/tickets/{ticket['id']}",
                headers=agent_account["headers"],
                json={"status": ticket_status},
            )
            assert patched.status_code == 200, patched.text
            ticket = patched.json()
        tickets.append(ticket)
    return tickets


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Auth: registration, login, and current user
# ---------------------------------------------------------------------------


def test_register_forces_employee_role_and_never_exposes_password_hash(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    password = "super-secret-2026"
    response = client.post(
        "/auth/register",
        json={
            "name": "Mallory Attacker",
            "email": "  Mallory@Example.COM  ",
            "password": password,
            "role": "agent",
            "password_hash": "$2b$12$attacker-supplied-hash",
        },
    )

    assert response.status_code == 201, response.text
    user = response.json()
    assert user["email"] == "mallory@example.com"
    assert user["role"] == "employee"
    assert "password" not in user
    assert "password_hash" not in user
    assert "$argon2" not in response.text

    with session_factory() as db:
        stored = db.scalar(select(User).where(User.email == "mallory@example.com"))
        assert stored is not None
        assert stored.role == "employee"
        assert stored.password_hash != password
        assert stored.password_hash != "$2b$12$attacker-supplied-hash"
        assert stored.password_hash.startswith("$argon2id$")

    token = login(client, "mallory@example.com", password)
    me = client.get("/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["id"] == user["id"]
    assert me_body["role"] == "employee"
    assert "password" not in me_body
    assert "password_hash" not in me_body

    token_response = client.post(
        "/auth/token",
        data={"username": "mallory@example.com", "password": password},
    )
    assert token_response.status_code == 200
    assert set(token_response.json()) == {"access_token", "token_type"}
    assert "password" not in token_response.text


def test_login_with_bad_credentials_returns_generic_401_problem_details(
    client: TestClient,
    employee_a: dict,
) -> None:
    wrong_password = client.post(
        "/auth/token",
        data={"username": employee_a["email"], "password": "wrong-password-2026"},
    )
    unknown_email = client.post(
        "/auth/token",
        data={"username": "nobody@example.com", "password": "wrong-password-2026"},
    )

    for response in (wrong_password, unknown_email):
        problem = assert_unauthorized(response, instance="/auth/token")
        assert problem["detail"] == "Incorrect email or password."


# ---------------------------------------------------------------------------
# AuthZ matrix: unauthenticated requests
# ---------------------------------------------------------------------------


PROTECTED_REQUESTS = [
    ("GET", "/auth/me", None),
    (
        "POST",
        "/users",
        {"name": "No Auth", "email": "noauth@example.com", "password": "password-2026"},
    ),
    ("GET", "/users", None),
    (
        "POST",
        "/tickets",
        {"title": "Unauthenticated ticket", "description": "Should not be created."},
    ),
    ("GET", "/tickets", None),
    ("GET", "/tickets/1", None),
    ("GET", "/tickets/sla-summary", None),
    ("PATCH", "/tickets/1", {"title": "Unauthenticated patch"}),
    ("DELETE", "/tickets/1", None),
    ("POST", "/tickets/1/comments", {"body": "Unauthenticated comment"}),
    ("GET", "/tickets/1/comments", None),
]


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    PROTECTED_REQUESTS,
    ids=[f"{method} {path}" for method, path, _ in PROTECTED_REQUESTS],
)
def test_unauthenticated_requests_return_401_with_bearer_challenge(
    client: TestClient,
    method: str,
    path: str,
    payload: dict | None,
) -> None:
    response = client.request(method, path, json=payload)

    assert_unauthorized(response, instance=path)


# ---------------------------------------------------------------------------
# AuthZ matrix: employees on their own resources
# ---------------------------------------------------------------------------


def test_employee_can_create_read_patch_and_comment_on_own_ticket(
    client: TestClient,
    employee_a: dict,
    employee_b: dict,
) -> None:
    response = client.post(
        "/tickets",
        headers=employee_a["headers"],
        json={
            "title": "Employee A ticket",
            "description": "Created by employee A.",
            "reporter_id": employee_b["id"],
        },
    )
    assert response.status_code == 201, response.text
    ticket = response.json()
    assert ticket["reporter_id"] == employee_a["id"]
    assert ticket["reporter_id"] != employee_b["id"]

    read = client.get(f"/tickets/{ticket['id']}", headers=employee_a["headers"])
    assert read.status_code == 200, read.text
    assert read.json()["id"] == ticket["id"]

    patched = client.patch(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
        json={
            "title": "Employee A ticket (edited)",
            "description": "Edited by employee A.",
            "priority": "high",
        },
    )
    assert patched.status_code == 200, patched.text
    patched_body = patched.json()
    assert patched_body["title"] == "Employee A ticket (edited)"
    assert patched_body["description"] == "Edited by employee A."
    assert patched_body["priority"] == "high"
    assert patched_body["status"] == ticket["status"]

    comment = create_comment(
        client,
        employee_a["token"],
        ticket["id"],
        body="Adding context as the reporter.",
        author_id=employee_b["id"],
    )
    assert comment["ticket_id"] == ticket["id"]
    assert comment["author_id"] == employee_a["id"]


def test_employee_ticket_list_is_ownership_scoped_with_accurate_total(
    client: TestClient,
    employee_a: dict,
    employee_b: dict,
) -> None:
    a_first = create_ticket(client, employee_a["token"], title="Alice ticket one")
    a_second = create_ticket(client, employee_a["token"], title="Alice ticket two")
    b_ticket = create_ticket(client, employee_b["token"], title="Bob ticket one")

    first_page = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 1, "offset": 0},
    )
    assert first_page.status_code == 200, first_page.text
    body = first_page.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [a_first["id"]]
    assert all(item["reporter_id"] == employee_a["id"] for item in body["items"])

    second_page = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 1, "offset": 1},
    )
    assert second_page.status_code == 200, second_page.text
    second_body = second_page.json()
    assert second_body["total"] == 2
    assert [item["id"] for item in second_body["items"]] == [a_second["id"]]

    all_tickets = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 100},
    )
    assert all_tickets.status_code == 200
    ids = {item["id"] for item in all_tickets.json()["items"]}
    assert ids == {a_first["id"], a_second["id"]}
    assert b_ticket["id"] not in ids


def test_employee_cannot_access_another_users_ticket(
    client: TestClient,
    employee_a: dict,
    employee_b: dict,
) -> None:
    b_ticket = create_ticket(client, employee_b["token"], title="Bob private ticket")
    ticket_path = f"/tickets/{b_ticket['id']}"

    read = client.get(ticket_path, headers=employee_a["headers"])
    assert_forbidden(
        read,
        instance=ticket_path,
        detail_contains="another user's ticket",
    )

    patch = client.patch(
        ticket_path,
        headers=employee_a["headers"],
        json={"title": "Hijacked title"},
    )
    assert_forbidden(
        patch,
        instance=ticket_path,
        detail_contains="another user's ticket",
    )

    comment = client.post(
        f"{ticket_path}/comments",
        headers=employee_a["headers"],
        json={"body": "Hijacked comment"},
    )
    assert_forbidden(
        comment,
        instance=f"{ticket_path}/comments",
        detail_contains="another user's ticket",
    )

    comments = client.get(
        f"{ticket_path}/comments",
        headers=employee_a["headers"],
    )
    assert_forbidden(
        comments,
        instance=f"{ticket_path}/comments",
        detail_contains="another user's ticket",
    )

    owner_view = client.get(ticket_path, headers=employee_b["headers"])
    assert owner_view.status_code == 200
    assert owner_view.json()["title"] == "Bob private ticket"
    assert owner_view.json()["comments"] == []

    owner_comments = client.get(
        f"{ticket_path}/comments",
        headers=employee_b["headers"],
    )
    assert owner_comments.status_code == 200
    assert owner_comments.json()["total"] == 0


def test_employee_cannot_change_ticket_status(
    client: TestClient,
    employee_a: dict,
) -> None:
    ticket = create_ticket(
        client,
        employee_a["token"],
        title="Employee status lockdown",
        status="open",
    )

    response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
        json={"status": "resolved"},
    )

    assert_forbidden(
        response,
        instance=f"/tickets/{ticket['id']}",
        detail_contains="may not change a ticket's status",
    )

    unchanged = client.get(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
    )
    assert unchanged.status_code == 200
    assert unchanged.json()["status"] == "open"


def test_employee_cannot_delete_any_ticket_or_manage_users(
    client: TestClient,
    employee_a: dict,
    employee_b: dict,
) -> None:
    own_ticket = create_ticket(client, employee_a["token"], title="Alice own ticket")
    other_ticket = create_ticket(client, employee_b["token"], title="Bob other ticket")

    delete_own = client.delete(
        f"/tickets/{own_ticket['id']}",
        headers=employee_a["headers"],
    )
    assert_forbidden(delete_own, instance=f"/tickets/{own_ticket['id']}")

    delete_other = client.delete(
        f"/tickets/{other_ticket['id']}",
        headers=employee_a["headers"],
    )
    assert_forbidden(delete_other, instance=f"/tickets/{other_ticket['id']}")

    list_users = client.get("/users", headers=employee_a["headers"])
    assert_forbidden(list_users, instance="/users")

    create_user_response = client.post(
        "/users",
        headers=employee_a["headers"],
        json={
            "name": "Privilege Escalation Attempt",
            "email": "escalate@example.com",
            "password": "escalation-2026",
            "role": "agent",
        },
    )
    assert_forbidden(create_user_response, instance="/users")


# ---------------------------------------------------------------------------
# AuthZ matrix: agent capabilities
# ---------------------------------------------------------------------------


def test_agent_can_list_and_create_users(
    client: TestClient,
    agent_account: dict,
) -> None:
    initial = client.get("/users", headers=agent_account["headers"])
    assert initial.status_code == 200, initial.text
    initial_body = initial.json()
    assert initial_body["total"] == 1
    assert [item["id"] for item in initial_body["items"]] == [agent_account["id"]]

    created_employee = create_user(
        client,
        agent_account["token"],
        name="New Employee",
        email="new.employee@example.com",
        role="employee",
    )
    created_agent = create_user(
        client,
        agent_account["token"],
        name="New Agent",
        email="new.agent@example.com",
        role="agent",
    )
    assert created_employee["role"] == "employee"
    assert created_agent["role"] == "agent"

    listing = client.get(
        "/users",
        headers=agent_account["headers"],
        params={"limit": 100},
    )
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 3
    assert [item["id"] for item in body["items"]] == [
        agent_account["id"],
        created_employee["id"],
        created_agent["id"],
    ]


def test_agent_can_view_comment_patch_status_and_delete_any_ticket(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> None:
    ticket = create_ticket(
        client,
        employee_a["token"],
        title="Employee ticket handled by agent",
    )

    view = client.get(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
    )
    assert view.status_code == 200, view.text
    assert view.json()["reporter_id"] == employee_a["id"]

    comment = create_comment(
        client,
        agent_account["token"],
        ticket["id"],
        body="Agent is investigating this ticket.",
        author_id=employee_a["id"],
    )
    assert comment["author_id"] == agent_account["id"]

    patched = client.patch(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
        json={"status": "in_progress", "priority": "critical"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "in_progress"
    assert patched.json()["priority"] == "critical"

    deleted = client.delete(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
    )
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = client.get(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
    )
    assert_problem_details(
        missing,
        status_code=404,
        problem_type="ticket-not-found",
        instance=f"/tickets/{ticket['id']}",
        title="Ticket Not Found",
    )


# ---------------------------------------------------------------------------
# AuthZ matrix: token tampering and expiry
# ---------------------------------------------------------------------------


def test_tampered_token_returns_401(
    client: TestClient,
    employee_a: dict,
) -> None:
    forged = jwt.encode(
        {
            "sub": str(employee_a["id"]),
            "role": "agent",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "not-the-real-signing-key-but-long-enough",
        algorithm="HS256",
    )

    for token in (forged, "not-a-valid-jwt"):
        response = client.get("/auth/me", headers=auth_headers(token))
        assert_unauthorized(response, instance="/auth/me")


def test_expired_token_returns_401(
    client: TestClient,
    employee_a: dict,
) -> None:
    expired = create_access_token(
        subject=str(employee_a["id"]),
        role="employee",
        expires_delta=timedelta(seconds=-5),
    )

    response = client.get("/auth/me", headers=auth_headers(expired))

    assert_unauthorized(response, instance="/auth/me")


# ---------------------------------------------------------------------------
# Users (agent-only) CRUD and validation
# ---------------------------------------------------------------------------


def test_create_user_returns_201_and_lowercases_email(
    client: TestClient,
    agent_account: dict,
) -> None:
    response = client.post(
        "/users",
        headers=agent_account["headers"],
        json={
            "name": "Ada Example",
            "email": "  Ada@Example.COM  ",
            "password": "ada-password-2026",
            "role": "agent",
        },
    )

    assert response.status_code == 201
    user = response.json()
    assert user["id"] != agent_account["id"]
    assert user["name"] == "Ada Example"
    assert user["email"] == "ada@example.com"
    assert user["role"] == "agent"
    assert "password" not in user
    assert "password_hash" not in user
    assert_utc_datetime(user["created_at"])


def test_create_user_duplicate_email_returns_409_problem_details(
    client: TestClient,
    agent_account: dict,
) -> None:
    create_user(client, agent_account["token"], email="ada@example.com")

    response = client.post(
        "/users",
        headers=agent_account["headers"],
        json={
            "name": "Ada Again",
            "email": "ADA@EXAMPLE.COM",
            "password": "ada-password-2026",
        },
    )

    problem = assert_problem_details(
        response,
        status_code=409,
        problem_type="email-conflict",
        instance="/users",
        title="Email Conflict",
        detail_contains="ada@example.com",
    )
    assert problem["detail"] == (
        "A user with email 'ada@example.com' already exists."
    )


def test_create_user_invalid_payload_returns_422_with_errors(
    client: TestClient,
    agent_account: dict,
) -> None:
    response = client.post(
        "/users",
        headers=agent_account["headers"],
        json={"name": "A", "email": "not-an-email", "password": "short"},
    )

    problem = assert_validation_problem(response, instance="/users")
    fields = {error["field"] for error in problem["errors"]}
    assert {"name", "email", "password"} <= fields


def test_list_users_pagination_reports_total_before_slicing(
    client: TestClient,
    agent_account: dict,
) -> None:
    users = [
        create_user(
            client,
            agent_account["token"],
            name=f"User {index}",
            email=f"user{index}@example.com",
        )
        for index in range(1, 6)
    ]

    response = client.get("/users", headers=agent_account["headers"])
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 6
    assert body["limit"] == 10
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [
        agent_account["id"],
        *[user["id"] for user in users],
    ]

    response = client.get(
        "/users",
        headers=agent_account["headers"],
        params={"limit": 2, "offset": 1},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 6
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [item["id"] for item in body["items"]] == [
        users[0]["id"],
        users[1]["id"],
    ]


def test_list_users_invalid_pagination_returns_422(
    client: TestClient,
    agent_account: dict,
) -> None:
    response = client.get(
        "/users",
        headers=agent_account["headers"],
        params={"limit": 0, "offset": -1},
    )

    problem = assert_validation_problem(response, instance="/users")
    fields = {error["field"] for error in problem["errors"]}
    assert {"limit", "offset"} <= fields


# ---------------------------------------------------------------------------
# Tickets: create
# ---------------------------------------------------------------------------


def test_create_ticket_returns_201_with_defaults_and_server_derived_reporter(
    client: TestClient,
    employee_a: dict,
    employee_b: dict,
) -> None:
    response = client.post(
        "/tickets",
        headers=employee_a["headers"],
        json={
            "title": "Cannot reset password",
            "description": "The reset link in the email expires immediately.",
            "reporter_id": employee_b["id"],
        },
    )

    assert response.status_code == 201
    ticket = response.json()
    assert ticket["title"] == "Cannot reset password"
    assert ticket["description"] == (
        "The reset link in the email expires immediately."
    )
    assert ticket["status"] == "open"
    assert ticket["priority"] == "medium"
    assert ticket["reporter_id"] == employee_a["id"]
    assert_utc_datetime(ticket["created_at"])
    assert_utc_datetime(ticket["updated_at"])


def test_create_ticket_accepts_explicit_status_and_priority(
    client: TestClient,
    agent_account: dict,
) -> None:
    ticket = create_ticket(
        client,
        agent_account["token"],
        title="Urgent production outage",
        status="in_progress",
        priority="critical",
    )

    assert ticket["status"] == "in_progress"
    assert ticket["priority"] == "critical"
    assert ticket["reporter_id"] == agent_account["id"]


def test_employee_cannot_create_ticket_with_non_open_status(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.post(
        "/tickets",
        headers=employee_a["headers"],
        json={
            "title": "Attempted non-open ticket",
            "description": "Employees should not be able to pre-resolve tickets.",
            "status": "resolved",
        },
    )

    problem = assert_forbidden(
        response,
        instance="/tickets",
        detail_contains="Only agents can create tickets with a non-open status.",
    )
    assert problem["detail"] == (
        "Only agents can create tickets with a non-open status."
    )

    listing = client.get("/tickets", headers=employee_a["headers"])
    assert listing.status_code == 200
    assert listing.json()["total"] == 0


def test_create_ticket_invalid_payload_returns_422_with_errors(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.post(
        "/tickets",
        headers=employee_a["headers"],
        json={
            "title": "ab",
            "description": "",
            "status": "unknown",
            "priority": "urgent",
        },
    )

    problem = assert_validation_problem(response, instance="/tickets")
    fields = {error["field"] for error in problem["errors"]}
    assert {"title", "description", "status", "priority"} <= fields


# ---------------------------------------------------------------------------
# Tickets: list, pagination, and filtering
# ---------------------------------------------------------------------------


def test_list_tickets_pagination_reports_total_before_slicing(
    client: TestClient,
    employee_a: dict,
    ticket_set: list[dict],
) -> None:
    response = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 2, "offset": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 5
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [item["id"] for item in body["items"]] == [
        ticket_set[1]["id"],
        ticket_set[2]["id"],
    ]


def test_list_tickets_filters_by_status(
    client: TestClient,
    employee_a: dict,
    ticket_set: list[dict],
) -> None:
    response = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"status": "open"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [
        ticket_set[0]["id"],
        ticket_set[1]["id"],
    ]
    assert {item["status"] for item in body["items"]} == {"open"}

    paged = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"status": "open", "limit": 1, "offset": 1},
    )
    assert paged.status_code == 200
    paged_body = paged.json()
    assert paged_body["total"] == 2
    assert [item["id"] for item in paged_body["items"]] == [ticket_set[1]["id"]]


def test_list_tickets_filters_by_priority(
    client: TestClient,
    employee_a: dict,
    ticket_set: list[dict],
) -> None:
    response = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"priority": "high"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [
        ticket_set[0]["id"],
        ticket_set[2]["id"],
    ]
    assert {item["priority"] for item in body["items"]} == {"high"}


def test_list_tickets_combines_status_and_priority_filters(
    client: TestClient,
    employee_a: dict,
    ticket_set: list[dict],
) -> None:
    response = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"status": "open", "priority": "high"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [item["id"] for item in body["items"]] == [ticket_set[0]["id"]]
    assert body["items"][0]["status"] == "open"
    assert body["items"][0]["priority"] == "high"


def test_list_tickets_rejects_invalid_filter_values(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"status": "unknown", "priority": "urgent"},
    )

    problem = assert_validation_problem(response, instance="/tickets")
    fields = {error["field"] for error in problem["errors"]}
    assert {"status", "priority"} <= fields


# ---------------------------------------------------------------------------
# Tickets: detail
# ---------------------------------------------------------------------------


def test_get_ticket_detail_includes_reporter_and_ordered_comments(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])

    first = create_comment(
        client,
        agent_account["token"],
        ticket["id"],
        body="First comment",
    )
    second = create_comment(
        client,
        employee_a["token"],
        ticket["id"],
        body="Second comment",
    )
    third = create_comment(
        client,
        agent_account["token"],
        ticket["id"],
        body="Third comment",
    )

    response = client.get(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["id"] == ticket["id"]
    assert detail["reporter"]["id"] == employee_a["id"]
    assert detail["reporter"]["email"] == "alice@example.com"
    assert detail["reporter"]["role"] == "employee"
    assert [comment["id"] for comment in detail["comments"]] == [
        first["id"],
        second["id"],
        third["id"],
    ]
    assert [comment["body"] for comment in detail["comments"]] == [
        "First comment",
        "Second comment",
        "Third comment",
    ]
    assert [comment["author_id"] for comment in detail["comments"]] == [
        agent_account["id"],
        employee_a["id"],
        agent_account["id"],
    ]


def test_get_ticket_missing_returns_404_problem_details(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.get("/tickets/99999", headers=employee_a["headers"])

    assert_problem_details(
        response,
        status_code=404,
        problem_type="ticket-not-found",
        instance="/tickets/99999",
        title="Ticket Not Found",
        detail_contains="Ticket with id 99999 does not exist.",
    )


# ---------------------------------------------------------------------------
# Tickets: partial update
# ---------------------------------------------------------------------------


def test_patch_ticket_preserves_untouched_fields(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> None:
    ticket = create_ticket(
        client,
        employee_a["token"],
        title="Original title",
        description="Original description.",
        status="open",
        priority="low",
    )

    response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
        json={"priority": "critical"},
    )

    assert response.status_code == 200
    updated = response.json()
    assert updated["priority"] == "critical"
    assert updated["title"] == ticket["title"]
    assert updated["description"] == ticket["description"]
    assert updated["status"] == ticket["status"]
    assert updated["reporter_id"] == ticket["reporter_id"]
    assert updated["created_at"] == ticket["created_at"]
    assert assert_utc_datetime(updated["updated_at"]) >= assert_utc_datetime(
        ticket["updated_at"]
    )

    second = client.patch(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
        json={"status": "resolved"},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["status"] == "resolved"
    assert second_body["priority"] == "critical"
    assert second_body["title"] == ticket["title"]
    assert second_body["description"] == ticket["description"]


def test_patch_ticket_missing_returns_404_problem_details(
    client: TestClient,
    agent_account: dict,
) -> None:
    response = client.patch(
        "/tickets/99999",
        headers=agent_account["headers"],
        json={"status": "closed"},
    )

    assert_problem_details(
        response,
        status_code=404,
        problem_type="ticket-not-found",
        instance="/tickets/99999",
        title="Ticket Not Found",
    )


def test_patch_ticket_invalid_payload_returns_422_with_errors(
    client: TestClient,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])

    response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
        json={"title": "ab", "status": "unknown"},
    )

    problem = assert_validation_problem(
        response,
        instance=f"/tickets/{ticket['id']}",
    )
    fields = {error["field"] for error in problem["errors"]}
    assert {"title", "status"} <= fields


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------


def test_create_comment_returns_201_with_server_derived_author(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])

    response = client.post(
        f"/tickets/{ticket['id']}/comments",
        headers=agent_account["headers"],
        json={
            "author_id": employee_a["id"],
            "body": "Thanks for the report.",
        },
    )

    assert response.status_code == 201
    comment = response.json()
    assert comment["ticket_id"] == ticket["id"]
    assert comment["author_id"] == agent_account["id"]
    assert comment["body"] == "Thanks for the report."
    assert_utc_datetime(comment["created_at"])


def test_create_comment_missing_ticket_returns_404_problem_details(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.post(
        "/tickets/99999/comments",
        headers=employee_a["headers"],
        json={"body": "Comment on nothing."},
    )

    assert_problem_details(
        response,
        status_code=404,
        problem_type="ticket-not-found",
        instance="/tickets/99999/comments",
        title="Ticket Not Found",
        detail_contains="Ticket with id 99999 does not exist.",
    )


def test_create_comment_empty_body_returns_422_with_errors(
    client: TestClient,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])

    response = client.post(
        f"/tickets/{ticket['id']}/comments",
        headers=employee_a["headers"],
        json={"body": ""},
    )

    problem = assert_validation_problem(
        response,
        instance=f"/tickets/{ticket['id']}/comments",
    )
    fields = {error["field"] for error in problem["errors"]}
    assert "body" in fields


def test_list_comments_pagination_reports_total_before_slicing(
    client: TestClient,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])
    comments = [
        create_comment(
            client,
            employee_a["token"],
            ticket["id"],
            body=f"Comment {index}",
        )
        for index in range(1, 5)
    ]

    response = client.get(
        f"/tickets/{ticket['id']}/comments",
        headers=employee_a["headers"],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert body["limit"] == 10
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [
        comment["id"] for comment in comments
    ]

    response = client.get(
        f"/tickets/{ticket['id']}/comments",
        headers=employee_a["headers"],
        params={"limit": 2, "offset": 1},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [item["id"] for item in body["items"]] == [
        comments[1]["id"],
        comments[2]["id"],
    ]


def test_list_comments_missing_ticket_returns_404_problem_details(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.get(
        "/tickets/99999/comments",
        headers=employee_a["headers"],
    )

    assert_problem_details(
        response,
        status_code=404,
        problem_type="ticket-not-found",
        instance="/tickets/99999/comments",
        title="Ticket Not Found",
        detail_contains="Ticket with id 99999 does not exist.",
    )


# ---------------------------------------------------------------------------
# Tickets: delete and cascade
# ---------------------------------------------------------------------------


def test_delete_ticket_returns_empty_204_and_cascades_comments(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
    session_factory: sessionmaker[Session],
) -> None:
    ticket = create_ticket(client, employee_a["token"])
    for index in range(1, 4):
        create_comment(
            client,
            agent_account["token"],
            ticket["id"],
            body=f"Comment {index}",
        )

    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Comment)
                .where(Comment.ticket_id == ticket["id"])
            )
            == 3
        )

    response = client.delete(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
    )

    assert response.status_code == 204
    assert response.content == b""

    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Comment)
                .where(Comment.ticket_id == ticket["id"])
            )
            == 0
        )
        assert db.get(Ticket, ticket["id"]) is None

    assert (
        client.get(
            f"/tickets/{ticket['id']}",
            headers=agent_account["headers"],
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/tickets/{ticket['id']}/comments",
            headers=agent_account["headers"],
        ).status_code
        == 404
    )

    missing = client.delete(
        f"/tickets/{ticket['id']}",
        headers=agent_account["headers"],
    )
    assert_problem_details(
        missing,
        status_code=404,
        problem_type="ticket-not-found",
        instance=f"/tickets/{ticket['id']}",
        title="Ticket Not Found",
    )


# ---------------------------------------------------------------------------
# Timestamp serialization
# ---------------------------------------------------------------------------


def test_response_timestamps_include_explicit_utc_offset(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
) -> None:
    ticket = create_ticket(client, employee_a["token"])
    comment = create_comment(client, employee_a["token"], ticket["id"])

    users_response = client.get("/users", headers=agent_account["headers"])
    tickets_response = client.get("/tickets", headers=employee_a["headers"])
    detail_response = client.get(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
    )
    comments_response = client.get(
        f"/tickets/{ticket['id']}/comments",
        headers=employee_a["headers"],
    )
    patch_response = client.patch(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
        json={"priority": "critical"},
    )
    for response in (
        users_response,
        tickets_response,
        detail_response,
        comments_response,
        patch_response,
    ):
        assert response.status_code == 200, response.text

    users = users_response.json()
    tickets = tickets_response.json()
    detail = detail_response.json()
    comments = comments_response.json()
    patched = patch_response.json()

    assert_utc_datetime(users["items"][0]["created_at"])

    for ticket_body in (ticket, tickets["items"][0], detail, patched):
        assert_utc_datetime(ticket_body["created_at"])
        assert_utc_datetime(ticket_body["updated_at"])

    assert_utc_datetime(comment["created_at"])
    assert_utc_datetime(comments["items"][0]["created_at"])
    assert_utc_datetime(detail["comments"][0]["created_at"])
    assert_utc_datetime(detail["reporter"]["created_at"])


# ---------------------------------------------------------------------------
# Tickets: SLA fields
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("priority", ["low", "medium", "high", "critical"])
def test_create_ticket_sets_sla_due_at_from_priority(
    client: TestClient,
    employee_a: dict,
    priority: str,
) -> None:
    ticket = create_ticket(client, employee_a["token"], priority=priority)

    created_at = assert_utc_datetime(ticket["created_at"])
    sla_due_at = assert_utc_datetime(ticket["sla_due_at"])

    assert sla_due_at == calculate_sla_due_at(created_at, priority)
    assert sla_due_at >= created_at
    assert ticket["is_overdue"] is False
    assert ticket["sla_state"] in {"on_track", "due_soon"}


def test_list_and_detail_expose_matching_sla_fields(
    client: TestClient,
    employee_a: dict,
) -> None:
    ticket = create_ticket(
        client,
        employee_a["token"],
        title="SLA consistency ticket",
        priority="medium",
    )

    listing = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 100},
    )
    assert listing.status_code == 200, listing.text
    item = next(
        entry for entry in listing.json()["items"] if entry["id"] == ticket["id"]
    )

    detail = client.get(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
    )
    assert detail.status_code == 200, detail.text
    detail_body = detail.json()

    for body in (item, detail_body):
        assert body["sla_due_at"] == ticket["sla_due_at"]
        assert body["is_overdue"] is False
        assert body["sla_state"] in {"on_track", "due_soon"}
        assert_utc_datetime(body["sla_due_at"])

    assert detail_body["sla_state"] == item["sla_state"]
    assert detail_body["is_overdue"] == item["is_overdue"]


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_inactive_past_due_ticket_is_not_overdue(
    client: TestClient,
    employee_a: dict,
    session_factory: sessionmaker[Session],
    status: str,
) -> None:
    ticket = create_ticket(
        client,
        employee_a["token"],
        title=f"Past due but {status}",
    )
    set_ticket_sla(
        session_factory,
        ticket["id"],
        status=status,
        sla_due_at=datetime.now(UTC) - timedelta(hours=2),
    )

    detail = client.get(
        f"/tickets/{ticket['id']}",
        headers=employee_a["headers"],
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == status
    assert detail.json()["is_overdue"] is False
    assert detail.json()["sla_state"] == "on_track"

    listing = client.get(
        "/tickets",
        headers=employee_a["headers"],
        params={"limit": 100},
    )
    item = next(
        entry for entry in listing.json()["items"] if entry["id"] == ticket["id"]
    )
    assert item["is_overdue"] is False
    assert item["sla_state"] == "on_track"


# ---------------------------------------------------------------------------
# SLA summary
# ---------------------------------------------------------------------------


def test_sla_summary_is_zero_for_empty_scope(
    client: TestClient,
    employee_a: dict,
) -> None:
    response = client.get(
        "/tickets/sla-summary",
        headers=employee_a["headers"],
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "total": 0,
        "overdue": 0,
        "due_soon": 0,
        "on_track": 0,
    }


def test_sla_summary_is_role_scoped_and_partitions_counts(
    client: TestClient,
    agent_account: dict,
    employee_a: dict,
    employee_b: dict,
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    a_overdue = create_ticket(client, employee_a["token"], title="A overdue")
    a_due_soon = create_ticket(client, employee_a["token"], title="A due soon")
    b_overdue = create_ticket(client, employee_b["token"], title="B overdue")

    set_ticket_sla(
        session_factory,
        a_overdue["id"],
        sla_due_at=now - timedelta(hours=1),
    )
    set_ticket_sla(
        session_factory,
        a_due_soon["id"],
        sla_due_at=now + timedelta(hours=2),
    )
    set_ticket_sla(
        session_factory,
        b_overdue["id"],
        sla_due_at=now - timedelta(hours=1),
    )

    scopes = [
        (
            employee_a["headers"],
            {"total": 2, "overdue": 1, "due_soon": 1, "on_track": 0},
        ),
        (
            employee_b["headers"],
            {"total": 1, "overdue": 1, "due_soon": 0, "on_track": 0},
        ),
        (
            agent_account["headers"],
            {"total": 3, "overdue": 2, "due_soon": 1, "on_track": 0},
        ),
    ]

    for headers, expected in scopes:
        response = client.get("/tickets/sla-summary", headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body == expected
        assert body["total"] == (
            body["overdue"] + body["due_soon"] + body["on_track"]
        )


def test_sla_summary_excludes_inactive_tickets_from_overdue_and_due_soon(
    client: TestClient,
    employee_a: dict,
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(UTC)
    active_overdue = create_ticket(
        client, employee_a["token"], title="Active overdue"
    )
    active_due_soon = create_ticket(
        client, employee_a["token"], title="Active due soon"
    )
    resolved_due_soon = create_ticket(
        client, employee_a["token"], title="Resolved due soon"
    )
    closed_overdue = create_ticket(
        client, employee_a["token"], title="Closed overdue"
    )

    set_ticket_sla(
        session_factory,
        active_overdue["id"],
        sla_due_at=now - timedelta(hours=3),
    )
    set_ticket_sla(
        session_factory,
        active_due_soon["id"],
        sla_due_at=now + timedelta(hours=1),
    )
    set_ticket_sla(
        session_factory,
        resolved_due_soon["id"],
        status="resolved",
        sla_due_at=now + timedelta(hours=1),
    )
    set_ticket_sla(
        session_factory,
        closed_overdue["id"],
        status="closed",
        sla_due_at=now - timedelta(hours=3),
    )

    response = client.get(
        "/tickets/sla-summary",
        headers=employee_a["headers"],
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {
        "total": 4,
        "overdue": 1,
        "due_soon": 1,
        "on_track": 2,
    }
    assert body["total"] == body["overdue"] + body["due_soon"] + body["on_track"]


# ---------------------------------------------------------------------------
# Alembic migrations
# ---------------------------------------------------------------------------


def test_alembic_migrations_create_expected_tables(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(project_root / "alembic.ini"))
    database_path = tmp_path / "migration_smoke.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(alembic_config, "head")

    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            table_names = set(inspect(connection).get_table_names())
    finally:
        engine.dispose()

    assert {"users", "tickets", "comments"} <= table_names


def test_sla_migration_adds_non_null_backfilled_column(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(project_root / "alembic.ini"))
    database_path = tmp_path / "sla_migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    # Create a legacy database, then add a ticket with no sla_due_at column.
    command.upgrade(alembic_config, "9df23985367c")

    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    try:
        with engine.begin() as connection:
            user_result = connection.exec_driver_sql(
                "INSERT INTO users (name, email, password_hash, role, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "Legacy SLA User",
                    "legacy.sla@example.com",
                    "$argon2id$placeholder",
                    "employee",
                    "2026-12-01 00:00:00.000000",
                ),
            )
            connection.exec_driver_sql(
                "INSERT INTO tickets "
                "(title, description, status, priority, reporter_id, "
                "created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    "Legacy Friday ticket",
                    "Created before SLA tracking existed.",
                    "open",
                    "high",
                    user_result.lastrowid,
                    "2026-12-11 22:00:00.000000",
                    "2026-12-11 22:00:00.000000",
                ),
            )

        command.upgrade(alembic_config, "head")

        with engine.connect() as connection:
            sla_column = next(
                column
                for column in inspect(connection).get_columns("tickets")
                if column["name"] == "sla_due_at"
            )
            assert sla_column["nullable"] is False

            stored_value = connection.exec_driver_sql(
                "SELECT sla_due_at FROM tickets WHERE title = ?",
                ("Legacy Friday ticket",),
            ).scalar_one()

        assert stored_value is not None
        # Friday 22:00 + 8 business hours rolls over the weekend to Monday 06:00.
        assert datetime.fromisoformat(stored_value) == datetime(2026, 12, 14, 6, 0)
    finally:
        engine.dispose()


def test_populated_db_migration_upgrades_legacy_users_and_blocks_placeholder_login(
    tmp_path: Path,
) -> None:
    project_root = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(project_root / "alembic.ini"))
    database_path = tmp_path / "populated_migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(alembic_config, "600de3337c04")

    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (name, email, role, created_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    "Legacy User",
                    "legacy@example.com",
                    "requester",
                    "2026-01-01 00:00:00",
                ),
            )

        command.upgrade(alembic_config, "head")
        engine.dispose()

        with engine.connect() as connection:
            legacy = connection.exec_driver_sql(
                "SELECT role, password_hash FROM users WHERE email = ?",
                ("legacy@example.com",),
            ).one()
            assert legacy.role == "employee"
            assert legacy.password_hash == "!UNSET_RESET_REQUIRED!"
            password_hash_column = next(
                column
                for column in inspect(connection).get_columns("users")
                if column["name"] == "password_hash"
            )
            assert password_hash_column["default"] is None

        migrated_session_factory = sessionmaker(
            bind=engine, autocommit=False, autoflush=False
        )

        def override_get_db():
            db = migrated_session_factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as test_client:
                for password in (
                    "!UNSET_RESET_REQUIRED!",
                    "legacy-password-2026",
                ):
                    response = test_client.post(
                        "/auth/token",
                        data={
                            "username": "legacy@example.com",
                            "password": password,
                        },
                    )
                    assert_unauthorized(response, instance="/auth/token")
        finally:
            app.dependency_overrides.pop(get_db, None)
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# Seed idempotency and seeded authentication
# ---------------------------------------------------------------------------


def test_seed_is_idempotent_and_seeded_users_can_authenticate(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Point the seeder at the isolated test engine before it opens any session.
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)

    first_run = seed_module.seed()
    assert first_run == {"users": 4, "tickets": 26, "comments": 27}

    second_run = seed_module.seed()
    assert second_run == {"users": 0, "tickets": 0, "comments": 0}

    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 4
        assert db.scalar(select(func.count()).select_from(Ticket)) == 26
        assert db.scalar(select(func.count()).select_from(Comment)) == 27
        seeded_users = db.scalars(select(User).order_by(User.id)).all()
        assert {user.role for user in seeded_users} == {"employee", "agent"}
        assert all(
            user.password_hash.startswith("$argon2id$") for user in seeded_users
        )
        user_ids = {user.email: user.id for user in seeded_users}

    ada = next(
        user
        for user in seed_module.USERS
        if user["email"] == "ada@example.com"
    )
    grace = next(
        user
        for user in seed_module.USERS
        if user["email"] == "grace@example.com"
    )

    ada_token = login(client, ada["email"], ada["password"])
    grace_token = login(client, grace["email"], grace["password"])

    users = client.get(
        "/users",
        headers=auth_headers(grace_token),
        params={"limit": 100},
    )
    assert users.status_code == 200
    assert users.json()["total"] == 4

    all_tickets = client.get(
        "/tickets",
        headers=auth_headers(grace_token),
        params={"limit": 100},
    )
    assert all_tickets.status_code == 200
    assert all_tickets.json()["total"] == 26

    ada_tickets = client.get(
        "/tickets",
        headers=auth_headers(ada_token),
        params={"limit": 100},
    )
    assert ada_tickets.status_code == 200
    assert ada_tickets.json()["total"] == 9
    assert all(
        item["reporter_id"] == user_ids[ada["email"]]
        for item in ada_tickets.json()["items"]
    )
