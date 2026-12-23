"""Read-only seat boundary and 24-hour vote trend helpers.

Fail closed when the validator directory does not contain a verifiable 53rd rank.
All vote amounts are exact decimal base units (10**18 = 1 tROOT).
"""
from decimal import Decimal, InvalidOperation

SEATS = 53
BASE = Decimal(10) ** 18
DAY = 86400
HISTORY_LIMIT = 24 * 7 * 6  # at most 7 days of 10-minute snapshots


def _weight(raw):
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        x = Decimal(str(raw))
        if not x.is_finite() or x < 0 or x != x.to_integral_value():
            return None
        return int(x)
    except (ValueError, InvalidOperation, TypeError):
        return None


def _rank(value):
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
        return number if number >= 1 and str(value) == str(number) else None
    except (TypeError, ValueError):
        return None


def cutoff_from_directory(response):
    """Require an actual global rank-53 row; no guessing from active roster.

    Do NOT infer cutoff from /round/validators, because a seat persists until
    an election changes the roster, independently of today's vote ranking.
    """
    if not isinstance(response, dict) or not isinstance(response.get("validators"), list):
        return None
    ranked = {}
    for item in response["validators"]:
        if not isinstance(item, dict):
            continue
        ranking = item.get("ranking")
        if not isinstance(ranking, dict):
            continue
        rank = _rank(ranking.get("rank"))
        amount = _weight(ranking.get("vote_weight"))
        if rank is not None and amount is not None:
            if rank in ranked and ranked[rank] != amount:
                return None  # inconsistent snapshot
            ranked[rank] = amount
    # 53rd rank must exist and the directory must be a continuous ranking.
    if not all(n in ranked for n in range(1, SEATS + 1)):
        return None
    return ranked[SEATS]


def summary(rank, own_base, boundary_base, history, now):
    """Return display-only facts. Trend is unknown until 24h of real samples."""
    rank = _rank(rank)
    own = _weight(own_base)
    cutoff = _weight(boundary_base)
    if rank is None or own is None or cutoff is None:
        return None
    delta = own - cutoff
    trend = None
    if isinstance(history, list):
        candidates = [entry for entry in history
                      if isinstance(entry, dict)
                      and isinstance(entry.get("ts"), (int, float))
                      and entry["ts"] <= now - DAY
                      and entry["ts"] >= now - DAY - 3600
                      and _weight(entry.get("own")) is not None]
        if candidates:
            nearest = max(candidates, key=lambda x: x["ts"])
            trend = own - _weight(nearest["own"])
    return {"rank": rank, "own": own, "cutoff": cutoff, "margin": delta,
            "trend_24h": trend}


def keep_history(history, own_base, now):
    """Replace latest bucket, bound state size, tolerate malformed old state."""
    own = _weight(own_base)
    if own is None:
        return history if isinstance(history, list) else []
    values = [x for x in history if isinstance(x, dict)
              and isinstance(x.get("ts"), (int, float))
              and x["ts"] >= now - 7 * DAY and x["ts"] <= now
              and _weight(x.get("own")) is not None] if isinstance(history, list) else []
    bucket = int(now // 600)
    values = [x for x in values if int(x["ts"] // 600) != bucket]
    values.append({"ts": now, "own": own})
    return sorted(values, key=lambda x: x["ts"])[-HISTORY_LIMIT:]


def as_troot(amount):
    if amount is None:
        return "unknown"
    value = Decimal(amount) / BASE
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def message(data):
    if data is None:
        return ("🛡️ Seat Guard\n"
                "Vote margin to rank 53: unavailable (complete ranking snapshot not verified).\n"
                "No estimate is made from the active-seat roster.")
    m = data["margin"]
    sign = "+" if m > 0 else ""
    trend = data["trend_24h"]
    trend_text = ("not enough history (24h required)" if trend is None
                  else ("+" if trend > 0 else "") + as_troot(trend) + " tROOT")
    label = ("Vote cushion above rank 53" if m >= 0
             else "Vote deficit against rank 53")
    return (f"🛡️ Seat Guard\n"
            f"Vote rank: {data['rank']}\n"
            f"Own vote weight: {as_troot(data['own'])} tROOT\n"
            f"Rank 53 vote weight: {as_troot(data['cutoff'])} tROOT\n"
            f"{label}: {sign}{as_troot(m)} tROOT\n"
            f"Own votes, last 24h: {trend_text}\n"
            "A vote rank does not guarantee a current seat; elections replace at most one seat at a time.")
