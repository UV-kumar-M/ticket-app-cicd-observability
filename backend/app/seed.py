"""Idempotent synthetic data seeder for the Ticket API."""

from __future__ import annotations

from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import settings
from app.database import SessionLocal
from app.kb.store import get_kb_store
from app.models import Comment, Ticket, User, utc_now
from app.sla import calculate_sla_due_at


class UserSeed(TypedDict):
    """Synthetic user fixture with a development-only plaintext password."""

    name: str
    email: str
    password: str
    role: str


class TicketSeed(TypedDict):
    """Synthetic ticket fixture."""

    title: str
    description: str
    status: str
    priority: str
    category: str
    reporter_email: str


class CommentSeed(TypedDict):
    """Synthetic comment fixture."""

    ticket_title: str
    author_email: str
    body: str


# Development-only synthetic credentials, hashed with Argon2id before storage.
USERS: list[UserSeed] = [
    {
        "name": "Ada Example",
        "email": "ada@example.com",
        "password": "employee-ada-2026",  # nosec B105
        "role": "employee",
    },
    {
        "name": "Grace Example",
        "email": "grace@example.com",
        "password": "agent-grace-2026",  # nosec B105
        "role": "agent",
    },
    {
        "name": "Alan Example",
        "email": "alan@example.com",
        "password": "agent-alan-2026",  # nosec B105
        "role": "agent",
    },
    {
        "name": "Linus Example",
        "email": "linus@example.com",
        "password": "employee-linus-2026",  # nosec B105
        "role": "employee",
    },
]

TICKETS: list[TicketSeed] = [
    {
        "title": "Cannot reset password",
        "description": "The reset link in the email expires immediately.",
        "status": "open",
        "priority": "critical",
        "category": "access",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Invoice PDF is blank",
        "description": "Downloaded invoices are blank on the second page.",
        "status": "in_progress",
        "priority": "high",
        "category": "billing",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Feature request: dark mode",
        "description": "Please add a dark theme to the account settings page.",
        "status": "open",
        "priority": "low",
        "category": "general",
        "reporter_email": "grace@example.com",
    },
    {
        "title": "Login page times out",
        "description": "The login page spins forever behind the corporate proxy.",
        "status": "resolved",
        "priority": "medium",
        "category": "access",
        "reporter_email": "alan@example.com",
    },
    {
        "title": "Duplicate email notifications",
        "description": "Every ticket update sends two nearly identical emails.",
        "status": "closed",
        "priority": "low",
        "category": "it",
        "reporter_email": "linus@example.com",
    },
    {
        "title": "Export fails for large datasets",
        "description": "CSV export fails when the result exceeds 50,000 rows.",
        "status": "in_progress",
        "priority": "critical",
        "category": "it",
        "reporter_email": "linus@example.com",
    },
    {
        "title": "Typo on settings page",
        "description": "The billing section header reads 'Biling' instead of 'Billing'.",
        "status": "resolved",
        "priority": "low",
        "category": "billing",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Mobile app crashes on launch",
        "description": "The Android app closes immediately after the splash screen.",
        "status": "open",
        "priority": "high",
        "category": "it",
        "reporter_email": "grace@example.com",
    },
    # --- KB seed: 18 resolved/closed tickets (3 per topic) ---
    # Authentication / SSO (access)
    {
        "title": "SSO login fails after password reset",
        "description": "After resetting my password, SSO login keeps saying invalid credentials even though the new password works on email.",
        "status": "resolved",
        "priority": "high",
        "category": "access",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "MFA code not accepted during sign-in",
        "description": "The authenticator app code is rejected during sign-in and I cannot complete MFA.",
        "status": "resolved",
        "priority": "high",
        "category": "access",
        "reporter_email": "linus@example.com",
    },
    {
        "title": "Locked out of account after too many attempts",
        "description": "My account was locked after several failed login attempts and I cannot access SSO.",
        "status": "closed",
        "priority": "medium",
        "category": "access",
        "reporter_email": "grace@example.com",
    },
    # Network / VPN (it)
    {
        "title": "VPN disconnects every few minutes on hotel Wi-Fi",
        "description": "VPN drops after 2-3 minutes when connected to hotel Wi-Fi. Other networks seem stable.",
        "status": "resolved",
        "priority": "high",
        "category": "it",
        "reporter_email": "alan@example.com",
    },
    {
        "title": "Cannot connect to VPN from home network",
        "description": "The VPN client fails to establish a tunnel from my home internet connection.",
        "status": "resolved",
        "priority": "medium",
        "category": "it",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "VPN connected but internal sites unreachable",
        "description": "VPN shows connected but internal company sites and file shares do not load.",
        "status": "closed",
        "priority": "medium",
        "category": "it",
        "reporter_email": "linus@example.com",
    },
    # Hardware (it)
    {
        "title": "Laptop battery drains quickly",
        "description": "My laptop battery drops from full to empty in under two hours with light use.",
        "status": "resolved",
        "priority": "medium",
        "category": "it",
        "reporter_email": "grace@example.com",
    },
    {
        "title": "External monitor not detected over HDMI",
        "description": "Connecting an external monitor via HDMI does nothing; the laptop does not detect the display.",
        "status": "resolved",
        "priority": "low",
        "category": "it",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Keyboard keys repeating randomly",
        "description": "Several keyboard keys repeat characters while typing even with a light press.",
        "status": "closed",
        "priority": "medium",
        "category": "it",
        "reporter_email": "alan@example.com",
    },
    # Billing (billing)
    {
        "title": "Invoice total incorrect after discount",
        "description": "The latest invoice total is wrong because the discount was not applied correctly.",
        "status": "resolved",
        "priority": "high",
        "category": "billing",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Duplicate charge on monthly statement",
        "description": "I was charged twice for the same monthly subscription on this month's statement.",
        "status": "resolved",
        "priority": "high",
        "category": "billing",
        "reporter_email": "linus@example.com",
    },
    {
        "title": "Refund not received after cancellation",
        "description": "I cancelled last week but the refund has not appeared on my card.",
        "status": "closed",
        "priority": "medium",
        "category": "billing",
        "reporter_email": "grace@example.com",
    },
    # Email (it)
    {
        "title": "Outlook cannot send or receive email",
        "description": "Outlook is stuck and will not send or receive new messages since this morning.",
        "status": "resolved",
        "priority": "high",
        "category": "it",
        "reporter_email": "alan@example.com",
    },
    {
        "title": "Shared mailbox not visible in Outlook",
        "description": "A shared mailbox I used before no longer appears in Outlook.",
        "status": "resolved",
        "priority": "medium",
        "category": "it",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Email stuck in outbox and not delivering",
        "description": "Messages stay in the Outlook outbox and never deliver to recipients.",
        "status": "closed",
        "priority": "medium",
        "category": "it",
        "reporter_email": "linus@example.com",
    },
    # Software Access (access)
    {
        "title": "Need access to GitHub repository",
        "description": "I need access to the team GitHub repository for the new project.",
        "status": "resolved",
        "priority": "medium",
        "category": "access",
        "reporter_email": "linus@example.com",
    },
    {
        "title": "Request Jira project permission",
        "description": "Please grant me permission to the Jira project so I can view and create issues.",
        "status": "resolved",
        "priority": "low",
        "category": "access",
        "reporter_email": "ada@example.com",
    },
    {
        "title": "Slack channel access request for support team",
        "description": "I need to be added to the private Slack channel used by the support team.",
        "status": "closed",
        "priority": "low",
        "category": "access",
        "reporter_email": "grace@example.com",
    },
]

COMMENTS: list[CommentSeed] = [
    {
        "ticket_title": "Cannot reset password",
        "author_email": "grace@example.com",
        "body": "Thanks for reporting this. Could you confirm which email provider you use?",
    },
    {
        "ticket_title": "Cannot reset password",
        "author_email": "ada@example.com",
        "body": "It is a corporate Exchange account with link scanning enabled.",
    },
    {
        "ticket_title": "Invoice PDF is blank",
        "author_email": "alan@example.com",
        "body": "I can reproduce this with invoices that have more than one page.",
    },
    {
        "ticket_title": "Feature request: dark mode",
        "author_email": "grace@example.com",
        "body": "Adding this to the backlog for the next design review.",
    },
    {
        "ticket_title": "Export fails for large datasets",
        "author_email": "linus@example.com",
        "body": "The failure appears to happen while streaming the response.",
    },
    {
        "ticket_title": "Mobile app crashes on launch",
        "author_email": "alan@example.com",
        "body": "The crash logs point to a missing configuration value.",
    },
    # Agent resolution comments for KB-seeded resolved/closed tickets
    {"ticket_title": "Login page times out", "author_email": "grace@example.com", "body": "Cleared stale SSO sessions and had the proxy team allowlist the login domain; sign-in now completes behind the corporate proxy."},
    {"ticket_title": "Duplicate email notifications", "author_email": "alan@example.com", "body": "Disabled the duplicate workflow trigger and deduped notification jobs; only one email is sent per ticket update now."},
    {"ticket_title": "Typo on settings page", "author_email": "grace@example.com", "body": "Corrected the Billing header typo in the settings UI and published the fix."},
    {"ticket_title": "SSO login fails after password reset", "author_email": "grace@example.com", "body": "Reset the SSO account directory sync and cleared stale sessions; the new password now works for SSO sign-in."},
    {"ticket_title": "MFA code not accepted during sign-in", "author_email": "alan@example.com", "body": "Resynced the authenticator time window and re-registered MFA; verification codes are accepted again."},
    {"ticket_title": "Locked out of account after too many attempts", "author_email": "grace@example.com", "body": "Unlocked the account, reset the failed-attempt counter, and confirmed SSO access after a password reset."},
    {"ticket_title": "VPN disconnects every few minutes on hotel Wi-Fi", "author_email": "alan@example.com", "body": "Switched the VPN profile to TCP 443 and re-imported the client configuration; the tunnel stays stable on hotel Wi-Fi."},
    {"ticket_title": "Cannot connect to VPN from home network", "author_email": "grace@example.com", "body": "Updated the VPN gateway DNS and had the user reinstall the VPN profile; home-network connections now establish successfully."},
    {"ticket_title": "VPN connected but internal sites unreachable", "author_email": "alan@example.com", "body": "Fixed split-tunnel DNS routes and pushed the corrected VPN profile; internal sites resolve while connected."},
    {"ticket_title": "Laptop battery drains quickly", "author_email": "grace@example.com", "body": "Recalibrated the battery, updated BIOS/power drivers, and replaced the worn battery; runtime returned to normal."},
    {"ticket_title": "External monitor not detected over HDMI", "author_email": "alan@example.com", "body": "Installed the latest graphics driver and replaced the faulty HDMI adapter; the external monitor is detected."},
    {"ticket_title": "Keyboard keys repeating randomly", "author_email": "grace@example.com", "body": "Cleaned the keyboard assembly and replaced the defective keyboard; key repeat issue is resolved."},
    {"ticket_title": "Invoice total incorrect after discount", "author_email": "grace@example.com", "body": "Corrected the discount rule, regenerated the invoice, and issued a credit for the overcharge."},
    {"ticket_title": "Duplicate charge on monthly statement", "author_email": "alan@example.com", "body": "Identified the duplicate billing run, voided the extra charge, and refunded the duplicate payment."},
    {"ticket_title": "Refund not received after cancellation", "author_email": "grace@example.com", "body": "Confirmed the cancellation, processed the missing refund, and provided the refund transaction reference."},
    {"ticket_title": "Outlook cannot send or receive email", "author_email": "alan@example.com", "body": "Rebuilt the Outlook profile and repaired the mail sync connection; send/receive works normally."},
    {"ticket_title": "Shared mailbox not visible in Outlook", "author_email": "grace@example.com", "body": "Re-granted shared mailbox permissions and re-added the mailbox in Outlook; it is visible again."},
    {"ticket_title": "Email stuck in outbox and not delivering", "author_email": "alan@example.com", "body": "Cleared the stuck outbox message, repaired the SMTP send connector, and confirmed new mail delivers."},
    {"ticket_title": "Need access to GitHub repository", "author_email": "grace@example.com", "body": "Granted the requested GitHub repository access and confirmed the user can read and push to the project."},
    {"ticket_title": "Request Jira project permission", "author_email": "alan@example.com", "body": "Added the user to the correct Jira project role with browse/create permissions."},
    {"ticket_title": "Slack channel access request for support team", "author_email": "grace@example.com", "body": "Added the user to the private support Slack channel and confirmed access."},
]


def _get_or_create_user(db: Session, spec: UserSeed) -> tuple[User, bool]:
    """Return the seeded user, creating it only when it is absent."""
    user = db.scalar(select(User).where(User.email == spec["email"]))
    if user is not None:
        return user, False

    user = User(
        name=spec["name"],
        email=spec["email"],
        password_hash=hash_password(spec["password"]),
        role=spec["role"],
    )
    db.add(user)
    db.flush()
    return user, True


def _get_or_create_ticket(
    db: Session, spec: TicketSeed, reporter: User
) -> tuple[Ticket, bool]:
    """Return the seeded ticket, creating it only when it is absent."""
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.title == spec["title"],
            Ticket.reporter_id == reporter.id,
        )
    )
    if ticket is not None:
        return ticket, False

    created_at = utc_now()
    ticket = Ticket(
        title=spec["title"],
        description=spec["description"],
        status=spec["status"],
        priority=spec["priority"],
        category=spec.get("category", "general"),
        reporter_id=reporter.id,
        created_at=created_at,
        sla_due_at=calculate_sla_due_at(created_at, spec["priority"]),
    )
    db.add(ticket)
    db.flush()
    return ticket, True


def _get_or_create_comment(
    db: Session, spec: CommentSeed, ticket: Ticket, author: User
) -> tuple[Comment, bool]:
    """Return the seeded comment, creating it only when it is absent."""
    comment = db.scalar(
        select(Comment).where(
            Comment.ticket_id == ticket.id,
            Comment.author_id == author.id,
            Comment.body == spec["body"],
        )
    )
    if comment is not None:
        return comment, False

    comment = Comment(
        ticket_id=ticket.id,
        author_id=author.id,
        body=spec["body"],
    )
    db.add(comment)
    db.flush()
    return comment, True


def seed() -> dict[str, int]:
    """Populate synthetic data and return per-entity creation counts."""
    counts = {"users": 0, "tickets": 0, "comments": 0}

    with SessionLocal() as db:
        users: dict[str, User] = {}
        for user_spec in USERS:
            user, created = _get_or_create_user(db, user_spec)
            users[user_spec["email"]] = user
            counts["users"] += int(created)

        tickets: dict[str, Ticket] = {}
        for ticket_spec in TICKETS:
            reporter = users[ticket_spec["reporter_email"]]
            ticket, created = _get_or_create_ticket(db, ticket_spec, reporter)
            tickets[ticket_spec["title"]] = ticket
            counts["tickets"] += int(created)

        for comment_spec in COMMENTS:
            ticket = tickets[comment_spec["ticket_title"]]
            author = users[comment_spec["author_email"]]
            _, created = _get_or_create_comment(
                db, comment_spec, ticket, author
            )
            counts["comments"] += int(created)

        db.commit()

        # Best-effort KB sync after commit (no-op when provider/key unavailable).
        key = settings.gemini_api_key
        if settings.kb_autoindex and key is not None and key.get_secret_value().strip():
            try:
                result = get_kb_store().reindex(db)
                print(
                    "KB sync: "
                    f"indexed={result.indexed} skipped={result.skipped} "
                    f"removed={result.removed} total={result.total}"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"KB sync skipped: {exc}")

    return counts


def main() -> None:
    """Run the seeder and report what was created."""
    counts = seed()
    print(
        "Seed complete: "
        f"{counts['users']} users, {counts['tickets']} tickets, and "
        f"{counts['comments']} comments created."
    )


if __name__ == "__main__":
    main()
