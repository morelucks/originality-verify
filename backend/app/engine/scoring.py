"""Combined scoring and banding."""
from ..config import SIMILARITY_THRESHOLD, AMBER_MARGIN, AI_THRESHOLD


def band_for(score: float, threshold: float = SIMILARITY_THRESHOLD) -> str:
    if score <= threshold:
        return "GREEN"
    if score <= threshold + AMBER_MARGIN:
        return "AMBER"
    return "RED"


def overall_band(similarity: float, ai_score: float | None,
                 ai_threshold: float | None = AI_THRESHOLD,
                 sim_threshold: float = SIMILARITY_THRESHOLD) -> tuple[str, dict]:
    sim_band = band_for(similarity, sim_threshold)
    explanation = {
        "similarity_score": similarity,
        "similarity_band": sim_band,
        "similarity_threshold": sim_threshold,
        "ai_advisory": ai_threshold is None,
    }
    if ai_threshold is None:
        return sim_band, explanation
    ai_band = band_for(ai_score or 0.0, ai_threshold)
    explanation["ai_score"] = ai_score
    explanation["ai_band"] = ai_band
    explanation["ai_threshold"] = ai_threshold
    order = {"GREEN": 0, "AMBER": 1, "RED": 2}
    return max((sim_band, ai_band), key=lambda b: order[b]), explanation
