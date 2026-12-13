# this_file: src/clitwy/agents/editor.py
"""Patch only one server, preserving surrounding settings and comments."""

import json
from itertools import pairwise

import jsonc_document as jsonc
import tomlkit


def _parse(text: str, comments: bool) -> jsonc.Node:
    if not comments:
        json.loads(text)
    else:
        # Keep offsets intact for clients that allow a final comma.
        tokens = (
            t
            for t in jsonc.tokenize(source=text)
            if t.kind not in (jsonc.TokenKind.COMMENT, jsonc.TokenKind.WHITESPACE)
        )
        masked = list(text)
        for previous, current in pairwise(tokens):
            if previous.text == "," and current.text in ("}", "]"):
                masked[previous.start] = " "
        text = "".join(masked)
    return jsonc.parse(source=text).root


def _patch(text: str, node: jsonc.Node, key: str, value: dict | None) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if key not in node.value:
        end = node.children[-1].end if node.children else node.start + 1
        prefix = "," if node.children else ""
        return text[:end] + prefix + json.dumps(key) + ":" + encoded + text[end:]
    index = list(node.value).index(key)
    child = node.children[index]
    if value is not None:
        return text[: child.start] + encoded + text[child.end :]
    # Drop one separator independently so intervening comments survive.
    if node.commas:
        comma = node.commas[min(index, len(node.commas) - 1)]
        text = text[: comma.start] + " " + text[comma.end :]
    else:
        for token in jsonc.tokenize(source=text[child.end : node.end]):
            if token.text == ",":
                offset = child.end + token.start
                text = text[:offset] + text[offset + 1 :]
                break
    return text[: node.keys[index].start] + text[child.end :]


class Document:
    def __init__(self, source: str, section: str):
        self.section = section
        self.text = source or "{}\n"
        self.root = None
        try:
            if section == "mcp_servers":
                self.data = tomlkit.parse(source)
            else:
                self.root = _parse(self.text, section in ("servers", "mcp"))
                self.data = self.root.value
            if not isinstance(self.data, dict) or not isinstance(self.data.get(section, {}), dict):
                raise TypeError
            self.entries = self.data.get(section, {})
        except (TypeError, ValueError, tomlkit.exceptions.TOMLKitError):
            raise ValueError(f"Cannot parse agent settings for {section}") from None

    def edit(self, name: str, entry: dict | None) -> str:
        if self.root is None:
            if self.section not in self.data:
                self.data[self.section] = {}
            if entry is None:
                del self.data[self.section][name]
            else:
                self.data[self.section][name] = entry
            return tomlkit.dumps(self.data)
        if self.section not in self.data:
            return _patch(self.text, self.root, self.section, {name: entry})
        section = self.root.children[list(self.data).index(self.section)]
        return _patch(self.text, section, name, entry)
