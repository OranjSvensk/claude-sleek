#!/usr/bin/env python3
"""Check that the theme's language-specific syntax rules use scope names VS Code really emits.

Usage (needs a copy of https://github.com/microsoft/vscode, the same one update_vscode_keys.py uses):
    python tools/check_scopes.py ../vscode

Why: a syntax rule only colors a token if its scope name is exactly what the language grammar
gives that token. A name that is wrong (renamed, misspelled, or remembered from another editor)
fails silently: nothing breaks, the token just gets the wrong color. This tool reads every grammar
that ships with VS Code and lists the theme rules that can never match anything.

Only rules whose scope ends in a language name (like .ruby, .go, .yaml) are checked, because
generic rules such as "keyword" or "string" are meant to match across languages.

Rules that are known to be harmless (kept for extension grammars, or for old names) go in
tools/scope_allowlist.txt, one selector per line, with a reason after a #.
Exits with status 1 if any other rule is dead. This is a manual check, not part of CI, because it
needs a VS Code checkout.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "tools" / "scope_allowlist.txt"
THEME = ROOT / "themes" / "claude-ember.json"  # all eight themes share the same scopes (check_keys.py)

# Languages that have no grammar built into VS Code: they come from extensions, so their rules
# cannot be checked here. Listed for information only.
EXTENSION_ONLY = ("toml", "scss", "less")


def grammar_scopes(vscode):
    """Every scope name used by the grammars that ship with VS Code, as lists of segments.
    A templated segment such as ${2:/downcase} becomes '*' (it can be anything)."""
    found = set()

    def walk(node):
        if isinstance(node, dict):
            for key in ("name", "contentName"):
                if isinstance(node.get(key), str):
                    for scope in node[key].split():
                        found.add(tuple("*" if "$" in seg else seg for seg in scope.split(".")))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    files = sorted((vscode / "extensions").glob("*/syntaxes/*.json"))
    if not files:
        sys.exit(f"{vscode} has no extensions/*/syntaxes folder; clone VS Code fully, not just src/")
    for path in files:
        walk(json.loads(path.read_text(encoding="utf-8")))
    return found


def language_names(vscode):
    """The language parts of every grammar's scopeName (source.ruby -> ruby, text.html.basic -> html, basic)."""
    names = set()
    for path in (vscode / "extensions").glob("*/package.json"):
        for grammar in json.loads(path.read_text(encoding="utf-8")).get("contributes", {}).get("grammars", []):
            names.update(grammar["scopeName"].split(".")[1:])
    return names


def theme_selectors():
    """Every distinct selector in the theme, as the text the theme uses (may have spaces)."""
    theme = json.loads(THEME.read_text(encoding="utf-8"))
    selectors = []
    for tok in theme["tokenColors"]:
        scopes = [tok["scope"]] if isinstance(tok["scope"], str) else tok["scope"]
        for scope in scopes:
            for sel in scope.split(","):
                sel = sel.strip()
                if sel and sel not in selectors:
                    selectors.append(sel)
    return selectors


def matches(selector_segments, scope):
    """VS Code matches a selector against the start of a scope, one dotted segment at a time."""
    n = len(selector_segments)
    return len(scope) >= n and all(s == "*" or s == p for p, s in zip(selector_segments, scope))


def load_allowlist():
    allowed = {}
    if ALLOWLIST.exists():
        for line in ALLOWLIST.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                selector, _, reason = line.partition("#")
                allowed[selector.strip()] = reason.strip()
    return allowed


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    vscode = Path(sys.argv[1])
    scopes = grammar_scopes(vscode)
    languages = language_names(vscode)
    allowed = load_allowlist()

    dead, unchecked, used_allow = [], [], set()
    for selector in theme_selectors():
        if " - " in selector:
            continue
        last = selector.split()[-1]
        segs = last.split(".")
        language = segs[-1]
        if language in EXTENSION_ONLY:
            unchecked.append(selector)
            continue
        if language not in languages:
            continue
        if any(matches(segs, s) for s in scopes):
            continue
        if selector in allowed:
            used_allow.add(selector)
            continue
        wanted = set(segs)
        nearest = sorted((s for s in scopes if s[-1] == language),
                         key=lambda s: -len(wanted & set(s)))[:3]
        dead.append((selector, [".".join(s) for s in nearest]))

    for selector, nearest in dead:
        print(f"FAIL {selector}\n       no VS Code grammar emits this. Nearest real scopes: {', '.join(nearest)}")
    for selector in sorted(set(allowed) - used_allow):
        print(f"warn {selector} is in scope_allowlist.txt but is no longer dead (or no longer in the theme); remove it")
    if unchecked:
        print(f"\nnot checkable (language comes from an extension): {len(unchecked)} rules, e.g. {unchecked[0]}")
    print(f"\n{len(scopes)} grammar scopes, {len(used_allow)} allowlisted rules, "
          + (f"{len(dead)} dead rule(s) found." if dead else "no dead rules."))
    sys.exit(1 if dead else 0)


if __name__ == "__main__":
    main()
