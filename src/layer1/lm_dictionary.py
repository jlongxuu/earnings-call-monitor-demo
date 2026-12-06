"""
Loughran-McDonald Financial Sentiment Dictionary

A curated subset of the Loughran-McDonald word lists commonly used in financial
text analysis. Contains positive, negative, uncertain, and litigious word categories.

Reference: Loughran & McDonald (2011), "When Is a Liability Not a Liability?"
"""
from __future__ import annotations

import re
from typing import Dict, List

# ---------------------------------------------------------------------------
# Word lists
# ---------------------------------------------------------------------------

NEGATIVE_WORDS = {
    # Decline / deterioration
    "loss", "losses", "decline", "declined", "declining", "deteriorate", "deteriorating",
    "deterioration", "adverse", "adversely", "downturn", "downturns", "impairment",
    "impairments", "restructuring", "shortfall", "shortfalls", "miss", "missed",
    "disappoint", "disappointed", "disappointing", "disappointment",
    # Headwinds / challenges
    "headwind", "headwinds", "challenge", "challenged", "challenges", "challenging",
    "concern", "concerned", "concerns", "risk", "risks", "threat", "threats",
    "slowdown", "contraction", "contracting", "pressure", "pressures", "pressured",
    "deficit", "deficits", "obstacle", "obstacles", "setback", "setbacks",
    # Financial distress
    "default", "defaults", "bankruptcy", "layoff", "layoffs", "closure", "closures",
    "writeoff", "writeoffs", "writedown", "writedowns", "depreciation",
    # Performance
    "unfavorable", "negative", "poor", "difficult", "difficulty", "difficulties",
    "uncertain", "uncertainty", "uncertainties", "volatility", "volatile",
    "disruption", "disruptions", "disrupted", "constraint", "constraints",
    "constrained", "limitation", "limitations", "limited", "damage", "damages",
    "damaged", "harm", "harmed", "harmful", "expose", "exposed", "exposure",
    "vulnerable", "vulnerability", "downgrade", "downgraded", "downgrades",
    "underperform", "underperforming", "underperformed", "below", "worse",
    "worsen", "worsened", "worsening", "fell", "dropped", "decreased",
    "reduced", "diminished", "eroded", "squeezed", "compressed", "impacted",
    "suffered", "struggling", "struggled", "warned", "cautioned", "caution",
    "weak", "weakness", "weakened", "weakening", "weaker", "softness", "soft",
    "sluggish", "subdued", "muted", "stagnant", "stagnation", "decelerate",
    "decelerating", "deceleration", "delay", "delayed", "delays", "friction",
    "inefficiency", "inefficiencies", "obsolete", "obsolescence", "write-off",
    "write-down", "unfavorably", "negatively", "disappointingly",
}

POSITIVE_WORDS = {
    # Growth
    "growth", "grew", "growing", "increase", "increased", "increasing", "improve",
    "improved", "improving", "improvement", "strong", "stronger", "strongest",
    "strength", "record", "exceed", "exceeded", "exceeding", "beat", "beats",
    # Momentum / opportunity
    "momentum", "opportunity", "opportunities", "innovation", "innovate", "innovative",
    "expand", "expanded", "expanding", "expansion", "gain", "gained", "gaining",
    "profit", "profitable", "profitability", "outperform", "outperforming",
    "outperformed", "robust", "resilient", "resilience", "accelerate", "accelerated",
    "accelerating", "acceleration",
    # Sentiment
    "favorable", "optimistic", "optimism", "confident", "confidence", "pleased",
    "excited", "proud", "enthusiasm", "enthusiastic",
    # Milestones
    "milestone", "milestones", "breakthrough", "transform", "transforming",
    "transformation", "efficiency", "efficient", "enhance", "enhanced", "enhancing",
    "upgrade", "upgraded", "upgrades", "diversify", "diversified", "diversification",
    "premium", "leading", "best", "outstanding", "exceptional", "remarkable",
    "impressive", "surpass", "surpassed", "thrive", "flourish", "solid", "healthy",
    "above", "higher", "upside", "raised", "positive", "successful", "success",
    "achieve", "achieved", "achieving", "achievement", "deliver", "delivered",
    "delivering", "leadership", "advantage", "advantages", "differentiation",
    "differentiated", "superior", "excellent", "strong", "bullish",
}

UNCERTAINTY_WORDS = {
    "may", "might", "could", "possibly", "possible", "approximately", "uncertain",
    "uncertainty", "unclear", "unpredictable", "contingent", "variable", "fluctuate",
    "fluctuating", "fluctuation", "tentative", "depend", "depends", "depending",
    "conditional", "potential", "potentially", "prospect", "prospects", "assume",
    "assumed", "assuming", "estimate", "estimated", "estimates", "preliminary",
    "volatile", "volatility", "indeterminate", "undetermined", "unresolved",
    "pending", "speculative", "speculation", "likely", "unlikely", "perhaps",
    "roughly", "around", "about", "anticipated", "anticipate", "expect",
    "expected", "expectations", "if", "whether",
}

LITIGIOUS_WORDS = {
    "litigation", "lawsuit", "lawsuits", "regulatory", "compliance", "investigation",
    "investigations", "subpoena", "settlement", "settlements", "enforcement",
    "violation", "violations", "penalty", "penalties", "fine", "fines",
    "sanction", "sanctions", "claim", "claims", "alleged", "allegation",
    "allegations", "defendant", "plaintiff", "court", "tribunal", "injunction",
    "injunctions", "arbitration", "antitrust", "indictment", "cease", "prohibit",
    "mandate", "statute", "decree", "injunctive", "legal", "dispute", "disputes",
}

# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> List[str]:
    """Lowercase and strip punctuation from each token."""
    tokens = re.findall(r"\b[a-zA-Z'-]+\b", text.lower())
    return [re.sub(r"[^a-z]", "", t) for t in tokens if re.sub(r"[^a-z]", "", t)]


def score_sentiment(text: str) -> Dict:
    """
    Score a text using Loughran-McDonald word lists.

    Returns:
        {
            "positive_count": int,
            "negative_count": int,
            "uncertainty_count": int,
            "litigious_count": int,
            "positive_words": List[str],
            "negative_words": List[str],
            "uncertainty_words": List[str],
            "litigious_words": List[str],
            "net_score": float,  # (positive - negative) / total_words, 0.0 if no matches
            "total_sentiment_words": int,
            "word_count": int,
        }
    """
    tokens = _tokenize(text)
    word_count = len(tokens)

    positive_words = [t for t in tokens if t in POSITIVE_WORDS]
    negative_words = [t for t in tokens if t in NEGATIVE_WORDS]
    uncertainty_words = [t for t in tokens if t in UNCERTAINTY_WORDS]
    litigious_words = [t for t in tokens if t in LITIGIOUS_WORDS]

    total_sentiment = len(positive_words) + len(negative_words)
    net_score = (
        (len(positive_words) - len(negative_words)) / word_count
        if word_count > 0
        else 0.0
    )

    return {
        "positive_count": len(positive_words),
        "negative_count": len(negative_words),
        "uncertainty_count": len(uncertainty_words),
        "litigious_count": len(litigious_words),
        "positive_words": positive_words,
        "negative_words": negative_words,
        "uncertainty_words": uncertainty_words,
        "litigious_words": litigious_words,
        "net_score": round(net_score, 4),
        "total_sentiment_words": total_sentiment,
        "word_count": word_count,
    }
