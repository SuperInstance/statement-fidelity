"""Declaration-level parsing: manifest, scope-balance stats, helpers.

The parser is intentionally *resolution-free*: it finds top-level declarations
by their column-0 keyword line and records the short name, line range, logical
file, and body hashes. It does NOT compute fully-qualified names (see the
README for why that is a typed refusal, INCONCLUSIVE).
"""

import hashlib
import re
from bisect import bisect_right
from dataclasses import dataclass

from .lexer import BRACKETS, CLOSERS, strip_comments_and_strings

IDENT = r"[^\W\d][\w']*"

_MODIFIER = r"(?:noncomputable\s+|unsafe\s+|partial\s+|private\s+|protected\s+|scoped\s+|local\s+)*"
_KW = r"(def|theorem|lemma|structure|class|inductive|abbrev|axiom|opaque|instance)"

KW_RE = re.compile(r"^" + _MODIFIER + _KW + r"\b")


def strip_attr_prefix(line):
    """Strip leading @[...] attribute groups (balanced, nested ']' safe)."""
    s = line
    while s.startswith("@"):
        depth = 0
        found = False
        for j, ch in enumerate(s):
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    s = s[j + 1:].lstrip()
                    found = True
                    break
        if not found:
            break
    return s


def scan_depth0(text):
    """Yield (pos, kind) for depth-0 ':' / ':=' / 'where' tokens.

    Only tokens outside any bracket nesting are reported; this separates a body
    ':=' from a default argument "(x : Nat := 0)" and a body 'where' from one
    inside a type.
    """
    i = 0
    n = len(text)
    stack = []
    while i < n:
        c = text[i]
        if c in BRACKETS:
            stack.append(BRACKETS[c])
            i += 1
            continue
        if c in CLOSERS:
            if stack:
                stack.pop()
            i += 1
            continue
        if not stack:
            if c == ":" and i + 1 < n and text[i + 1] == "=":
                yield (i, ":=")
                i += 2
                continue
            if c == ":":
                yield (i, ":")
                i += 1
                continue
            if c == "w" and text.startswith("where", i):
                prev_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
                j = i + 5
                next_ok = j >= n or not (text[j].isalnum() or text[j] == "_")
                if prev_ok and next_ok:
                    yield (i, "where")
                    i += 5
                    continue
        i += 1


def split_signature(decl_san):
    """Return (sig_start, body_marker, body_len) offsets into decl_san.

    sig_start is the char after the type ascription colon (or None if there is
    no type ascription). body_marker is the start of the body introducer
    ('where' preferred, else ':='), body_len its length.
    """
    colons = []
    assigns = []
    wheres = []
    for pos, kind in scan_depth0(decl_san):
        if kind == ":":
            colons.append(pos)
        elif kind == ":=":
            assigns.append(pos)
        elif kind == "where":
            wheres.append(pos)
    if wheres:
        body_marker = wheres[0]
        body_len = 5
    elif assigns:
        # The declaration's own ":=" is the FIRST depth-0 assignment; a later
        # one may belong to the body (e.g. "have step : P := h").
        body_marker = assigns[0]
        body_len = 2
    else:
        body_marker = len(decl_san)
        body_len = 0
    sig_colon = None
    for p in colons:
        if p < body_marker:
            sig_colon = p
            break
    sig_start = sig_colon + 1 if sig_colon is not None else None
    return sig_start, body_marker, body_len


@dataclass
class Decl:
    kind: str
    keyword: str
    name: str
    start: int
    end: int
    logical_file: int
    start_char: int
    end_char: int
    sig_char: int
    body_char: int
    type_end_char: int
    span_sha256: str
    body_sha256: str
    type_san: str
    body_san: str


class Document:
    def __init__(self, raw_text):
        self.raw_text = raw_text
        self.sanitized = strip_comments_and_strings(raw_text)
        self.raw_lines = raw_text.split("\n")
        self.san_lines = self.sanitized.split("\n")
        if self.raw_lines and self.raw_lines[-1] == "":
            self.raw_lines.pop()
        if self.san_lines and self.san_lines[-1] == "":
            self.san_lines.pop()
        self.total_lines = len(self.raw_lines)
        self._offsets = self._line_offsets()
        self.command_lines = self._command_lines()
        self.new_file_lines = [ln for ln in self.command_lines
                               if self._stripped(ln).startswith("new_file")]
        self.decls = self._parse_decls()
        self.decl_by_start = {d.start: d for d in self.decls}

    def _line_offsets(self):
        offs = [0]
        pos = 0
        for ln in self.raw_lines:
            pos += len(ln) + 1
            offs.append(pos)
        return offs

    def _stripped(self, line_no):
        return self.san_lines[line_no - 1].strip()

    def _command_lines(self):
        out = []
        for i, line in enumerate(self.san_lines, 1):
            if line and not line[0].isspace():
                out.append(i)
        return out

    def char_offset(self, line_no):
        return self._offsets[line_no - 1]

    def char_line(self, pos):
        return bisect_right(self._offsets, pos)

    def _parse_decls(self):
        decls = []
        n = len(self.command_lines)
        for idx, ln in enumerate(self.command_lines):
            stripped = self._stripped(ln)
            s = strip_attr_prefix(stripped)
            m = KW_RE.match(s)
            if not m:
                continue
            kw = m.group(1)
            keyword = s[:m.end()].strip()
            rest = s[m.end():]
            name = self._extract_name(kw, rest)
            end = self.command_lines[idx + 1] - 1 if idx + 1 < n else self.total_lines
            start_char = self._offsets[ln - 1]
            end_char = self._offsets[end] if end < self.total_lines else len(self.raw_text)
            if end_char < start_char:
                end_char = start_char
            span = self.raw_text[start_char:end_char]
            san_span = self.sanitized[start_char:end_char]
            sig_start, body_marker, body_len = split_signature(san_span)
            sig_char = start_char + sig_start if sig_start is not None else -1
            body_char = start_char + body_marker + body_len
            type_san = san_span[sig_start:body_marker].strip() if sig_start is not None else ""
            body_san = san_span[body_marker + body_len:]
            body_raw = span[body_marker + body_len:]
            span_sha = hashlib.sha256(span.encode("utf-8")).hexdigest()
            body_sha = hashlib.sha256(body_raw.encode("utf-8")).hexdigest()
            logical_file = bisect_right(self.new_file_lines, ln)
            decls.append(Decl(
                kind=kw,
                keyword=keyword,
                name=name or "<anonymous>",
                start=ln,
                end=end,
                logical_file=logical_file,
                start_char=start_char,
                end_char=end_char,
                sig_char=sig_char,
                body_char=body_char,
                type_end_char=start_char + body_marker,
                span_sha256=span_sha,
                body_sha256=body_sha,
                type_san=type_san,
                body_san=body_san,
            ))
        return decls

    @staticmethod
    def _extract_name(kw, rest):
        rest = rest.lstrip()
        if kw == "instance":
            if not rest or rest[0] in ":([":
                return None
        m = re.match(IDENT, rest)
        return m.group(0) if m else None


def find_namespace_declarations(doc, ns):
    """Return Decls lexically inside 'namespace <ns>' blocks (nesting aware)."""
    out = []
    for i, line in enumerate(doc.san_lines, 1):
        if not (line and not line[0].isspace()):
            continue
        st = line.strip()
        if st == "namespace " + ns:
            depth = 1
            for j in range(i + 1, doc.total_lines + 1):
                line2 = doc.san_lines[j - 1]
                if not (line2 and not line2[0].isspace()):
                    continue
                st2 = line2.strip()
                if st2.startswith("namespace ") or st2.startswith("section"):
                    depth += 1
                elif st2 == "end" or st2.startswith("end "):
                    depth -= 1
                    if depth == 0:
                        break
                else:
                    s2 = strip_attr_prefix(st2)
                    if KW_RE.match(s2):
                        d = doc.decl_by_start.get(j)
                        if d is not None:
                            out.append(d)
    return out
