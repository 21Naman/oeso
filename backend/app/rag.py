"""Tiny dependency-free BM25 retriever over the markdown corpus (fast cold start on a free Render instance)."""
import math
import re
from collections import Counter

from .config import CORPUS_DIR

_TOKEN = re.compile(r"[^\s,.;:!?()\[\]\"'।|/\\\-—–•*#`>]+")


def tokenize(text):
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 1]


class Index:
    def __init__(self):
        self.chunks = []
        for p in sorted(CORPUS_DIR.glob("*.md")):
            title = p.stem.replace("_", " ").title()
            for i, part in enumerate(re.split(r"\n(?=## )", p.read_text(encoding="utf-8"))):
                part = part.strip()
                if len(part) < 40:
                    continue
                head = part.splitlines()[0].lstrip("# ").strip()
                self.chunks.append({"id": f"{p.stem}#{i}", "doc": title, "heading": head, "text": part,
                                    "tokens": tokenize(part)})
        self.df = Counter(t for c in self.chunks for t in set(c["tokens"]))
        self.avg = sum(len(c["tokens"]) for c in self.chunks) / max(1, len(self.chunks))

    def search(self, query, k=3):
        q = tokenize(query)
        n = len(self.chunks)
        scored = []
        for c in self.chunks:
            tf = Counter(c["tokens"])
            score = 0.0
            for t in q:
                # prefix match so Kannada/Hindi suffixes (ಎಣ್ಣೆಯನ್ನು) still hit their stem
                hits = tf.get(t, 0) or sum(v for tok, v in tf.items() if len(t) > 3 and (tok.startswith(t[:-1]) or t.startswith(tok[:-1])) and len(tok) > 3) * 0.6
                if not hits:
                    continue
                idf = math.log(1 + (n - self.df.get(t, 0) + 0.5) / (self.df.get(t, 0) + 0.5))
                score += idf * (hits * 2.2) / (hits + 1.2 * (0.25 + 0.75 * len(c["tokens"]) / self.avg))
            if score > 0:
                scored.append((score, c))
        scored.sort(key=lambda x: -x[0])
        return [{"id": c["id"], "doc": c["doc"], "heading": c["heading"], "text": c["text"], "score": round(s, 2)}
                for s, c in scored[:k]]


index = Index()
