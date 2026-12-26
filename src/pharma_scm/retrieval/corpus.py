import re

from .register import corpus_files

H1 = re.compile(r"^# (SOP-\d+) (.+)$")
H2 = re.compile(r"^## (SOP-\d+-\d+) (.+)$")


def parse_text(text):
    doc_id = doc_title = None
    secs, cur = [], None
    for line in text.splitlines():
        if m := H1.match(line):
            doc_id, doc_title = m.groups()
        elif m := H2.match(line):
            cur = {"section_id": m.group(1), "doc_id": doc_id, "doc_title": doc_title,
                   "title": m.group(2), "lines": []}
            secs.append(cur)
        elif cur is not None and not line.startswith(">"):
            cur["lines"].append(line)
    for s in secs:
        s["body"] = " ".join(x.strip() for x in s.pop("lines") if x.strip())
    return secs


def load_corpus():
    out = []
    for path in corpus_files():
        out.extend(parse_text(path.read_text(encoding="utf-8")))
    return out


def section_text(sec):
    return f"{sec['title']} {sec['body']}"


def grams(text):
    t = re.sub(r"\s+", "", text.lower())
    return [t[i:i + 2] for i in range(len(t) - 1)]


def overlap(query, sec):
    q = grams(query)
    if not q:
        return 0.0
    s = set(grams(section_text(sec)))
    return sum(1 for g in q if g in s) / len(q)
