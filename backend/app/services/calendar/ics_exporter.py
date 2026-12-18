import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol


class CalendarJobProtocol(Protocol):
    title: str
    company: str
    url: str | None


class CalendarApplicationProtocol(Protocol):
    id: uuid.UUID
    status: str
    deadline_at: datetime | None
    next_action_at: datetime | None
    notes: str | None
    job: CalendarJobProtocol | None


def _escape_ics_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _format_ics_utc(dt: datetime) -> str:
    utc_dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return utc_dt.strftime("%Y%m%dT%H%M%SZ")


def generate_applications_ics(applications: Sequence[CalendarApplicationProtocol]) -> str:
    """Build an RFC 5545 iCalendar feed for application deadlines and next actions."""
    now_stamp = _format_ics_utc(datetime.now(UTC))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Internship Radar//Application Tracker//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]

    for app in applications:
        if app.status == "rejected":
            continue

        job_title = app.job.title if app.job else "Internship Application"
        company = app.job.company if app.job else ""
        job_url = app.job.url if app.job else None

        if app.deadline_at is not None:
            dt_start = _format_ics_utc(app.deadline_at)
            dt_end = _format_ics_utc(app.deadline_at + timedelta(hours=1))
            summary = _escape_ics_text(f"[Deadline] {job_title} — {company}")
            desc_parts = [f"Status: {app.status}"]
            if job_url:
                desc_parts.append(f"URL: {job_url}")
            if app.notes:
                desc_parts.append(f"Notes: {app.notes}")
            description = _escape_ics_text("\n".join(desc_parts))

            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:deadline-{app.id}@internship-radar.dev",
                    f"DTSTAMP:{now_stamp}",
                    f"DTSTART:{dt_start}",
                    f"DTEND:{dt_end}",
                    f"SUMMARY:{summary}",
                    f"DESCRIPTION:{description}",
                    "END:VEVENT",
                ]
            )

        if app.next_action_at is not None:
            dt_start = _format_ics_utc(app.next_action_at)
            dt_end = _format_ics_utc(app.next_action_at + timedelta(minutes=30))
            summary = _escape_ics_text(f"[Follow-up] {job_title} — {company}")
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:action-{app.id}@internship-radar.dev",
                    f"DTSTAMP:{now_stamp}",
                    f"DTSTART:{dt_start}",
                    f"DTEND:{dt_end}",
                    f"SUMMARY:{summary}",
                    "END:VEVENT",
                ]
            )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
