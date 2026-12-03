"""Helpers that hide personal details before they leave the API."""


def mask_email(email: str | None) -> str | None:
    """'sarah.demo@example.com' -> 's***@example.com'"""
    if not email or "@" not in email:
        return None
    user, domain = email.split("@", 1)
    return f"{user[:1]}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """'+1 555 010 4821' -> '***-***-4821'"""
    digits = "".join(c for c in (phone or "") if c.isdigit())
    return f"***-***-{digits[-4:]}" if len(digits) >= 4 else None
