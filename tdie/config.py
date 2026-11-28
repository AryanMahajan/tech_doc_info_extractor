"""Recognition of configuration parameters, environment variables, commands and config files.

Works on raw segment text. Each finding is a :class:`ConfigItem` with a ``type`` of
``env_var``, ``parameter``, ``command`` or ``config_file`` and, where the document
states one, the associated ``value``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ENV_VAR_RE = re.compile(r"(?<![\w./:-])([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)(?![\w.])")
SNAKE_PARAM_RE = re.compile(r"(?<![\w./:-])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?![\w(])")
DOTTED_KEY_RE = re.compile(r"(?<![\w/:@-])([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){2,})(?=\s*=|\s+to\s)")
ASSIGN_RE = re.compile(r"\s*=\s*([^\s;]+)")
DEFAULT_VALUE_RE = re.compile(r"\s+(?:parameter\s+)?defaults to\s+([^\s,;]+(?:\s+(?:seconds|secs|ms|minutes|MB|GB|KB))?)")
SET_KEY_RE = re.compile(r"\b[Ss]et\s+(?:the\s+)?([A-Za-z_][\w.]*)\s+(?:parameter\s+|option\s+)?to\s+([^\s,;]+(?:\s+(?:seconds|secs|ms|minutes|MB|GB|KB))?)")
NAMED_PARAM_RE = re.compile(r"\b(?:the|The)\s+(?:parameter|option|setting|variable)\s+([A-Za-z_][\w.]*)")
HYPERPARAM_RE = re.compile(
    r"\b(learning rate|batch size|epochs|dropout|weight decay|warmup steps|seed)\s+(?:of\s+)?(\d[\w.\-]*)|(\d+)\s+(epochs)\b",
    re.I,
)
CONFIG_FILE_RE = re.compile(
    r"(?<![\w/])((?:[\w-]+/)*(?:\.env(?:\.[\w]+)?|[\w.-]+\.(?:ya?ml|toml|ini|cfg|conf|properties|env)|requirements\.txt|"
    r"package\.json|pyproject\.toml|setup\.cfg|Dockerfile|docker-compose\.ya?ml))(?![\w])"
)

_TOOLS = (
    r"sudo\s+\S+|pip3?|npm|npx|yarn|pnpm|python3?|docker(?:\s+compose)?|docker-compose|kubectl|helm|brew|"
    r"apt-get|apt|git|conda|mvn|gradle|cmake|curl|wget|terraform|export|go\s+(?:build|run|get|install|mod|test)|"
    r"make\s+(?:install|build|all|clean|test)|cargo|gem|composer"
)
COMMAND_RE = re.compile(rf"(?<![\w.-])(?:{_TOOLS})(?:\s+[^\s,;\"]+)+")
_CMD_STOP = {"to", "then", "and", "for", "with", "if", "on", "in", "the", "which", "when", "fails",
             "first", "before", "after", "again", "or", "from", "using"}
_VALUE_STOP = {"the", "a", "an", "your", "its", "their", "this", "that", "point", "true.", "false."}
_PARAM_BLOCKLIST = {"sk_test_xxx"}


@dataclass
class ConfigItem:
    config_type: str
    name: str
    value: str | None
    segment: int

    def to_dict(self) -> dict:
        return {"type": self.config_type, "name": self.name, "value": self.value, "segment": self.segment}


def _clean_value(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().rstrip(".,;:)").strip("'\"`")
    if not value or value.lower() in _VALUE_STOP:
        return None
    return value


def _value_after(text: str, end: int) -> str | None:
    """Value written right after a key: ``KEY=value`` or ``key defaults to value``."""
    rest = text[end:]
    m = ASSIGN_RE.match(rest) or DEFAULT_VALUE_RE.match(rest)
    return _clean_value(m.group(1)) if m else None


def _commands(text: str, kind: str) -> list[str]:
    if kind == "code":
        return [text.strip()]
    cmds = []
    for m in COMMAND_RE.finditer(text):
        words = m.group(0).split()
        # Skip the tool word(s) and cut at the first natural-language stop word.
        start = 2 if words[0] in {"sudo", "docker"} and len(words) > 1 and words[1] in {"compose", *words[1:2]} else 1
        cut = len(words)
        for i in range(start, len(words)):
            if words[i].lower() in _CMD_STOP or words[i][:1].isupper() and not words[i].isupper():
                cut = i
                break
        cmd = " ".join(words[:cut]).rstrip(".,;:")
        # A tool name followed by a number is a version mention ("npm 10"), not a command.
        if len(words) > 1 and re.match(r"^\d", words[1]):
            continue
        if len(cmd.split()) >= 2 or words[0] == "export":
            cmds.append(cmd)
    return cmds


def extract_configs(text: str, kind: str, seg: int) -> list[ConfigItem]:
    items: list[ConfigItem] = []
    seen: set[tuple[str, str]] = set()

    def add(ctype: str, name: str, value: str | None) -> None:
        key = (ctype, name)
        if key in seen:
            if value:
                for it in items:
                    if (it.config_type, it.name) == key and it.value is None:
                        it.value = value
            return
        seen.add(key)
        items.append(ConfigItem(ctype, name, value, seg))

    commands = _commands(text, kind)
    for cmd in commands:
        if not cmd.startswith("export "):
            add("command", cmd, None)

    # Strip URLs so their path components are not read as parameters.
    scan = re.sub(r"\b\w+://\S+", lambda m: " " * len(m.group(0)), text)

    for m in ENV_VAR_RE.finditer(scan):
        add("env_var", m.group(1), _value_after(text, m.end()))

    for m in DOTTED_KEY_RE.finditer(scan):
        add("parameter", m.group(1), _value_after(text, m.end()))

    for m in SET_KEY_RE.finditer(scan):
        name = m.group(1)
        if ENV_VAR_RE.fullmatch(name):
            continue
        add("parameter", name, _clean_value(m.group(2)))

    for m in NAMED_PARAM_RE.finditer(scan):
        name = m.group(1)
        if not ENV_VAR_RE.fullmatch(name):
            add("parameter", name, _value_after(text, m.end()))

    for m in SNAKE_PARAM_RE.finditer(scan):
        name = m.group(1)
        if name in _PARAM_BLOCKLIST or any(name in c for c in commands):
            continue
        add("parameter", name, _value_after(text, m.end()))

    for m in HYPERPARAM_RE.finditer(scan):
        if m.group(1):
            add("parameter", m.group(1).lower().replace(" ", "_"), _clean_value(m.group(2)))
        else:
            add("parameter", m.group(4).lower(), m.group(3))

    for m in CONFIG_FILE_RE.finditer(scan):
        name = m.group(1)
        if any(name in c for c in commands) and not name.startswith((".env", "requirements")):
            continue
        add("config_file", name, None)

    return items
