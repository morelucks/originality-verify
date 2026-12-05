"""AI-writing heuristics: sentence-length uniformity, lexical diversity,
and density of stock LLM phrases. Advisory signal, not proof."""
import statistics

from . import segmentation as seg

STOCK_PHRASES = [
    "it is important to note", "it is worth noting", "plays a crucial role",
    "plays a vital role", "in today's world", "in the modern world",
    "delve into", "a testament to", "navigate the complexities", "foster",
    "leverage", "robust", "seamlessly", "underscores", "serves as a",
    "it is essential to", "furthermore", "moreover", "in conclusion",
    "significantly", "holistic approach", "ever-evolving", "cutting-edge",
    "myriad of", "plethora", "paves the way", "sheds light on",
]


def sentence_length_stats(text: str) -> dict:
    lens = [len(seg.tokens(s)) for s in seg.sentences(text)]
    if len(lens) < 3:
        return {"n": len(lens), "mean": 0.0, "stdev": 0.0}
    return {"n": len(lens), "mean": round(statistics.mean(lens), 2),
            "stdev": round(statistics.stdev(lens), 2)}


def burstiness(text: str) -> float:
    """0 = perfectly uniform (machine-like), 1 = highly varied (human-like)."""
    lens = [len(seg.tokens(s)) for s in seg.sentences(text)]
    if len(lens) < 3:
        return 0.5
    mean = statistics.mean(lens) or 1
    return min(1.0, statistics.stdev(lens) / mean)


def stock_phrase_hits(text: str) -> list[str]:
    low = " " + text.lower().replace("\n", " ") + " "
    return [p for p in STOCK_PHRASES if p in low]


def type_token_ratio(text: str) -> float:
    toks = [t for s in seg.sentences(text) for t in seg.tokens(s)]
    if not toks:
        return 0.0
    return len(set(toks)) / len(toks)


def ai_writing_score(text: str) -> dict:
    """Composite 0-100 likelihood that the text is machine-generated."""
    sents = seg.sentences(text)
    n = len(sents)
    if n < 3:
        return {"ai_score": 0.0, "signals": ["too short to assess"],
                "burstiness": None, "stock_phrase_density": 0.0, "ttr": None}

    words = sum(len(seg.tokens(s)) for s in sents) or 1
    hits = stock_phrase_hits(text)
    density = len(hits) / (words / 100.0)  # hits per 100 words
    b = burstiness(text)
    ttr = type_token_ratio(text)

    # Score components:
    #  low burstiness (uniform rhythm) and stock-phrase density drive the score up;
    #  low lexical diversity also nudges it up.
    score = 0.0
    score += max(0.0, (0.45 - b)) * 100      # uniformity: up to 45
    score += min(35.0, density * 8.0)        # stock phrases: up to 35
    if ttr:
        score += max(0.0, (0.55 - ttr)) * 100  # low diversity: up to ~55, capped
    score = max(0.0, min(100.0, score))

    signals = []
    stats = sentence_length_stats(text)
    if stats["stdev"] < 6:
        signals.append(f"unusually uniform sentence length (stdev {stats['stdev']})")
    if density > 0.5:
        signals.append(f"high stock-phrase density ({len(hits)} hits: {', '.join(hits[:5])})")
    if ttr and ttr < 0.45:
        signals.append(f"low lexical diversity (TTR {ttr:.2f})")
    if not signals:
        signals.append("no strong machine-generation signals")

    return {
        "ai_score": round(score, 1),
        "signals": signals,
        "burstiness": round(b, 3),
        "stock_phrase_density": round(density, 3),
        "ttr": round(ttr, 3) if ttr else None,
        "sentence_length_stats": stats,
    }
