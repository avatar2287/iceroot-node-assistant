from iceroot_assistant.formatters import format_network, troot, validator_state


def test_troot_exact_base_units() -> None:
    assert troot("670742620594031034486") == "670.7426"


def test_validator_state() -> None:
    reply = {
        "validator": {
            "name": "example",
            "address": "tice1example",
            "status": "active",
            "ranking": {
                "rank": 8,
                "within_cutoff": True,
                "vote_weight": "1000000000000000000",
                "voters": 12,
            },
            "attestation": {"round": 100, "release": "v0.2.0-testnet.1"},
        }
    }
    state = validator_state(reply, 101)
    assert state["name"] == "example"
    assert state["cutoff"] is True
    assert state["lag"] == 1


def test_network_format() -> None:
    text = format_network(
        "en",
        {
            "current_block_identifier": {"index": 1000},
            "sync_status": {"target_index": 999, "synced": True},
            "metadata": {
                "protocol_version": 3,
                "release": "v0.2.0-testnet.1",
                "round": 20,
                "finalized_height": 990,
            },
        },
    )
    assert "Height: 1000" in text
    assert "Finality lag: 10 blocks" in text
