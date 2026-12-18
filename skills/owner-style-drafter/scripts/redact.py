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

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
PHONE = re.compile(
    r"(?<![\w+])(?:\+\d{1,3}[\s.\-]?)?(?:\(?\d{2,3}\)?[\s.\-]?)?\d{4,5}[\s.\-]?\d{4}(?!\d)"
)


def strip_quotes(text: str) -> str:
    kept = []
    for line in text.splitlines():
        if QUOTE_HEADER.match(line) or FORWARD_HEADER.match(line):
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
