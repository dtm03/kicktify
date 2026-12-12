from __future__ import annotations


def _parse_score(text: str) -> tuple[int, int]:
    left, right = text.strip().split(":")
    return int(left), int(right)


def _outcome(home: int, away: int) -> str:
    if home > away:
        return "H"
    if away > home:
        return "A"
    return "D"


def exact_hit(pick: str, actual: str) -> bool:
    return pick == actual


def tendency_hit(pick: str, actual: str) -> bool:
    return _outcome(*_parse_score(pick)) == _outcome(*_parse_score(actual))


def margin_hit(pick: str, actual: str) -> bool:
    pick_home, pick_away = _parse_score(pick)
    actual_home, actual_away = _parse_score(actual)
    return pick_home - pick_away == actual_home - actual_away


def kicktipp_points(pick: str, actual: str) -> int:
    if exact_hit(pick, actual):
        return 4
    if margin_hit(pick, actual):
        return 3
    if tendency_hit(pick, actual):
        return 2
    return 0


def rate_summary(flags: list[dict]) -> dict:
    total = len(flags)
    divisor = max(total, 1)
    exact = sum(f["exact"] for f in flags)
    tendency = sum(f["tendency"] for f in flags)
    margin = sum(f["margin"] for f in flags)
    points = sum(f["kicktipp_points"] for f in flags)
    return {
        "total": total,
        "exact": exact,
        "tendency": tendency,
        "margin": margin,
        "exact_pct": round(100.0 * exact / divisor, 1),
        "tendency_pct": round(100.0 * tendency / divisor, 1),
        "margin_pct": round(100.0 * margin / divisor, 1),
        "kicktipp_points": points,
        "kicktipp_points_max": total * 4,
        "kicktipp_points_avg": round(points / divisor, 2),
    }
