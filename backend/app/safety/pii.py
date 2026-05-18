import re


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
HANDLE_RE = re.compile(r"(?<!\w)@[\w.]{3,32}")
MESSENGER_RE = re.compile(r"\b(?:telegram|whatsapp|wa|tg)\s*[:=]?\s*(@?[\w.+-]{3,32})", re.IGNORECASE)
ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-zА-Яа-я0-9 .'-]{2,60}\s+"
    r"(?:street|st\.?|avenue|ave\.?|road|rd\.?|lane|ln\.?|drive|dr\.?|"
    r"улица|ул\.?|проспект|пр\.?|көшесі)\b",
    re.IGNORECASE,
)


def redact_pii(text: str) -> str:
    redacted = EMAIL_RE.sub("[redacted-email]", text)
    redacted = MESSENGER_RE.sub(lambda match: match.group(0).split(match.group(1))[0] + "[redacted-handle]", redacted)
    redacted = HANDLE_RE.sub("[redacted-handle]", redacted)
    redacted = PHONE_RE.sub("[redacted-phone]", redacted)
    redacted = ADDRESS_RE.sub("[redacted-address]", redacted)
    return redacted


def detect_pii(text: str) -> dict:
    findings = []
    checks = [
        ("email", EMAIL_RE),
        ("phone", PHONE_RE),
        ("messenger_handle", MESSENGER_RE),
        ("social_handle", HANDLE_RE),
        ("address", ADDRESS_RE),
    ]
    for label, pattern in checks:
        if pattern.search(text):
            findings.append(label)
    return {
        "has_pii": bool(findings),
        "types": findings,
        "redacted_text": redact_pii(text),
    }
