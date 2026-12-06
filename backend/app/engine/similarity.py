"""Similarity detection: verbatim (shingle overlap) + paraphrase (TF-cosine) matching
of submission sentences against a reference corpus."""
from dataclasses import dataclass, field

from ..config import VERBATIM_SHINGLE_OVERLAP, PARAPHRASE_COSINE, PARAPHRASE_CONTAINMENT
from . import segmentation as seg


@dataclass
class Match:
    sentence: str
    match_type: str            # verbatim | paraphrase
    overlap: float
    source_title: str
    source_sentence: str
    matched_words: int


@dataclass
class DocProfile:
    title: str
    sents: list = field(default_factory=list)
    shingle_sets: list = field(default_factory=list)
    content_sets: list = field(default_factory=list)
    tf_vecs: list = field(default_factory=list)


def profile_for(title: str, text: str) -> DocProfile:
    p = DocProfile(title=title)
    for s in seg.sentences(text):
        p.sents.append(s)
        toks = seg.tokens(s)
        p.shingle_sets.append(seg.shingles(toks))
        content = seg.content_tokens(s)
        p.content_sets.append(set(content))
        p.tf_vecs.append(seg.tf_vector(content))
    return p


def best_match(sentence: str, corpus: list[DocProfile]) -> Match | None:
    toks = seg.tokens(sentence)
    content = seg.content_tokens(sentence)
    s_sh = seg.shingles(toks)
    s_set = set(content)
    s_tf = seg.tf_vector(content)

    best: Match | None = None
    for doc in corpus:
        for i, src_sent in enumerate(doc.sents):
            overlap = seg.jaccard(s_sh, doc.shingle_sets[i])
            cos = seg.cosine(s_tf, doc.tf_vecs[i])
            # containment: how much of the source sentence's meaningful vocabulary
            # appears in this sentence, regardless of order or added words
            src_set = doc.content_sets[i]
            contain = (len(s_set & src_set) / len(src_set)) if src_set else 0.0
            if overlap >= VERBATIM_SHINGLE_OVERLAP:
                m = Match(sentence, "verbatim", round(overlap, 3),
                          doc.title, src_sent, len(toks))
                if best is None or m.overlap > best.overlap:
                    best = m
            elif contain >= PARAPHRASE_CONTAINMENT or cos >= PARAPHRASE_COSINE:
                strength = max(contain, cos)
                m = Match(sentence, "paraphrase", round(strength, 3),
                          doc.title, src_sent, len(toks))
                if best is None or (best.match_type == "paraphrase" and m.overlap > best.overlap):
                    best = m
    return best


def analyze(submission_text: str, corpus_texts: list[tuple[str, str]]) -> dict:
    """corpus_texts: list of (title, text). Returns full similarity report."""
    corpus = [profile_for(t, txt) for t, txt in corpus_texts]
    total_words = 0
    matched_words = 0
    verbatim_words = 0
    paraphrase_words = 0
    matches: list[dict] = []
    unmatched: list[str] = []

    for sentence in seg.sentences(submission_text):
        wc = len(seg.tokens(sentence))
        total_words += wc
        m = best_match(sentence, corpus)
        if m:
            matched_words += m.matched_words
            if m.match_type == "verbatim":
                verbatim_words += m.matched_words
            else:
                paraphrase_words += m.matched_words
            matches.append({
                "sentence": m.sentence,
                "match_type": m.match_type,
                "overlap": m.overlap,
                "source_title": m.source_title,
                "source_sentence": m.source_sentence,
                "matched_words": m.matched_words,
            })
        else:
            unmatched.append(sentence)

    pct = lambda n: round(100.0 * n / total_words, 1) if total_words else 0.0
    return {
        "total_words": total_words,
        "matched_words": matched_words,
        "similarity_score": pct(matched_words),
        "verbatim_score": pct(verbatim_words),
        "paraphrase_score": pct(paraphrase_words),
        "matches": matches,
        "unmatched_sentences": len(unmatched),
    }
