"""Sentence segmentation, tokenization, shingles, and vector utilities."""
import math
import re
from collections import Counter

from ..config import SHINGLE_SIZE

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n{2,}")
TOKEN = re.compile(r"[a-z0-9']+")

STOPWORDS = frozenset("""
a an the and or but if then else of in on at to for with by from as is are was were be been being
this that these those it its their his her our your my we they he she you i not no so such can
could will would may might shall should must do does did have has had about into over under between
""".split())


def sentences(text: str) -> list[str]:
    parts = [p.strip() for p in SENT_SPLIT.split(text) if p and p.strip()]
    return [p for p in parts if len(TOKEN.findall(p)) >= 4]  # skip headings/debris


def tokens(sentence: str) -> list[str]:
    return TOKEN.findall(sentence.lower())


def content_tokens(sentence: str) -> list[str]:
    return [t for t in tokens(sentence) if t not in STOPWORDS and len(t) > 2]


def shingles(tokens_: list[str], k: int = SHINGLE_SIZE) -> set[tuple]:
    return {tuple(tokens_[i:i + k]) for i in range(len(tokens_) - k + 1)}


def tf_vector(tokens_: list[str]) -> Counter:
    return Counter(tokens_)


def cosine(c1: Counter, c2: Counter) -> float:
    if not c1 or not c2:
        return 0.0
    common = set(c1) & set(c2)
    num = sum(c1[t] * c2[t] for t in common)
    den = math.sqrt(sum(v * v for v in c1.values())) * math.sqrt(sum(v * v for v in c2.values()))
    return num / den if den else 0.0


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
