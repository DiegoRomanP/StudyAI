"""Throwaway-mail guard for the welcome credits."""

from __future__ import annotations

# shortcut: lista estática corta, cambiar a un servicio o lista mantenida si hay abuso
DISPOSABLE_EMAIL_DOMAINS = frozenset(
    {
        "mailinator.com", "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "sharklasers.com",
        "10minutemail.com", "10minutemail.net", "tempmail.com", "temp-mail.org", "temp-mail.io",
        "throwawaymail.com", "yopmail.com", "yopmail.net", "trashmail.com", "getnada.com", "maildrop.cc",
        "dispostable.com", "fakeinbox.com", "mintemail.com", "mohmal.com", "emailondeck.com",
        "tempail.com", "burnermail.io", "mailnesia.com", "spamgourmet.com", "moakt.com",
        "mailinator.net", "mailinator2.com", "guerrillamailblock.com", "grr.la", "pokemail.net", "spam4.me",
        "10minutemail.co.uk", "yopmail.fr", "cool.fr.nf", "jetable.fr.nf", "jetable.org", "trashmail.de",
        "trashmail.net", "trashmail.me", "mytemp.email", "tempr.email", "discard.email", "tempmailo.com",
        "emailfake.com", "mail.tm", "mail.gw", "inboxkitten.com", "harakirimail.com", "mailpoof.com",
        "dropmail.me", "minuteinbox.com", "getairmail.com", "tmpmail.org", "tmpmail.net", "1secmail.com",
        "1secmail.org", "1secmail.net", "mailcatch.com", "anonbox.net", "tempinbox.com", "fakemail.net",
        "emailtemp.org", "spambox.us", "mailnull.com", "33mail.com", "byom.de", "tmail.ws",
    }
)


def is_disposable_email(email: str) -> bool:
    """Matches the domain or any parent, so ``x.mailinator.com`` counts too."""
    parts = email.rsplit("@", 1)[-1].strip().lower().rstrip(".").split(".")
    return any(".".join(parts[i:]) in DISPOSABLE_EMAIL_DOMAINS for i in range(len(parts) - 1))


def normalize_email(email: str) -> str:
    """One key per inbox: lowercase, no ``+tag`` and, for Gmail, no dots (a+b@x and a@x are the same inbox)."""
    local, _, domain = email.strip().lower().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"
