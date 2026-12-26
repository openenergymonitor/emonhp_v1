"""Minimal s-expression parser/serializer for KiCad files."""
import re

def tokenize(text):
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in ' \t\r\n':
            i += 1
        elif c == '(' or c == ')':
            tokens.append(c); i += 1
        elif c == '"':
            j = i + 1
            buf = ['"']
            while j < n:
                if text[j] == '\\':
                    buf.append(text[j:j+2]); j += 2
                elif text[j] == '"':
                    buf.append('"'); j += 1; break
                else:
                    buf.append(text[j]); j += 1
            tokens.append(('STR', ''.join(buf))); i = j
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n()"':
                j += 1
            tokens.append(('ATOM', text[i:j])); i = j
    return tokens

def parse(text):
    tokens = tokenize(text)
    pos = 0
    def parse_list():
        nonlocal pos
        assert tokens[pos] == '(', f"expected ( at {pos}: {tokens[pos]}"
        pos += 1
        items = []
        while tokens[pos] != ')':
            if tokens[pos] == '(':
                items.append(parse_list())
            else:
                items.append(tokens[pos])
                pos += 1
        pos += 1
        return items
    roots = []
    while pos < len(tokens):
        roots.append(parse_list())
    return roots

def head(node):
    return node[0][1] if isinstance(node[0], tuple) else node[0]

def serialize(node, indent=0, out=None):
    """Serialize with KiCad-like formatting: head atom on same line as ( , children indented."""
    if out is None:
        out = []
    pad = '\t' * indent
    if not isinstance(node, list):
        kind, val = node
        out.append(val if kind == 'STR' else val)
        return out
    # node is a list
    if all(not isinstance(x, list) for x in node):
        # flat list: (a b c)
        parts = []
        for x in node:
            if isinstance(x, tuple):
                parts.append(x[1])
            else:
                parts.append(x)
        out.append('(' + ' '.join(parts) + ')')
        return out
    # nested: first element is head
    first = node[0]
    first_str = first[1] if isinstance(first, tuple) else first
    rest = node[1:]
    # decide inline vs multiline: if all rest are flat atoms, inline
    if all(not isinstance(x, list) for x in rest):
        parts = [first_str]
        for x in rest:
            parts.append(x[1] if isinstance(x, tuple) else x)
        out.append(pad + '(' + ' '.join(parts) + ')')
        return out
    out.append(pad + '(' + first_str)
    for x in rest:
        if isinstance(x, list):
            serialize(x, indent + 1, out)
        else:
            out.append(pad + '\t' + (x[1] if isinstance(x, tuple) else x))
    out.append(pad + ')')
    return out

def _head(x):
    if isinstance(x, list) and x:
        h = x[0]
        return h[1] if isinstance(h, tuple) else h
    return None

def find_all(node, name):
    """Yield all sublists whose head atom equals name."""
    if isinstance(node, list):
        if _head(node) == name:
            yield node
        for x in node:
            yield from find_all(x, name)

def get(node, name):
    """First direct child sublist with head name."""
    for x in node:
        if isinstance(x, list) and _head(x) == name:
            return x
    return None

def atom(node, idx=1):
    x = node[idx]
    v = x[1] if isinstance(x, tuple) else x
    if isinstance(x, tuple) and x[0] == 'STR' and len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        v = v[1:-1]
    return v
