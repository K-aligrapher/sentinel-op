"""Command safety checks and secret masking used before any sandbox exec or log write."""
from __future__ import annotations

import re
import shlex

import structlog

log = structlog.get_logger()

_BLOCKED = re.compile(
    r"rm\s+-rf|>>\s*/etc|[;&|]\s*curl|\bwget\s|chmod\s+777|\bsudo\b|/etc/passwd|/etc/shadow|"
    r"base64\s+-d\b[^\n]*\|\s*(ba)?sh|curl\s+\S+[^\n|]*\|\s*(ba)?sh|\bmkfs\b|\bdd\s+if=|:\(\)\s*\{\s*:",
    re.IGNORECASE,
)
_ALLOWED_KUBECTL = re.compile(
    r"^kubectl\s+(?:(?:get|describe|logs|top|diff|explain|api-resources|version)\b|"
    r"patch\s+[^\n]*--dry-run=(?:client|server)\b|"
    r"rollout\s+undo\s+[^\n]*--dry-run=(?:client|server)\b)",
    re.IGNORECASE,
)
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\b(password|api[_-]?key|secret|token)\s*[=:]\s*\S+"), r"\1=REDACTED"),
    (re.compile(r"Bearer\s+\S+"), "Bearer REDACTED"),
    (re.compile(r"\b[A-Za-z0-9_\-]{30,}\b"), "REDACTED_TOKEN"),
]


def is_safe_command(cmd: str) -> bool:
    """True when cmd has no blocked pattern and every kubectl command is read-only / dry-run."""
    if _BLOCKED.search(cmd):
        log.error("security.blocked_command", cmd=cmd[:120], reason="blocked_pattern")
        return False
    if re.search(r"\$\(|`", cmd):
        log.warning("security.blocked_command", cmd=cmd[:120], reason="command_substitution")
        return False

    for segment in _split_shell_commands(cmd):
        try:
            tokens = shlex.split(segment)
        except ValueError:
            log.warning("security.blocked_command", cmd=segment[:120], reason="invalid_shell_syntax")
            return False
        if not tokens:
            continue
        if any(re.search(r"\bkubectl\b", token) for token in tokens):
            command = " ".join(tokens)
            if tokens[0].lower() != "kubectl" or not _ALLOWED_KUBECTL.match(command):
                log.warning("security.kubectl_not_whitelisted", cmd=segment[:120])
                return False
    return True


def _split_shell_commands(script: str) -> list[str]:
    segments: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    index = 0
    while index < len(script):
        char = script[index]
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\" and quote != "'":
            current.append(char)
            escaped = True
        elif quote:
            current.append(char)
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            current.append(char)
            quote = char
        elif char in ";&|\n":
            segment = "".join(current).strip()
            if segment:
                segments.append(segment)
            current = []
            if char in ";&|" and index + 1 < len(script) and script[index + 1] == char:
                index += 1
        else:
            current.append(char)
        index += 1
    segment = "".join(current).strip()
    if segment:
        segments.append(segment)
    return segments


def mask_secrets(text: str) -> str:
    """Redact tokens, bearer headers and key=value secrets from a string before it is logged."""
    if not isinstance(text, str):
        return text
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text
