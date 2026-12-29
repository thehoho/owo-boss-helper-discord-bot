"""Shared grammar for Discord AutoMod and the OwO response readers."""
from functools import lru_cache
import re

from .owo_prefix import MAX_OWO_PREFIX_LENGTH, normalize_owo_prefix


SAFE = {"i": "inspection", "t": "tickets", "ticket": "tickets", "tickets": "tickets"}
possible_boss_command = re.compile(rf"^\s*\S{{1,{MAX_OWO_PREFIX_LENGTH}}}\s*boss", re.I).match


def _head(prefix):
    prefix = normalize_owo_prefix(prefix)
    if not prefix:
        raise ValueError("Invalid display prefix")
    literal = "".join("\\" + c if c in ".$?+*" else c for c in prefix)
    return rf"(?is)^\s*(?:owo|{literal})\s*boss"


def _unknown_token():
    """Emit one alternative per trie node for the first divergence from SAFE."""
    nodes = sorted({word[:n] for word in SAFE for n in range(len(word) + 1)})
    alternatives = []
    for node in nodes:
        children = "".join(sorted({word[len(node)] for word in SAFE
                                   if word.startswith(node) and len(word) > len(node)}))
        if node in SAFE or not node:
            # A safe word followed by whitespace/end stays safe, even with extra args.
            mismatch = rf"[^{children}\s]" if children else r"\S"
        else:
            # A partial word such as "tic" is unknown even if the token ends here.
            mismatch = rf"(?:[^{children}]|$)"
        alternatives.append(node + mismatch)
    return "|".join(alternatives)


_UNKNOWN = _unknown_token()


@lru_cache(maxsize=256)
def display_pattern(prefix):
    # Only whitespace introduces an arbitrary argument. Don't match "bossy".
    pattern = _head(prefix) + rf"(?:\s*|\s+(?:{_UNKNOWN}).*)$"
    if len(pattern) > 260:
        raise ValueError("Boss pattern exceeds Discord's per-pattern limit")
    return pattern


# Python treats four extra controls as spaces and dotted/dotless I as ASCII
# under re.I. Rust does neither. Treat them as non-command characters.
_NON_COMMAND = str.maketrans(dict.fromkeys("\x1c\x1d\x1e\x1fİı", "\0"))


def boss_command_kind(content, prefix):
    """Classify delivered commands; never authorize deletion from human text."""
    text = content.translate(_NON_COMMAND)
    if re.fullmatch(display_pattern(prefix), text):
        return "status"
    match = re.match(_head(prefix) + r"\s*(\S+)", text)
    if match:
        return SAFE.get(match[1].casefold())
    return None
