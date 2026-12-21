from iceroot_assistant.monitor import changes


def base_state() -> dict:
    return {
        "name": "example",
        "rank": 60,
        "cutoff": False,
        "voters": 10,
        "weight_raw": "100000000000000000000",
        "weight": "100",
        "status": "active",
        "lag": 0,
        "attestation": 10,
    }


def test_top_53_alert() -> None:
    old = base_state()
    new = {**old, "rank": 50, "cutoff": True}
    messages = changes("en", old, new)
    assert any("entered Top-53" in item for item in messages)


def test_stale_attestation_alert() -> None:
    old = base_state()
    new = {**old, "lag": 2}
    messages = changes("en", old, new)
    assert any("2 rounds behind" in item for item in messages)


def test_small_noise_is_silent() -> None:
    old = base_state()
    new = {
        **old,
        "rank": 59,
        "voters": 11,
        "weight_raw": "105000000000000000000",
        "weight": "105",
    }
    assert changes("en", old, new) == []
