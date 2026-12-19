#!/usr/bin/env python3
"""Deterministic disclosure and send-mode policy for owner-style-drafter.

Decides, for one reply, the highest send mode the owner may use and the AI-disclosure level
that mode needs. The legal floor (hard-blocks and the autonomous matrix) lives in this file;
the owner config can only tighten it or opt in to modes the floor already permits.

Exit codes: 0 = requested mode allowed as asked; 2 = downgraded or blocked;
1 = bad input (JSON error on stderr). Stdout is always one JSON object on exit 0 and 2.

Not legal advice. See references/disclosure-policy.md for the sources behind each rule.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from redact import OUTLOOK_FROM, _is_cut as is_reply_header, header_span  # noqa: E402

# Forward markers only. "-----Original Message-----" / "Mensagem original" open a REPLY
# (the contact may bottom-post below it), so they are not in this set.
_QUOTE_PREFIX = re.compile(r"^\s*(?:>\s*)+")
FORWARD_ONLY = re.compile(
    r"^\s*(?:-{2,}\s*(?:forwarded message|mensagem encaminhada)\s*-{0,}|"
    r"begin forwarded message:|mensagem encaminhada:?|\[?encaminhada\]?|forwarded)\s*$",
    re.IGNORECASE,
)

POLICY_VERSION = "1"

MODES = ["blocked", "draft", "assisted_send", "autonomous"]  # ordered, low to high
LEVELS = ["optional", "recommended", "required_policy", "required_legal", "blocked"]
JURISDICTIONS = ["BR", "EU", "US-CA", "US-UT"]
STRICTEST_FALLBACK = ["BR", "EU"]  # unknown or OTHER jurisdiction: strictest of these

CATEGORIES = [
    "family", "friends", "partner-spouse", "groups", "professional", "clients-pf",
    "clients-pj", "suppliers", "providers", "business-partners", "community",
    "unknown-first-contact",
]
SENSITIVE_TOPICS = ["health", "legal", "finance", "minors", "grief-crisis", "politics"]
COMMITMENT_TOPICS = [
    "price", "discount", "payment", "contract", "signature", "acceptance", "deadline",
    "cancel", "commitment",
]
TOPICS = SENSITIVE_TOPICS + COMMITMENT_TOPICS

RP, RL, OPT, BLK = "required_policy", "required_legal", "optional", "blocked"
B2B = {"BR": RP, "EU": RL, "US-CA": RP, "US-UT": RP}
# Disclosure level for mode=autonomous, per category x recipient jurisdiction.
MATRIX = {
    "family": {"BR": RP, "EU": RP, "US-CA": OPT, "US-UT": OPT},
    "friends": {"BR": RP, "EU": RP, "US-CA": OPT, "US-UT": OPT},
    "partner-spouse": {"BR": RP, "EU": RP, "US-CA": RP, "US-UT": RP},
    "groups": {j: BLK for j in JURISDICTIONS},
    "professional": dict(B2B),
    "clients-pf": {"BR": RP, "EU": RL, "US-CA": RL, "US-UT": RL},
    "clients-pj": dict(B2B),
    "suppliers": dict(B2B),
    "providers": dict(B2B),
    "business-partners": dict(B2B),
    "community": dict(B2B),
    "unknown-first-contact": {j: BLK for j in JURISDICTIONS},
}
# Categories that can never go above draft, whatever the config says.
DRAFT_ONLY_CATEGORIES = {"groups", "unknown-first-contact"}
# Categories whose BR level becomes required_legal once PL 2338/2023 is law.
PROFESSIONAL_CATEGORIES = {
    "professional", "clients-pf", "clients-pj", "suppliers", "providers", "business-partners",
    "community",
}
# Categories that get the commitment notice whenever a commitment topic is in play (any
# mode), and always on an autonomous send.
COMMITMENT_NOTICE_CATEGORIES = {"clients-pf", "clients-pj", "suppliers", "providers",
                                "business-partners"}
AUTONOMOUS_NOTICE_CATEGORIES = {"clients-pf", "clients-pj"}
# Built-in opt-out triggers. Config `opt_out.triggers` can only ADD to these (legal §6 item 10;
# the disclosure text promises that "HUMANO"/"HUMAN" works).
DEFAULT_OPTOUT_TRIGGERS = ["HUMANO", "HUMAN", "PARAR IA", "STOP IA", "STOP AI", "sem robô",
                           "fala você"]
# Courtesy words that may surround a trigger on its line without making it prose.
_COURTESY = ["por favor", "por gentileza", "porfavor", "pf", "pfv", "pfvr", "please", "pls",
             "plz", "agora", "ja", "now", "obrigado", "obrigada", "valeu", "thanks",
             "thank you", "ok", "oi", "ola", "hi", "hey"]

# Per channel: highest send mode the platform terms allow, and whether the owner's
# messages there may feed style learning.
CHANNELS = {
    "gmail": {"ceiling": "autonomous", "style_source": "owner_outgoing_only"},
    "email": {"ceiling": "autonomous", "style_source": "owner_outgoing_only"},
    "whatsapp_personal": {"ceiling": "draft", "style_source": "manual_export_only"},
    "whatsapp_business": {"ceiling": "autonomous", "style_source": "owner_outgoing_only"},
    "discord_user": {"ceiling": "draft", "style_source": "official_data_package"},
    "discord_bot": {"ceiling": "autonomous", "style_source": "blocked"},
    "slack_user": {"ceiling": "draft", "style_source": "org_approval_required"},
    "slack_internal_app": {"ceiling": "assisted_send", "style_source": "org_approval_required"},
    "telegram_user_api": {"ceiling": "draft", "style_source": "blocked"},
    "telegram_bot_api": {"ceiling": "autonomous", "style_source": "blocked"},
}
PERSONAL_ACCOUNT_CHANNELS = {"whatsapp_personal", "discord_user", "slack_user",
                             "telegram_user_api"}
# Style sources that need an owner-supplied export or an org approval recorded in
# `style.approved_sources` before they may feed learning.
STYLE_SOURCES_NEEDING_APPROVAL = {"org_approval_required", "manual_export_only",
                                  "official_data_package"}

# Legal §7.2 last column: the only channels on which a category may ever go autonomous.
# Every other channel caps that category at assisted_send. Categories absent here
# (groups, unknown-first-contact) are draft-only anyway.
_MAIL = {"gmail", "email"}
AUTONOMOUS_CHANNELS_BY_CATEGORY = {
    "family": _MAIL,
    "friends": _MAIL,
    "partner-spouse": _MAIL,
    "professional": _MAIL | {"slack_internal_app"},
    "clients-pf": _MAIL | {"whatsapp_business"},
    "clients-pj": _MAIL | {"whatsapp_business"},
    "suppliers": _MAIL | {"whatsapp_business"},
    "providers": _MAIL | {"whatsapp_business"},
    "business-partners": _MAIL | {"whatsapp_business"},
    "community": _MAIL,
}


class InputError(Exception):
    pass


# --------------------------------------------------------------------------------------
# Minimal YAML-subset reader (stdlib only): block maps, scalars, `- item` lists and
# inline `[a, b]` lists. Anything else is rejected loudly rather than guessed.
# --------------------------------------------------------------------------------------
def _scalar(raw: str):
    s = raw.strip()
    if s == "" or s in ("~", "null"):
        return None
    if (s[0] == s[-1]) and s[0] in "\"'" and len(s) >= 2:
        return _unquote(s)
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        parts = _split_inline(inner, s)
        if parts[-1].strip() == "":
            parts = parts[:-1]  # one trailing comma is valid YAML: [gmail,]
        items = []
        for p in parts:
            if p.strip() == "":
                raise InputError(f"empty item in inline list {s[:40]!r}")
            item = _scalar(p)
            if item is None:
                raise InputError(f"null item in inline list {s[:40]!r}")
            items.append(item)
        return items
    if s.startswith("{") or s.startswith("|") or s.startswith(">") or s.startswith("&"):
        raise InputError(f"unsupported YAML construct: {s[:20]!r}")
    low = s.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


# YAML double-quote escapes we accept; anything else is a bad_input error, never dropped.
_SIMPLE_ESCAPES = {"\\": "\\", '"': '"', "/": "/", "n": "\n", "t": "\t", "r": "\r", "0": "\0"}
_HEX_ESCAPES = {"x": 2, "u": 4, "U": 8}


def _unquote(s: str) -> str:
    """YAML quoting rules: in '...', '' is a literal quote; in "...", backslash escapes."""
    body = s[1:-1]
    if s[0] == "'":
        if re.search(r"(?<!')'(?!')", body.replace("''", "")):
            raise InputError(f"unescaped quote in {s[:40]!r}")
        return body.replace("''", "'")
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\":
            if i + 1 >= len(body):
                raise InputError(f"dangling backslash in {s[:40]!r}")
            nxt = body[i + 1]
            if nxt in _SIMPLE_ESCAPES:
                out.append(_SIMPLE_ESCAPES[nxt])
                i += 2
                continue
            width = _HEX_ESCAPES.get(nxt)
            digits = body[i + 2:i + 2 + width] if width else ""
            if not width or len(digits) != width or not re.fullmatch(r"[0-9A-Fa-f]+", digits):
                raise InputError(f"unsupported escape \\{nxt} in {s[:40]!r}")
            try:
                out.append(chr(int(digits, 16)))
            except ValueError as exc:
                raise InputError(f"invalid code point \\{nxt}{digits} in {s[:40]!r}") from exc
            i += 2 + width
            continue
        if ch == '"':
            raise InputError(f"unescaped quote in {s[:40]!r}")
        out.append(ch)
        i += 1
    return "".join(out)


def _split_inline(inner: str, whole: str) -> list[str]:
    """Split an inline list on commas outside quotes: ["STOP, AI", x] -> 2 items.

    A quote opens only at the start of an item (`[HUMANO, don't reply]` is 2 plain items).
    Inside '...', '' is an escaped quote; inside "...", backslash escapes the next char."""
    parts, buf, quote, closed, i = [], [], None, False, 0
    while i < len(inner):
        ch = inner[i]
        if quote == "'":
            buf.append(ch)
            if ch == "'":
                if i + 1 < len(inner) and inner[i + 1] == "'":
                    buf.append("'")
                    i += 1
                else:
                    quote, closed = None, True
        elif quote == '"':
            buf.append(ch)
            if ch == "\\" and i + 1 < len(inner):
                buf.append(inner[i + 1])
                i += 1
            elif ch == '"':
                quote, closed = None, True
        elif ch == ",":
            parts.append("".join(buf))
            buf, closed = [], False
        elif closed and not ch.isspace():
            raise InputError(f"text after a closing quote in inline list {whole[:40]!r}")
        elif ch in "\"'" and not "".join(buf).strip():
            quote = ch
            buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    if quote:
        raise InputError(f"unterminated quote in inline list {whole[:40]!r}")
    parts.append("".join(buf))
    return parts


def _strip_comment(line: str) -> str:
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out).rstrip()


def parse_yaml_subset(text: str):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise InputError(f"config line {n}: tabs are not allowed for indentation")
        line = _strip_comment(raw)
        if line.strip() in ("", "---"):
            continue
        lines.append((n, len(line) - len(line.lstrip(" ")), line.strip()))

    def block(i: int, indent: int):
        if i >= len(lines):
            return None, i
        if lines[i][2].startswith("- "):
            items = []
            while i < len(lines) and lines[i][1] == indent and lines[i][2].startswith("- "):
                items.append(_scalar(lines[i][2][2:]))
                i += 1
            return items, i
        obj = {}
        while i < len(lines) and lines[i][1] == indent:
            n, _, content = lines[i]
            m = re.fullmatch(r"([A-Za-z0-9_.\-]+|\"[^\"]+\"):(?:\s+(.*))?", content)
            if not m:
                raise InputError(f"config line {n}: expected 'key: value', got {content[:40]!r}")
            key = m.group(1).strip('"')
            rest = m.group(2)
            i += 1
            if rest is None or rest == "":
                if i < len(lines) and lines[i][1] > indent:
                    obj[key], i = block(i, lines[i][1])
                else:
                    obj[key] = None
            else:
                obj[key] = _scalar(rest)
        if i < len(lines) and lines[i][1] > indent:
            raise InputError(f"config line {lines[i][0]}: unexpected indentation")
        return obj, i

    if not lines:
        return {}
    data, i = block(0, lines[0][1])
    if i != len(lines):
        raise InputError(f"config line {lines[i][0]}: could not parse")
    if not isinstance(data, dict):
        raise InputError("config root must be a mapping")
    return data


# --------------------------------------------------------------------------------------
def _read_text(path: str, what: str) -> str:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {what} {path}: {exc.__class__.__name__}") from exc


def load_config(path: str | None):
    if not path or not os.path.exists(path):
        return None
    return parse_yaml_subset(_read_text(path, "config"))


def load_optout(path: str | None, contact_id: str | None) -> bool | None:
    """Return True/False for the contact (last record wins), or None when unverifiable.

    `setup` creates an empty opt-out file, so a missing path, a missing file or a missing
    contact id means the opt-out cannot be checked, never "nobody opted out".
    """
    if not path or not contact_id or not os.path.exists(path):
        return None
    disabled = False
    for n, raw in enumerate(_read_text(path, "optout").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise InputError(f"optout line {n}: invalid JSON ({exc.msg})") from exc
        if isinstance(rec, dict) and rec.get("contact_id") == contact_id:
            flag = rec.get("ai_disabled", True)
            if not isinstance(flag, bool):
                raise InputError(f"optout line {n}: ai_disabled must be true or false")
            disabled = flag
    return disabled


def _get(cfg, *keys, default=None):
    cur = cfg
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def _get_bool(cfg, *keys, default: bool = False) -> bool:
    """A real YAML boolean or the default; a quoted "false" or any other type is an error."""
    val = _get(cfg, *keys, default=None)
    if val is None:
        return default
    if not isinstance(val, bool):
        raise InputError(f"config {'.'.join(keys)} must be true or false (unquoted), "
                         f"got {val!r}")
    return val


def _get_list(cfg, *keys, allowed) -> list:
    """A list of known ids (or empty); a string or an unknown id is an error."""
    val = _get(cfg, *keys, default=None)
    if val is None:
        return []
    if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
        raise InputError(f"config {'.'.join(keys)} must be a list of ids, got {val!r}")
    bad = [v for v in val if v not in allowed]
    if bad:
        raise InputError(f"config {'.'.join(keys)} has unknown id(s) {bad}")
    return val


def _get_str_list(cfg, *keys) -> list[str]:
    val = _get(cfg, *keys, default=None)
    if val is None:
        return []
    if not isinstance(val, list) or not all(isinstance(v, str) and v.strip() for v in val):
        raise InputError(f"config {'.'.join(keys)} must be a list of non-empty strings")
    return val


def _fold(text: str) -> str:
    """Lowercase and drop accents, so 'sem robo' and 'SEM ROBÔ' compare equal."""
    nfkd = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _phrase(words: list[str]) -> str:
    return r"\s+".join(re.escape(w) for w in words)


_COURTESY_RE = "(?:" + "|".join(_phrase(_fold(c).split()) for c in _COURTESY) + ")"


OWN_TEXT_KEYS = ("first_message", "footer", "when_asked")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def own_disclosure_fragments(cfg) -> list[list[str]]:
    """Folded, whitespace-collapsed pieces of our own disclosure texts, split at `{owner_name}`.

    Used only on ambiguous history (an unprefixed forward or Outlook block), where our earlier
    message appears without a `>` prefix. Collapsing whitespace lets a copy wrapped at 72
    characters still match."""
    texts = _get(cfg, "disclosure_text", default=None)
    if not isinstance(texts, dict):
        return []
    out = []
    for key in OWN_TEXT_KEYS:
        per_lang = texts.get(key)
        for t in (per_lang.values() if isinstance(per_lang, dict) else [per_lang]):
            if isinstance(t, str):
                pieces = [_squash(p) for p in _fold(t).split("{owner_name}")]
                pieces = [p for p in pieces if len(p) >= 8]
                if pieces:
                    out.append(pieces)
    return out


def _without_own_text(text: str, own: list[list[str]]) -> str:
    """Blank out our own disclosure text, keeping whatever else is around it."""
    for pieces in own:
        if all(p in text for p in pieces):
            for p in pieces:
                text = text.replace(p, " ")
    return text


def split_inbound(text: str) -> tuple[list[str], str | None]:
    """Split an inbound message into (new lines, ambiguous history or None).

    1. Cut at the first reply/forward header (`redact._is_cut`: "On ... wrote:",
       "Em ... escreveu:" incl. 2-3 line wraps, forward markers, "-----Original Message-----",
       Outlook From/Sent blocks). `new` = lines above it, minus `>` lines.
    2. The history is cut into SEGMENTS, one per header (each header starts a segment and
       runs until the next header). Header lines always go to the ambiguous string, never
       dropped and never recorded.
    3. A segment WITH `>` lines: its non-`>`, non-header lines are the contact's new text
       (bottom-posted or interleaved between quotes) and join `new`. In an Outlook
       From/Sent segment, the body ABOVE the first `>` line is the earlier sender's
       unprefixed text (an unrecognized nested attribution may sit between it and the
       quotes), so it stays ambiguous; only lines from the first `>` onward can be new.
    4. A segment WITHOUT `>` lines (unprefixed forward or Outlook block) is ambiguous.
    5. Everything after a forward marker ("---------- Forwarded message", "Mensagem
       encaminhada") is someone else's conversation, `>` lines or not, so it all stays
       ambiguous: a forwarded "HUMANO" never records an opt-out for the forwarder.
    The ambiguous text is returned as one whitespace-collapsed string for a loose-only scan."""
    lines = text.splitlines()
    n = len(lines)
    cut = next((i for i in range(n) if is_reply_header(lines, i)), n)
    new = [ln for ln in lines[:cut] if not ln.lstrip().startswith(">")]
    ambiguous: list[str] = []
    i = cut
    while i < n:
        if FORWARD_ONLY.match(lines[i]):
            # Drop quote markers so a wrapped copy of our own disclosure still matches its
            # fragments; a real forwarded trigger is still seen by the loose scan.
            ambiguous += [_QUOTE_PREFIX.sub("", ln) for ln in lines[i:]]
            break
        span = header_span(lines, i)
        ambiguous += lines[i:i + span]
        j = i + span
        while j < n and not header_span(lines, j):
            j += 1
        body = lines[i + span:j]
        first_gt = next((k for k, ln in enumerate(body) if ln.lstrip().startswith(">")), None)
        if first_gt is None:
            ambiguous += body
        else:
            lead = first_gt if OUTLOOK_FROM.match(lines[i]) else 0
            ambiguous += body[:lead]
            new.append("")  # segment boundary: never join text across segments
            new += [ln for ln in body[lead:] if not ln.lstrip().startswith(">")]
        i = j
    hist = _squash(" ".join(ambiguous))
    return new, (hist or None)


def optout_trigger_in(text: str, triggers: list[str],
                      own: list[list[str]] | None = None) -> tuple[str | None, str | None]:
    """Return (standalone, possible) opt-out triggers in the inbound message.

    On the NEW text (see `split_inbound`):
    - standalone: the trigger stands alone on a line, optionally wrapped in punctuation and
      courtesy words ("HUMANO", "HUMANO, por favor", "stop ia por favor"). Records the opt-out.
    - possible: the trigger appears as a whole word inside prose ("quero falar com um humano",
      also "Human Resources", and a contact quoting our disclosure inline). Caps at draft
      only. Our own disclosure is NOT blanked here: if the contact pasted it, the owner looks.
    On AMBIGUOUS history (unprefixed forward/Outlook block): our own disclosure fragments are
    blanked, then a loose match gives `possible` only, never a recorded opt-out, because the
    text may be someone else's."""
    new, hist = split_inbound(text)
    new_folded = [_fold(ln) for ln in new]
    # Plain-text clients wrap lines, so "Please STOP\nAI" must still be seen by the loose scan.
    # Join only consecutive non-blank lines (one paragraph); a blank line or a segment
    # boundary ends the join, so unrelated paragraphs never form a trigger.
    paragraphs = [_squash(p) for p in re.split(r"\n\s*\n", "\n".join(new_folded)) if p.strip()]
    hist_folded = _without_own_text(_fold(hist), own or []) if hist else ""
    possible = None
    for trig in triggers:
        words = _fold(trig).split()
        if not words:
            continue
        standalone = re.compile(
            rf"^\W*(?:{_COURTESY_RE}\W+)*{_phrase(words)}(?:\W+{_COURTESY_RE})*\W*$"
        )
        if any(standalone.match(ln) for ln in new_folded):
            return trig, None
        if possible is None:
            loose = re.compile(rf"(?<!\w){_phrase(words)}(?!\w)")
            if any(loose.search(p) for p in paragraphs) or loose.search(hist_folded):
                possible = trig
    return None, possible


def mode_min(a: str, b: str) -> str:
    return a if MODES.index(a) <= MODES.index(b) else b


def level_for(category: str, jurisdiction: str, flags: dict) -> tuple[str, str]:
    juris = [jurisdiction] if jurisdiction in JURISDICTIONS else STRICTEST_FALLBACK
    best = None
    for j in juris:
        lvl = MATRIX[category][j]
        if j == "BR" and flags.get("br_pl2338_enacted") and category in PROFESSIONAL_CATEGORIES \
                and lvl == RP:
            lvl = RL
        if j == "US-CA" and flags.get("ca_ab410_enacted") and lvl != BLK:
            lvl = RL
        if best is None or LEVELS.index(lvl) > LEVELS.index(best):
            best = lvl
    return best, ",".join(juris)


def decide(args) -> dict:
    if args.category not in CATEGORIES:
        raise InputError(f"unknown category {args.category!r}; expected one of {CATEGORIES}")
    if args.channel not in CHANNELS:
        raise InputError(f"unknown channel {args.channel!r}; expected one of {sorted(CHANNELS)}")
    if args.mode not in MODES[1:]:
        raise InputError(f"unknown mode {args.mode!r}; expected draft|assisted_send|autonomous")
    topics = [t.strip() for t in (args.topics or "").split(",") if t.strip()]
    bad = [t for t in topics if t not in TOPICS]
    if bad:
        raise InputError(f"unknown topic(s) {bad}; expected any of {TOPICS}")
    jurisdiction = (args.jurisdiction or "unknown").strip()
    if jurisdiction not in JURISDICTIONS + ["OTHER", "unknown"]:
        raise InputError(f"unknown jurisdiction {jurisdiction!r}; expected BR|EU|US-CA|US-UT|"
                         "OTHER|unknown")

    cfg = load_config(args.config)
    opted_out = load_optout(args.optout, args.contact_id)
    flags = {k: _get_bool(cfg, "flags", k) for k in ("br_pl2338_enacted", "ca_ab410_enacted")}
    disclosure_on = _get_bool(cfg, "defaults", "disclosure")
    kill_on = _get_bool(cfg, "defaults", "kill_switch")
    auto_cats = _get_list(cfg, "modes", "autonomous_categories", allowed=CATEGORIES)
    auto_chans = _get_list(cfg, "modes", "autonomous_channels", allowed=CHANNELS)
    approved_sources = _get_list(cfg, "style", "approved_sources", allowed=CHANNELS)
    consent_style = _get_bool(cfg, "consent", "style_learning")
    extra = _get_str_list(cfg, "opt_out", "triggers")
    triggers = DEFAULT_OPTOUT_TRIGGERS + [t for t in extra if t not in DEFAULT_OPTOUT_TRIGGERS]
    inbound = _read_text(args.inbound_file, "inbound") if args.inbound_file else None
    blocks, reasons = [], []
    channel = CHANNELS[args.channel]
    ceiling = "autonomous"

    def cap(to: str, block_id: str | None, why: str):
        nonlocal ceiling
        if MODES.index(to) < MODES.index(ceiling):
            ceiling = to
        if block_id:
            blocks.append(block_id)
        reasons.append(why)

    # Style learning is a separate question from replying.
    if args.purpose == "style_source":
        src = channel["style_source"]
        if not consent_style:
            cap("blocked", "consent_missing", "the owner has not consented to style learning "
                "(config consent.style_learning must be true)")
        if src == "blocked":
            cap("blocked", f"style_source_blocked:{args.channel}",
                f"{args.channel} may not feed style learning (platform terms or not the owner's"
                " own text)")
        elif src in STYLE_SOURCES_NEEDING_APPROVAL and args.channel not in approved_sources:
            cap("blocked", f"style_source_needs_approval:{args.channel}",
                f"{args.channel} style source is {src}: record the export or org approval in "
                "config style.approved_sources first")
        else:
            reasons.append(f"style source allowed as {src}; owner outgoing messages only, "
                           "quotes stripped, PII redacted before persisting")
        allowed = "learn" if ceiling != "blocked" else "blocked"
        return {
            "policy_version": POLICY_VERSION, "purpose": "style_source",
            "channel": args.channel, "style_source": src, "allowed_mode": allowed,
            "disclosure_level": "n/a", "text_keys": [], "blocks": blocks, "reasons": reasons,
            "truthful_when_asked": True, "_requested_ok": allowed == "learn",
        }

    # 1. Owner config: missing config means draft-only.
    if cfg is None:
        cap("draft", None, "no owner config found: safe default is draft-only")
    else:
        max_mode = _get(cfg, "modes", "max", default="draft")
        if max_mode not in MODES[1:]:
            raise InputError(f"config modes.max {max_mode!r} invalid")
        cap(max_mode, None, f"owner config modes.max={max_mode}")
        if kill_on:
            cap("draft", "kill_switch", "kill switch is on: drafts only")
        if args.category not in auto_cats:
            cap("assisted_send", None, f"autonomous not opted in for category {args.category}")
        if args.channel not in auto_chans:
            cap("assisted_send", None, f"autonomous not opted in for channel {args.channel}")

    # 2. Platform terms.
    if MODES.index(channel["ceiling"]) < MODES.index("autonomous"):
        capped = MODES.index(args.mode) > MODES.index(channel["ceiling"])
        block_id = f"channel_ceiling:{args.channel}" if capped else None
        why = (f"{args.channel} is a personal account: the owner sends it"
               if args.channel in PERSONAL_ACCOUNT_CHANNELS
               else f"{args.channel} allows at most {channel['ceiling']}")
        cap(channel["ceiling"], block_id, why)
    allowed_chans = AUTONOMOUS_CHANNELS_BY_CATEGORY.get(args.category, set())
    if args.channel not in allowed_chans:
        block_id = (f"category_channel:{args.category}:{args.channel}"
                    if args.mode == "autonomous" else None)
        cap("assisted_send", block_id,
            f"{args.category} may go autonomous only on {sorted(allowed_chans) or 'no channel'}")
    if os.environ.get("OWNER_STYLE_DRAFTER_KILL") == "1":
        cap("draft", "kill_switch", "kill switch env is on: drafts only")

    # 3. Opt-out: fails closed when it cannot be checked.
    if opted_out is None and args.mode != "draft":
        cap("draft", "optout_unverifiable", "opt-out not checkable: pass --contact-id and an "
            "existing --optout file (setup creates an empty one)")
    if opted_out:
        cap("draft", "opt_out", "contact opted out of AI replies; owner must re-enable")
    if inbound is None and args.mode != "draft":
        cap("draft", "inbound_unverifiable", "inbound opt-out not checkable: pass "
            "--inbound-file with the new message text (an empty file means no trigger)")
    hit, maybe = (optout_trigger_in(inbound, triggers, own_disclosure_fragments(cfg))
                  if inbound else (None, None))
    if hit:
        cap("draft", "optout_trigger_in_thread", f"latest inbound message contains opt-out "
            f"trigger {hit!r}: record the opt-out and reply with the acknowledgment as a draft")
    elif maybe:
        cap("draft", "optout_possible", f"inbound prose mentions {maybe!r}: may be a request "
            "for a person; draft only and let the owner decide (no opt-out recorded)")

    # 4. Category hard limits.
    if args.category in DRAFT_ONLY_CATEGORIES:
        cap("draft", f"category_draft_only:{args.category}",
            f"{args.category} is always draft (group or first contact)")

    # 5. Sensitive topics and commitments: never autonomous.
    for t in topics:
        if t in SENSITIVE_TOPICS:
            cap("assisted_send", f"sensitive_topic:{t}",
                f"sensitive topic {t}: never autonomous, and never learned from")
        else:
            cap("assisted_send", f"commitment_requires_hitl:{t}",
                f"{t}: commitments need the owner's explicit approval")

    # 6. Disclosure level for an autonomous send.
    level, juris_used = level_for(args.category, jurisdiction, flags)
    if jurisdiction not in JURISDICTIONS:
        reasons.append(f"jurisdiction {jurisdiction}: using strictest of {juris_used}")
    if any(t in SENSITIVE_TOPICS for t in topics):
        level = BLK
    if args.category == "partner-spouse" and not disclosure_on:
        level = BLK
        reasons.append("partner-spouse autonomous needs disclosure on")
    if level == BLK:
        cap("assisted_send", None, "autonomous disclosure level is blocked")
    elif LEVELS.index(level) >= LEVELS.index(RP) and not disclosure_on:
        cap("assisted_send", "disclosure_off", f"autonomous needs disclosure ({level}) but "
            "config defaults.disclosure is off")

    allowed = mode_min(args.mode, ceiling)
    if allowed == "autonomous":
        disclosure_level = level
    else:
        disclosure_level = BLK if (args.mode == "autonomous" and level == BLK) else OPT
    text_keys: list[str] = []
    if allowed == "autonomous" and (disclosure_on or level in (RP, RL)):
        text_keys = ["first_message", "footer"]
        if args.category in AUTONOMOUS_NOTICE_CATEGORIES:
            text_keys.append("commitment_notice")
    if args.category in COMMITMENT_NOTICE_CATEGORIES and \
            any(t in COMMITMENT_TOPICS for t in topics) and "commitment_notice" not in text_keys:
        text_keys.append("commitment_notice")
    if hit:
        text_keys.append("optout_ack")
    if allowed != args.mode:
        reasons.append(f"requested {args.mode}, allowed {allowed}")
    return {
        "policy_version": POLICY_VERSION, "purpose": "reply", "category": args.category,
        "channel": args.channel, "jurisdiction": jurisdiction, "requested_mode": args.mode,
        "allowed_mode": allowed, "disclosure_level": disclosure_level, "text_keys": text_keys,
        # Use only when the contact asks whether they are talking to the owner or an AI.
        "conditional_text_keys": ["when_asked"],
        "blocks": blocks, "reasons": reasons, "truthful_when_asked": True,
        "record_optout": bool(hit), "_requested_ok": allowed == args.mode,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--category", required=True)
    p.add_argument("--channel", required=True)
    p.add_argument("--jurisdiction", default="unknown")
    p.add_argument("--mode", default="draft")
    p.add_argument("--topics", default="")
    p.add_argument("--contact-id", dest="contact_id")
    p.add_argument("--config")
    p.add_argument("--optout")
    p.add_argument("--inbound-file", dest="inbound_file",
                   help="file holding the latest inbound message ('>'-quoted lines are "
                        "skipped when checking for opt-out triggers)")
    p.add_argument("--purpose", choices=["reply", "style_source"], default="reply")
    try:
        args = p.parse_args(argv)
    except SystemExit as exc:
        if exc.code not in (0, None):
            sys.stderr.write(json.dumps({"error": "bad_arguments",
                                         "message": "invalid or missing CLI arguments"}) + "\n")
            return 1
        return 0
    try:
        out = decide(args)
    except InputError as exc:
        sys.stderr.write(json.dumps({"error": "bad_input", "message": str(exc)}) + "\n")
        return 1
    ok = out.pop("_requested_ok")
    sys.stdout.write(json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
