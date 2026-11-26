"""DASS-21 scoring. Scores are the item sum x 2 (comparable to the full DASS-42)."""

ITEMS = {
    "depression": (3, 5, 10, 13, 16, 17, 21),
    "anxiety": (2, 4, 7, 9, 15, 19, 20),
    "stress": (1, 6, 8, 11, 12, 14, 18),
}

BANDS = ["normal", "mild", "moderate", "severe", "extremely_severe"]
BANDS_3 = ["normal", "mild", "moderate_or_above"]  # labels after COLLAPSE_3

# Upper bound (inclusive) of each band except the last (Lovibond & Lovibond, 1995)
CUTOFFS = {
    "depression": (9, 13, 20, 27),
    "anxiety": (7, 9, 14, 19),
    "stress": (14, 18, 25, 33),
}

# Optional collapse for small samples: 0 = normal, 1 = mild, 2 = moderate or above
COLLAPSE_3 = {0: 0, 1: 1, 2: 2, 3: 2, 4: 2}
COLLAPSE_2 = {0: 0, 1: 1, 2: 1, 3: 1, 4: 1}   # normal vs elevated (mild or above)


def score(responses: dict[int, int]) -> dict[str, int]:
    """responses: {item_number (1-21): rating (0-3)} -> {subscale: scaled score}."""
    if set(responses) != set(range(1, 22)):
        raise ValueError("Expected answers for items 1 to 21")
    if any(v not in (0, 1, 2, 3) for v in responses.values()):
        raise ValueError("Ratings must be 0, 1, 2 or 3")
    return {s: 2 * sum(responses[i] for i in items) for s, items in ITEMS.items()}


def band_index(subscale: str, scaled_score: int) -> int:
    for idx, upper in enumerate(CUTOFFS[subscale]):
        if scaled_score <= upper:
            return idx
    return len(BANDS) - 1


def bands(responses: dict[int, int], collapse3: bool = False) -> dict[str, int]:
    out = {s: band_index(s, v) for s, v in score(responses).items()}
    return {s: COLLAPSE_3[i] for s, i in out.items()} if collapse3 else out
