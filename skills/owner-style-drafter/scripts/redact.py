#!/usr/bin/env python3
"""Prepare one owner-written message for style learning: stdin -> stdout.

1. Drop quoted and forwarded blocks, so only the owner's own words remain:
   `>` lines, "Em ... escreveu:" / "On ... wrote:" headers and everything after them,
   "---------- Forwarded message" / "Mensagem encaminhada" blocks.
2. Redact PII to tokens: {email} {url} {cpf} {cnpj} {phone}.

Stdlib only. It never prints the input it removed. Third-party names are NOT detected
here (no reliable regex); the agent replaces them with {contato} before persisting.
"""
from __future__ import annotations

import re
import sys

QUOTE_HEADER = re.compile(
    r"^\s*(?:em\s.+\sescreveu:|on\s.+\swrote:|le\s.+\sa\s+écrit\s*:|el\s.+\sescribió:)\s*$",
    re.IGNORECASE,
)
FORWARD_HEADER = re.compile(
    r"^\s*(?:-{2,}\s*(?:forwarded message|mensagem encaminhada|original message|"
    r"mensagem original)\s*-{0,}|begin forwarded message:|mensagem encaminhada:?|"
    r"\[?encaminhada\]?|forwarded)\s*$",
    re.IGNORECASE,
)

# Outlook-style header block: `De:`/`From:` followed within 3 lines by another header field.
OUTLOOK_FROM = re.compile(r"^\s*\*?(?:de|from)\s*:\*?\s+\S", re.IGNORECASE)
OUTLOOK_FIELD = re.compile(
    r"^\s*\*?(?:enviado|enviada|sent|data|date|para|to|subject|assunto)\s*:", re.IGNORECASE
)
# Fields that almost never open owner prose; one of them corroborates a From/De line alone.
# `To:`/`Para:` and `Data:`/`Date:` stay weak ("To: be honest...", "Data: 20/12") and need a
# second field or an address.
OUTLOOK_STRONG_FIELD = re.compile(
    r"^\s*\*?(?:enviado|enviada|sent|subject|assunto)\s*:", re.IGNORECASE
)
# `Date:`/`Data:` is strong only when its value looks like a mail timestamp: a 4-digit year
# and an hh:mm time ("Tue, 15 Dec 2026 09:00:00 +0000"). "Data: 20/12" and "Date: TBD" stay weak.
# A mail client also writes a month or weekday name ("Tue, 15 Dec 2026 09:00", "terça-feira,
# 3 de março de 2026 10:00"); owner prose such as "Date: 2026-12-20 at 09:00" has none.
# Whole tokens only: an abbreviation or the full name, never any word that starts with one
# ("marcar", "setup", "outro", "abraço" must not count).
_MONTH_OR_DAY = (
    r"jan(?:uary|eiro)?|feb(?:ruary)?|fev(?:ereiro)?|mar(?:ch|ço|co)?|apr(?:il)?|"
    r"abr(?:il)?|may|mai(?:o)?|jun(?:e|ho)?|jul(?:y|ho)?|aug(?:ust)?|ago(?:sto)?|"
    r"sep(?:t|tember)?|set(?:embro)?|oct(?:ober)?|out(?:ubro)?|nov(?:ember|embro)?|"
    r"dec(?:ember)?|dez(?:embro)?|"
    r"mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:rs|rsday)?|fri(?:day)?|"
    r"sat(?:urday)?|sun(?:day)?|seg(?:unda)?|ter(?:ça|ca)?|qua(?:rta)?|qui(?:nta)?|"
    r"sex(?:ta)?|s[aá]b(?:ado)?|dom(?:ingo)?"
)
# A structured numeric timestamp also counts: ISO/RFC-style date + hh:mm:ss, or date + hh:mm
# + UTC offset/zone ("2026-12-20 09:00:00 +0000", "20/12/2026 09:00 -0300"). Scheduling prose
# ("Date: 2026-12-20 at 09:00") has neither seconds nor a zone, so it stays weak.
_NUMERIC_TS = (
    r"(?:(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2})"
    # Without seconds the zone must look like a client wrote it: ISO "T09:00+01:00" /
    # "T09:00Z", "09:00 -0300", "09:00 UTC", "09:00+01:00" or "09:00 +01:00" (a range never
    # uses "+"). The spaced minus colon form is decided in `_spaced_minus_offset`.
    r"(?:[T\s,]+\d{1,2}:\d{2}:\d{2}(?:\.\d+)?(?:\s*(?:z|utc|gmt|[+-]\d{2}:?\d{2}))?"
    r"|T\d{1,2}:\d{2}(?:z|[+-]\d{2}:?\d{2})"
    r"|[\s,]+\d{1,2}:\d{2}(?:z|\s+(?:utc|gmt|[+-]\d{4})|\s*\+\d{2}:?\d{2}))(?![\w:])"
)
# "09:00 -03:00" (offset) vs "09:00 -10:00" (scheduling range). A range ends later than it
# starts, so the minus form counts as an offset only when the second value is earlier than
# the first and looks like a real zone (hour <= 12, minutes 00/30/45). A Hawaii header
# ("09:00 -10:00") is then read as weak; its Subject/To fields still cut it.
_SPACED_MINUS = re.compile(
    r"^\s*\*?(?:data|date|enviado|enviada|sent)\s*:\*?\s*.*?"
    r"(?:(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2})"
    r"[T\s,]+(\d{1,2}):(\d{2})\s+-(\d{2}):(00|30|45)\s*$",
    re.IGNORECASE,
)


def _spaced_minus_offset(line: str) -> bool:
    m = _SPACED_MINUS.match(line)
    if not m:
        return False
    h1, m1, h2, m2 = (int(g) for g in m.groups())
    return h2 <= 12 and (h2, m2) < (h1, m1)


def is_mail_timestamp(line: str) -> bool:
    """True when a Date:/Data: header line carries a mail-client timestamp."""
    line = " ".join(line.split())[:200]  # header lines are short; keeps the regex linear
    return bool(DATE_TIMESTAMP_FIELD.match(line)) or _spaced_minus_offset(line)


DATE_TIMESTAMP_FIELD = re.compile(
    r"^\s*\*?(?:data|date)\s*:\*?\s*(?:"
    r"(?=.*\b(?:19|20)\d{2}\b)(?=.*\b\d{1,2}:\d{2}\b)"
    rf"(?=.*(?<![\wç])(?:{_MONTH_OR_DAY})(?:-feira)?\.?(?![\wç]))"
    rf"|{_NUMERIC_TS})",
    re.IGNORECASE,
)

# Bounded on both sides: a left lookbehind stops the engine from rescanning a long
# `@`-less run from every offset (quadratic), and the length caps follow RFC 5321.
EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,253}\.[A-Za-z]{2,24}"
)
URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
CNPJ = re.compile(r"(?<!\d)\d{2}[.\s]?\d{3}[.\s]?\d{3}/?\d{4}[-\s]?\d{2}(?!\d)")
CPF = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}(?!\d)")
# North American numbers: (415) 555-2671, +1 202-555-0123, 202.555.0123. The separator
# between the 3- and 4-digit groups is required, so plain digit runs are left to the others.
NA_PHONE = re.compile(
    r"(?<![\w+])(?:\+1[\s.\-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.\-])\d{3}[\s.\-]\d{4}(?!\d)"
)
PHONE = re.compile(
    r"(?<![\w+])(?:\+\d{1,3}[\s.\-]?)?(?:\(?\d{2,3}\)?[\s.\-]?)?"
    r"(?:9[\s.\-]?\d{4}|\d{4,5})[\s.\-]?\d{4}(?!\d)"
)


def _header_at(lines: list[str], i: int, k: int) -> bool:
    """True when lines i..i+k-1, joined, form a reply attribution."""
    return i + k <= len(lines) and bool(
        QUOTE_HEADER.match(" ".join(s.strip() for s in lines[i:i + k])))


# Extra Outlook header lines that may follow the From/De line inside one header block.
OUTLOOK_CONT = re.compile(r"^\s*\*?(?:cc|cco|bcc)\s*:", re.IGNORECASE)


def header_span(lines: list[str], i: int) -> int:
    """Number of lines the reply/forward header starting at line i covers (0 = no header).

    A wrapped Gmail attribution covers 2-3 lines; an Outlook block covers the From/De line
    plus the header fields right after it."""
    if not _is_cut(lines, i):
        return 0
    line = lines[i]
    if QUOTE_HEADER.match(line) or FORWARD_HEADER.match(line):
        return 1
    for k in (2, 3):
        if _header_at(lines, i, k):
            return k
    span = 1
    while i + span < len(lines) and (OUTLOOK_FIELD.match(lines[i + span])
                                     or OUTLOOK_CONT.match(lines[i + span])):
        span += 1
    return span


def _is_cut(lines: list[str], i: int) -> bool:
    line = lines[i]
    if QUOTE_HEADER.match(line) or FORWARD_HEADER.match(line):
        return True
    # Gmail wraps long attributions over two or three lines (date, name + "<", address +
    # "> escreveu:"). Join only when no shorter attribution starts on a LATER line of the
    # window: an owner line that merely starts with "Em"/"On" ("Em breve te mando...") must
    # not be swallowed by the real header right below it; the cut happens at that header.
    for k in (2, 3):
        if _header_at(lines, i, k) and not any(
                _header_at(lines, i + j, m) for j in range(1, k) for m in range(1, k - j + 1)):
            return True
    if OUTLOOK_FROM.match(line):
        # A real header carries an address on the From line or at least two more header fields;
        # owner prose such as "From: the start..." / "To: be honest..." must not cut the sample.
        window = lines[i + 1:i + 4]
        fields = sum(bool(OUTLOOK_FIELD.match(n)) for n in window)
        # Header field lines are short; cap what the lookahead-heavy timestamp regex sees so a
        # padded line cannot make it quadratic.
        strong = any(OUTLOOK_STRONG_FIELD.match(n) or is_mail_timestamp(n) for n in window)
        return fields >= 2 or strong or (fields >= 1 and "@" in line)
    return False


def strip_quotes(text: str) -> str:
    lines = text.splitlines()
    kept = []
    for i, line in enumerate(lines):
        if _is_cut(lines, i):
            break  # everything below a reply/forward header is someone else's text
        if line.lstrip().startswith(">"):
            continue
        kept.append(line)
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept)


def redact(text: str) -> str:
    # Order matters: emails and URLs first (they contain digits), CNPJ before CPF
    # (a CNPJ contains a CPF-shaped run), phone last.
    text = EMAIL.sub("{email}", text)
    text = URL.sub("{url}", text)
    text = CNPJ.sub("{cnpj}", text)
    text = CPF.sub("{cpf}", text)
    text = NA_PHONE.sub("{phone}", text)
    text = PHONE.sub("{phone}", text)
    return text


def clean(text: str) -> str:
    return redact(strip_quotes(text))


def main() -> int:
    data = sys.stdin.read()
    out = clean(data)
    sys.stdout.write(out + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
