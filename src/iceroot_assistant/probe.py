from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from aiogram import Bot

from .config import ProbeSettings

log = logging.getLogger(__name__)
ADDRESS = re.compile(r"\b(?:tice1|ice1)[a-z0-9]{20,}\b", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    severity: str
    message: str


def _safe_text(value: object, limit: int = 300) -> str:
    text = " ".join(str(value or "").split())
    return ADDRESS.sub("<address>", text)[:limit]


def _memory_available_percent(meminfo: str) -> int | None:
    values: dict[str, int] = {}
    for line in meminfo.splitlines():
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        try:
            values[key] = int(raw.strip().split()[0])
        except (ValueError, IndexError):
            continue
    total, available = values.get("MemTotal"), values.get("MemAvailable")
    return round(available * 100 / total) if total and available is not None else None


def parse_doctor_report(payload: dict[str, Any]) -> dict[str, Finding]:
    """Accept Heartwood doctor report/2 and tolerate small field-name changes."""
    report = (
        payload.get("report") if isinstance(payload.get("report"), dict) else payload
    )
    checks = (
        report.get("findings") or report.get("checks") or report.get("results") or []
    )
    findings: dict[str, Finding] = {}
    if not isinstance(checks, list):
        return findings
    for item in checks:
        if not isinstance(item, dict):
            continue
        check_id = str(
            item.get("id") or item.get("check_id") or item.get("check") or "unknown"
        )
        status = str(item.get("status") or item.get("result") or "UNKNOWN").upper()
        if status not in {"WARN", "FAIL"}:
            continue
        message = (
            item.get("advice")
            or item.get("summary")
            or item.get("message")
            or item.get("detail")
            or check_id
        )
        findings[f"doctor.{check_id}"] = Finding(status, _safe_text(message))
    return findings


async def _command(*args: str, timeout: int = 90) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "LC_ALL": "C.UTF-8"},
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError:
        process.kill()
        await process.communicate()
        return 124, "", "timeout"
    return (
        process.returncode or 0,
        stdout.decode("utf-8", "replace"),
        stderr.decode("utf-8", "replace"),
    )


async def collect(settings: ProbeSettings) -> dict[str, Finding]:
    findings: dict[str, Finding] = {}

    try:
        usage = shutil.disk_usage(settings.probe_disk_path)
        used_percent = round(usage.used * 100 / usage.total)
        if used_percent >= settings.disk_fail_percent:
            findings["host.disk"] = Finding("FAIL", f"disk is {used_percent}% used")
        elif used_percent >= settings.disk_warn_percent:
            findings["host.disk"] = Finding("WARN", f"disk is {used_percent}% used")
    except OSError as exc:
        findings["host.disk"] = Finding(
            "WARN", f"disk check unavailable: {type(exc).__name__}"
        )

    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        available = _memory_available_percent(meminfo)
        if (
            available is not None
            and available <= settings.memory_fail_percent_available
        ):
            findings["host.memory"] = Finding(
                "FAIL", f"only {available}% memory available"
            )
        elif (
            available is not None
            and available <= settings.memory_warn_percent_available
        ):
            findings["host.memory"] = Finding(
                "WARN", f"only {available}% memory available"
            )
    except OSError as exc:
        findings["host.memory"] = Finding(
            "WARN", f"memory check unavailable: {type(exc).__name__}"
        )

    heartwood = str(settings.heartwood_bin)
    if not settings.heartwood_bin.is_file():
        findings["heartwood.binary"] = Finding(
            "FAIL", f"Heartwood binary not found at {heartwood}"
        )
        return findings

    status_args = [heartwood, "status"]
    if settings.heartwood_role != "all":
        status_args.append(settings.heartwood_role)
    status_args.extend(["--network", settings.iceroot_network, "--json"])
    status_code, status_out, status_err = await _command(*status_args, timeout=30)
    try:
        status_data = json.loads(status_out)
        if not isinstance(status_data, dict):
            raise TypeError("invalid status")
        role_status = status_data.get("status")
        if role_status is None and isinstance(
            status_data.get(settings.heartwood_role), dict
        ):
            role_status = status_data[settings.heartwood_role].get("status")
        if role_status is None:
            raise ValueError("role status missing")
        if not (
            str(role_status).lower() == "running"
            or str(role_status).lower().startswith("online")
        ):
            findings["heartwood.status"] = Finding(
                "FAIL", f"{settings.heartwood_role} is {str(role_status).lower()}"
            )
        elif status_code != 0:
            raise ValueError("status failed")
    except (json.JSONDecodeError, ValueError, TypeError):
        detail = _safe_text(status_err or status_out or f"exit {status_code}")
        findings["heartwood.status"] = Finding("FAIL", f"role status failed: {detail}")

    doctor_code, doctor_out, doctor_err = await _command(
        heartwood,
        "doctor",
        "--network",
        settings.iceroot_network,
        "--role",
        settings.heartwood_role,
        "--json",
        "--hide-identity",
        timeout=120,
    )
    try:
        report = json.loads(doctor_out)
        if isinstance(report, dict):
            findings.update(parse_doctor_report(report))
        else:
            raise TypeError("not an object")
    except (json.JSONDecodeError, TypeError):
        detail = _safe_text(doctor_err or doctor_out or f"exit {doctor_code}")
        findings["heartwood.doctor"] = Finding(
            "WARN", f"doctor report unavailable: {detail}"
        )

    return findings


def _load_state(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(path: Path, findings: dict[str, Finding], heartbeat: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    payload = {
        "findings": {key: asdict(value) for key, value in findings.items()},
        "heartbeat": heartbeat,
    }
    temporary.write_text(
        json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def messages(
    label: str, language: str, old: dict[str, Any], new: dict[str, Finding]
) -> list[str]:
    previous = old.get("findings") if isinstance(old.get("findings"), dict) else {}
    output: list[str] = []
    for key, finding in new.items():
        old_finding = previous.get(key) if isinstance(previous.get(key), dict) else None
        if not old_finding or old_finding.get("severity") != finding.severity:
            icon = "🚨" if finding.severity == "FAIL" else "⚠️"
            advice = (
                "Проверка только для чтения: проверьте статус и журналы; автоматический перезапуск не выполнялся."
                if language == "ru"
                else "Read-only check: inspect status and logs; no automatic restart was performed."
            )
            output.append(f"{icon} {label}\n{key}: {finding.message}\n{advice}")
    for key in previous:
        if key not in new:
            recovered = (
                "восстановлено. Если следующая проверка тоже зелёная, действий не требуется."
                if language == "ru"
                else "recovered. No action is required if the next check remains healthy."
            )
            output.append(f"✅ {label}\n{key}: {recovered}")
    return output


async def run_probe(settings: ProbeSettings) -> None:
    bot = Bot(settings.bot_token)
    state = _load_state(settings.probe_state_path)
    last_heartbeat = float(state.get("heartbeat") or 0)
    try:
        while True:
            try:
                current = await collect(settings)
                for text in messages(
                    settings.probe_label, settings.probe_language, state, current
                ):
                    await bot.send_message(settings.operator_chat_id, text)
                now = time.time()
                if now - last_heartbeat >= settings.probe_heartbeat_hours * 3600:
                    if settings.probe_language == "ru":
                        status = (
                            "всё исправно"
                            if not current
                            else f"активных предупреждений: {len(current)}"
                        )
                        heartbeat = f"💚 {settings.probe_label}: локальная проверка работает — {status}. Роль: {settings.heartwood_role}."
                    else:
                        status = (
                            "healthy"
                            if not current
                            else f"{len(current)} active warning(s)"
                        )
                        heartbeat = f"💚 {settings.probe_label}: local probe heartbeat — {status}. Role: {settings.heartwood_role}."
                    await bot.send_message(
                        settings.operator_chat_id,
                        heartbeat,
                    )
                    last_heartbeat = now
                _save_state(settings.probe_state_path, current, last_heartbeat)
                state = {
                    "findings": {key: asdict(value) for key, value in current.items()},
                    "heartbeat": last_heartbeat,
                }
            except Exception:
                log.exception("local probe cycle failed")
            await asyncio.sleep(settings.probe_interval_seconds)
    finally:
        await bot.session.close()


def main() -> None:
    settings = ProbeSettings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run_probe(settings))


if __name__ == "__main__":
    main()
