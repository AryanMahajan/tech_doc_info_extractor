"""Recognition of errors, exceptions, warnings and diagnostic messages.

Error text is highly irregular (colons, quotes, file paths, dotted module names), so
these extractors work on the raw segment text with linguistically-motivated regular
expressions rather than on spaCy tokens:

* quoted diagnostic messages (``"RuntimeError: CUDA out of memory"``);
* unquoted ``SomeError: message`` statements, trimmed at the clause that explains them;
* bare exception class names, including dotted paths (``paylink.errors.RateLimitError``);
* HTTP 4xx/5xx status rows from reference tables;
* known runtime failure states (``CrashLoopBackOff``, ``OOMKilled``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_EXC_NAME = r"(?:[a-z_][\w]*\.)*[A-Z]\w*?(?:Error|Exception|Warning|Fault)"
_EXC_DOTTED = r"[a-z_]\w*(?:\.\w+)*\.(?:errors|exceptions|exc)\.[A-Z]\w+"
EXC_RE = re.compile(rf"\b(?:{_EXC_DOTTED}|{_EXC_NAME})\b")

QUOTED_RE = re.compile(r'"([^"]{6,300})"')
# "ImportError: libGL.so.1: cannot open shared object file" / "Warning: DeprecationWarning: ..."
STATEMENT_RE = re.compile(rf"(?:^|(?<=\s)|(?<=^\W))(?:(?:Warning|Error|Fatal)\s*:\s*)?({_EXC_NAME}|{_EXC_DOTTED}|Error)\s*:\s+(.+)")
_STATEMENT_STOP = re.compile(
    r"\s+(?:occurs|appears|is raised|indicates|means|when|if|while|because)\b|\s+-\s+|\.\s+[A-Z]|\.$|$"
)
HTTP_ROW_RE = re.compile(r"^([45]\d\d)\s*\|\s*(.+)$")
LOG_LINE_RE = re.compile(r"^(?:(WARN(?:ING)?|ERROR|FATAL|CRITICAL|SEVERE)\b:?|([WEF])\s+[\w/.-]+\.(?:cc|cpp|py|java|go|c|h):)")
FAILURE_STATES = ("CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "OOMKilled", "Segmentation fault",
                  "Kernel panic", "core dumped", "Stack overflow")
_ERROR_WORDS = re.compile(
    r"\b(error|exception|failed|failure|fatal|cannot|can't|could not|couldn't|unable|denied|refused|"
    r"not found|no module|out of memory|timed? ?out|invalid|unexpected|traceback|warn(?:ing)?|deprecated|abort(?:ed)?)\b",
    re.I,
)


@dataclass
class ErrorMention:
    error_type: str        # exception class, HTTP code, log level, or "message"
    message: str | None
    severity: str          # error | warning
    text: str              # normalised full error string used for de-duplication
    segment: int

    def to_dict(self) -> dict:
        return {
            "type": self.error_type,
            "message": self.message,
            "severity": self.severity,
            "text": self.text,
            "segment": self.segment,
        }


def _severity(*parts: str | None) -> str:
    joined = " ".join(p for p in parts if p)
    if re.search(r"Warning\b|\bWARN|^W\s|deprecat", joined):
        return "warning"
    return "error"


def _clean(msg: str) -> str:
    msg = msg.strip().strip(' .,;:"')
    # Drop a dangling single quote but keep balanced ones: "No module named 'psycopg2'".
    if msg.count("'") % 2 == 1 and msg.startswith("'"):
        msg = msg[1:]
    return msg


def _from_quoted(text: str, seg: int) -> list[ErrorMention]:
    out = []
    for m in QUOTED_RE.finditer(text):
        quoted = m.group(1).strip()
        log = LOG_LINE_RE.match(quoted)
        head = re.match(rf"({_EXC_NAME}|{_EXC_DOTTED}|Error)\s*:\s*(.*)", quoted)
        if head:
            etype, msg = head.group(1), _clean(head.group(2)) or None
        elif log:
            etype, msg = (log.group(1) or {"W": "WARNING", "E": "ERROR", "F": "FATAL"}[log.group(2)]).upper(), quoted
            etype = "WARNING" if etype.startswith("WARN") else etype
        elif _ERROR_WORDS.search(quoted):
            etype, msg = "message", quoted
        else:
            continue
        out.append(ErrorMention(etype, msg, _severity(etype, quoted), _clean(quoted), seg))
    return out


def _from_statements(text: str, seg: int) -> list[ErrorMention]:
    unquoted = QUOTED_RE.sub(lambda m: " " * len(m.group(0)), text)
    m = STATEMENT_RE.search(unquoted)
    if not m:
        return []
    etype = m.group(1)
    rest = text[m.start(2):]
    msg = rest[: _STATEMENT_STOP.search(rest).start()]
    # Keep balanced parentheses: "(reading 'map')".
    if msg.count("(") > msg.count(")"):
        close = rest.find(")", len(msg))
        msg = rest[: close + 1] if close != -1 else msg
    msg = _clean(msg)
    full = f"{etype}: {msg}" if msg else etype
    return [ErrorMention(etype, msg or None, _severity(etype, text[: m.start(1)]), full, seg)]


def _from_names(text: str, seg: int) -> list[ErrorMention]:
    return [ErrorMention(m.group(0), None, _severity(m.group(0)), m.group(0), seg) for m in EXC_RE.finditer(text)]


def _from_states(text: str, seg: int) -> list[ErrorMention]:
    return [ErrorMention(s, None, "error", s, seg) for s in FAILURE_STATES if s in text]


def extract_errors(text: str, kind: str, seg: int) -> list[ErrorMention]:
    if kind == "table_row":
        m = HTTP_ROW_RE.match(text)
        if m:
            code, msg = m.group(1), _clean(m.group(2))
            return [ErrorMention(f"HTTP {code}", msg, "error", f"HTTP {code}: {msg}", seg)]
        return []
    found = _from_quoted(text, seg) + _from_statements(text, seg) + _from_names(text, seg) + _from_states(text, seg)
    return dedupe_errors(found)


def dedupe_errors(errors: list[ErrorMention]) -> list[ErrorMention]:
    """Drop mentions whose text is contained in a longer mention from the same segment set."""
    errors = sorted(errors, key=lambda e: len(e.text), reverse=True)
    kept: list[ErrorMention] = []
    for e in errors:
        key = e.text.lower()
        if any(key == k.text.lower() or (key in k.text.lower() and e.segment == k.segment) for k in kept):
            continue
        kept.append(e)
    return sorted(kept, key=lambda e: e.segment)
