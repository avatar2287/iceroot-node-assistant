from iceroot_assistant.probe import (
    Finding,
    _memory_available_percent,
    messages,
    parse_doctor_report,
)


def test_memory_available_percent() -> None:
    assert _memory_available_percent("MemTotal: 1000 kB\nMemAvailable: 125 kB\n") == 12


def test_doctor_parser_keeps_warn_and_fail_only() -> None:
    report = {
        "format": "heartwood-doctor-report/2",
        "findings": [
            {"id": "clock.sync", "status": "pass", "advice": "ok"},
            {"id": "forger.link", "status": "fail", "advice": "relay unavailable"},
            {"id": "disk.space", "status": "warn", "advice": "almost full"},
        ],
    }
    findings = parse_doctor_report(report)
    assert set(findings) == {"doctor.forger.link", "doctor.disk.space"}
    assert findings["doctor.forger.link"].severity == "FAIL"


def test_probe_messages_are_change_only() -> None:
    finding = Finding("WARN", "disk is 90% used")
    first = messages("relay", "en", {}, {"host.disk": finding})
    assert len(first) == 1
    old = {
        "findings": {"host.disk": {"severity": "WARN", "message": "disk is 90% used"}}
    }
    assert messages("relay", "en", old, {"host.disk": finding}) == []
    assert (
        messages("relay", "en", old, {"host.disk": Finding("WARN", "disk is 89% used")})
        == []
    )
    assert "recovered" in messages("relay", "en", old, {})[0]


def test_probe_redacts_address() -> None:
    report = {
        "checks": [
            {
                "id": "example",
                "status": "FAIL",
                "message": "validator tice1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq failed",
            }
        ]
    }
    assert "tice1" not in parse_doctor_report(report)["doctor.example"].message
