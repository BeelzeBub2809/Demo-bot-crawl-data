from __future__ import annotations

import random
import smtplib
import string
import time
from datetime import datetime, timezone

import dns.resolver
from email_validator import EmailNotValidError, validate_email

from config.settings import settings


_CATCH_ALL_CACHE: dict[str, dict] = {}


def syntax_check(email: str) -> bool:
    try:
        validate_email(email, check_deliverability=False)
        return True
    except EmailNotValidError:
        return False


def get_mx_records(domain: str) -> list[str]:
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=5)
        sorted_answers = sorted(answers, key=lambda answer: int(answer.preference))
        return [str(answer.exchange).rstrip(".") for answer in sorted_answers]
    except Exception:
        return []


def _random_local_part(length: int = 24) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "verify-" + "".join(random.choice(alphabet) for _ in range(length))


def _status_from_smtp_response(code: int, message: bytes | str) -> str:
    text = message.decode(errors="ignore") if isinstance(message, bytes) else str(message)
    text_lower = text.lower()
    if 200 <= code < 300:
        return "valid"

    policy_indicators = (
        "badmailfrom",
        "sender",
        "spam",
        "blacklist",
        "blocked",
        "policy",
        "5.7.1",
        "relay",
        "reputation",
        "access denied",
    )
    if any(indicator in text_lower for indicator in policy_indicators):
        return "unknown"

    recipient_indicators = (
        "user unknown",
        "unknown user",
        "no such user",
        "no such recipient",
        "recipient address rejected",
        "recipient unknown",
        "mailbox unavailable",
        "invalid recipient",
        "address rejected",
        "does not exist",
    )
    if code in {550, 551, 552, 553} and any(indicator in text_lower for indicator in recipient_indicators):
        return "invalid"
    return "unknown"


def smtp_check(email: str, mx_records: list[str] | None = None, timeout: int | None = None) -> dict:
    """Verify recipient with SMTP RCPT TO only. Never sends DATA or email content."""
    mx_records = mx_records or get_mx_records(email.rsplit("@", 1)[-1])
    timeout = timeout or settings.smtp_timeout
    last_detail = "SMTP not attempted"

    for mx in mx_records[: max(1, settings.smtp_max_mx)]:
        server: smtplib.SMTP | None = None
        try:
            server = smtplib.SMTP(mx, 25, timeout=timeout)
            server.set_debuglevel(0)
            helo_code, _ = server.ehlo(settings.smtp_helo_domain)
            if helo_code >= 400:
                server.helo(settings.smtp_helo_domain)

            mail_code, mail_message = server.mail(settings.smtp_from_email)
            if mail_code >= 400:
                last_detail = f"MAIL FROM rejected by {mx}: {mail_code} {mail_message!r}"
                continue

            started = time.monotonic()
            rcpt_code, rcpt_message = server.rcpt(email)
            latency_ms = round((time.monotonic() - started) * 1000, 2)
            status = _status_from_smtp_response(rcpt_code, rcpt_message)
            detail = f"SMTP RCPT TO via {mx}: {rcpt_code} {rcpt_message!r}; latency_ms={latency_ms}; no DATA sent"
            return {"status": status, "detail": detail, "smtp_code": rcpt_code, "mx": mx, "latency_ms": latency_ms}
        except (OSError, smtplib.SMTPException) as exc:
            last_detail = f"SMTP failed via {mx}: {exc}"
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:
                    try:
                        server.close()
                    except Exception:
                        pass
            if settings.smtp_delay > 0:
                time.sleep(settings.smtp_delay)

    return {"status": "unknown", "detail": last_detail, "smtp_code": None, "mx": None, "latency_ms": None}


def _catch_all_result_detail(result: dict) -> str:
    return (
        f"catch_all={result['status']} confidence={result['confidence']} "
        f"accepted={result['accepted']} rejected={result['rejected']} unknown={result['unknown']}"
    )


def detect_catch_all(domain: str, mx_records: list[str] | None = None) -> dict:
    if domain in _CATCH_ALL_CACHE:
        return _CATCH_ALL_CACHE[domain]

    probe_count = max(1, settings.smtp_catch_all_probes)
    min_accepts = min(max(1, settings.smtp_catch_all_min_accepts), probe_count)
    min_rejects = min(max(1, settings.smtp_catch_all_min_rejects), probe_count)
    probes: list[dict] = []

    for _ in range(probe_count):
        probe_email = f"{_random_local_part()}@{domain}"
        result = smtp_check(probe_email, mx_records=mx_records)
        probes.append(
            {
                "email": probe_email,
                "status": result["status"],
                "smtp_code": result.get("smtp_code"),
                "mx": result.get("mx"),
                "latency_ms": result.get("latency_ms") if settings.smtp_catch_all_track_latency else None,
            }
        )

    accepted = sum(1 for probe in probes if probe["status"] == "valid")
    rejected = sum(1 for probe in probes if probe["status"] == "invalid")
    unknown = probe_count - accepted - rejected

    if accepted >= min_accepts:
        status = "catch_all"
        confidence = round(accepted / probe_count * 100)
    elif rejected >= min_rejects:
        status = "not_catch_all"
        confidence = round(rejected / probe_count * 100)
    else:
        status = "inconclusive"
        confidence = round(max(accepted, rejected, unknown) / probe_count * 100)

    _CATCH_ALL_CACHE[domain] = {
        "status": status,
        "confidence": confidence,
        "accepted": accepted,
        "rejected": rejected,
        "unknown": unknown,
        "probes": probes,
    }
    return _CATCH_ALL_CACHE[domain]


def validate_email_address(email: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    if not syntax_check(email):
        return {"email": email, "status": "invalid", "detail": "syntax invalid", "validated_at": now}
    domain = email.rsplit("@", 1)[-1]
    mx_records = get_mx_records(domain)
    if not mx_records:
        return {"email": email, "status": "unknown", "detail": "no MX records found", "validated_at": now}

    if not settings.smtp_enable:
        return {"email": email, "status": "syntax_valid", "detail": f"MX found: {mx_records[0]}; SMTP disabled", "validated_at": now}

    catch_all = detect_catch_all(domain, mx_records=mx_records)
    smtp_result = smtp_check(email, mx_records=mx_records)
    status = smtp_result["status"]
    detail = smtp_result["detail"]
    catch_all_detail = _catch_all_result_detail(catch_all)

    if status == "valid" and catch_all["status"] == "catch_all":
        status = "risky"
        detail = f"Domain appears catch-all ({catch_all_detail}); {detail}"
    elif status == "valid" and catch_all["status"] == "not_catch_all":
        detail = f"SMTP confirmed recipient ({catch_all_detail}); {detail}"
    elif status == "valid" and catch_all["status"] == "inconclusive":
        status = "risky"
        detail = f"Catch-all detection inconclusive ({catch_all_detail}); {detail}"
    elif status == "unknown":
        detail = f"MX found: {mx_records[0]}; {catch_all_detail}; {detail}"

    return {"email": email, "status": status, "detail": detail, "validated_at": now}


def bulk_validate(emails: list[str]) -> list[dict]:
    return [validate_email_address(email) for email in emails]
