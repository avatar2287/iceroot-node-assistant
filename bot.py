#!/usr/bin/env python3
"""IceRoot Telegram node assistant: one operator, one validator, read-only."""
import ipaddress
import json
import logging
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path

TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = str(os.environ["CHAT_ID"])
NAME = os.environ.get("VALIDATOR_NAME", "").strip()
API_BASE = os.environ.get("API_BASE", "http://127.0.0.1:17669").rstrip("/")
NETWORK_NAME = os.environ.get("NETWORK", "testnet")
FORGER_PEER_IP = os.environ.get("FORGER_PEER_IP", "").strip()
FORGER_PORT = int(os.environ.get("FORGER_PORT", "17668"))
CHECK_SECONDS = max(30, int(os.environ.get("CHECK_SECONDS", "60")))
STATE_DIR = Path(os.environ.get("STATE_DIR", "/data"))
NETWORK = {"network_identifier": {"blockchain": "iceroot", "network": NETWORK_NAME}}
LANGUAGE = os.environ.get("LANGUAGE", "ru").lower()
if LANGUAGE not in {"ru", "en"}:
    raise SystemExit("LANGUAGE must be ru or en")

BUTTONS = {
    "ru": ("🟢 Статус", "🔄 Проверить сейчас", "🧱 Блоки и место",
           "📋 Что делать?", "⚠️ Возможные проблемы", "📤 Отчёт"),
    "en": ("🟢 Status", "🔄 Check now", "🧱 Blocks & rank",
           "📋 What to do?", "⚠️ Common issues", "📤 Report"),
}
TEXTS = {
    "ru": {
        "started": "✅ Мониторинг включён. Выберите кнопку внизу. /language — сменить язык.",
        "synced": "синхронизирован ✅", "unsynced": "нет синхронизации ❌",
        "unknown": "неизвестно", "link_up": "соединение видно ✅",
        "link_down": "соединение не обнаружено ⚠️", "link_na": "не проверяется",
        "attestation_fresh": "аттестация свежая ✅ (TCP не проверяется)",
        "sync_problem": "🔴 Проблема: relay не синхронизирован.\nЧто делать: проверьте через 5 минут. Если проблема осталась — отправьте «📤 Отчёт» оператору.",
        "link_problem": "⚠️ Не видно соединения forger с relay.\nЧто делать: проверьте сеть и службы на обоих серверах. Не запускайте второй forger.",
        "lag_unknown": "⚠️ Свежесть аттестации неизвестна. Проверьте данные валидатора и связь с relay.",
        "lag_problem": "🔴 Аттестация отстаёт на {lag} раунд(а).\nЧто делать: повторите проверку через 2 минуты, затем проверьте связь relay↔forger.",
        "assigned": "🧱 Валидатор назначен в текущий раунд. Вмешиваться не нужно.",
        "ok": "✅ Явных проблем по доступным данным нет. Ничего делать не нужно.",
        "status": "🟢 СОСТОЯНИЕ {name}\n\nRelay/API: {sync}\nВысота: {height} / {target}\nForger: {forger}\nВалидатор: {status}\nРанг: {rank}\nВес голосов: {weight} tROOT\nГолосующих: {voters}\nРаунд: {round}\nАттестация: {attestation} (версия {version})\nНазначен в раунд: {assignment}\n\n{advice}",
        "position": "да, позиция {position}", "not_assigned": "нет — нормально",
        "blocks_assigned": "🧱 Раунд {round}: {name} назначен, позиция {position}, блоков в ответе: {blocks}.\n\nНе меняйте signing record и настройки подписи.",
        "blocks_not_assigned": "⏳ Раунд {round}: {name} не назначен. Это нормально.",
        "guide": "⚠️ ЧАСТЫЕ ПРОБЛЕМЫ\n\n🔴 Relay не синхронизирован → подождите 5 минут, проверьте снова; затем логи relay.\n\n🔴 Forger не подключён → проверьте соединение и службы, не запускайте второй forger.\n\n🔴 Аттестация устарела → через 2 минуты повторите проверку, затем сверьте раунды и логи.\n\n🧱 Пропуск блока → проверьте назначение, соединение и логи.\n\n⬆️ Обновление Heartwood → только официальный релиз и проверка высоты активации.\n\n🔐 Никогда не удаляйте signing record и не отправляйте ключи, seed или пароли.",
        "help": "📋 Если всё зелёное — ничего делать не нужно.\nПри предупреждении сначала повторите проверку. Не трогайте ключи и signing record.\nЕсли проблема сохраняется — используйте «📤 Отчёт».",
        "report": "📤 ОТЧЁТ О НОДЕ", "unknown_command": "Используйте кнопки внизу сообщения. /language — сменить язык.",
        "check_error": "🔴 Не удалось проверить состояние. Повторите через 2 минуты.",
        "monitor_start": "🟢 Мониторинг запущен.\n\n{status}",
        "api_down": "🚨 API IceRoot недоступен. Подождите 2 минуты и нажмите «🔄 Проверить сейчас».",
        "api_recovered": "✅ Доступ к API восстановлен. Действий не требуется.",
        "sync_recovered": "✅ Relay/API снова синхронизирован. Действий не требуется.",
        "sync_lost": "🚨 Relay/API потерял синхронизацию. Что делать: проверьте через 5 минут.",
        "lag_lost": "🚨 Аттестация устарела. Что делать: проверьте связь relay↔forger.",
        "lag_recovered": "✅ Аттестация снова свежая.",
        "link_recovered": "✅ Соединение forger восстановилось.",
        "link_lost": "🚨 Не видно соединения forger. Проверьте связь и службы.",
        "rank_changed": "📊 {label}: {old} → {new}.",
        "rank_label": "Ранг", "seated_label": "Место в топе", "status_label": "Статус валидатора",
        "round_joined": "🧱 {name} назначен в раунд {round}, позиция {position}.",
        "language_saved": "✅ Язык переключён: русский.",
    },
    "en": {
        "started": "✅ Monitoring enabled. Use the buttons below. /language — switch language.",
        "synced": "synchronized ✅", "unsynced": "not synchronized ❌",
        "unknown": "unknown", "link_up": "connection detected ✅",
        "link_down": "no connection detected ⚠️", "link_na": "not configured",
        "attestation_fresh": "attestation is fresh ✅ (TCP not checked)",
        "sync_problem": "🔴 Problem: relay is not synchronized.\nAction: check again in 5 minutes. If it persists, share the 📤 Report with your operator.",
        "link_problem": "⚠️ No relay–forger connection detected.\nAction: check networking and services on both hosts. Do not start a second forger.",
        "lag_unknown": "⚠️ Attestation freshness is unknown. Check validator data and relay connectivity.",
        "lag_problem": "🔴 Attestation is {lag} rounds behind.\nAction: retry in 2 minutes, then check relay↔forger connectivity.",
        "assigned": "🧱 Validator is assigned to the current round. No action is needed.",
        "ok": "✅ No obvious issues in available data. No action needed.",
        "status": "🟢 STATUS {name}\n\nRelay/API: {sync}\nHeight: {height} / {target}\nForger: {forger}\nValidator: {status}\nRank: {rank}\nVote weight: {weight} tROOT\nVoters: {voters}\nRound: {round}\nAttestation: {attestation} (version {version})\nAssigned this round: {assignment}\n\n{advice}",
        "position": "yes, position {position}", "not_assigned": "no — normal",
        "blocks_assigned": "🧱 Round {round}: {name} is assigned, position {position}, blocks in response: {blocks}.\n\nDo not change the signing record or signing configuration.",
        "blocks_not_assigned": "⏳ Round {round}: {name} is not assigned. This is normal.",
        "guide": "⚠️ COMMON ISSUES\n\n🔴 Relay out of sync → wait 5 minutes, check again, then inspect relay logs.\n\n🔴 Forger disconnected → check services and connectivity; do not start another forger.\n\n🔴 Old attestation → retry in 2 minutes, compare rounds and logs.\n\n🧱 Missed block → verify round assignment, connectivity and logs.\n\n⬆️ Heartwood update → use official release and verify activation height.\n\n🔐 Never delete the signing record or share keys, seed phrases or passwords.",
        "help": "📋 If everything is green, no action is needed.\nIf alerted, retry first. Do not touch signing keys or records.\nFor persistent issues, use 📤 Report.",
        "report": "📤 NODE REPORT", "unknown_command": "Use the buttons below. /language — switch language.",
        "check_error": "🔴 Status check failed. Retry in 2 minutes.",
        "monitor_start": "🟢 Monitoring started.\n\n{status}",
        "api_down": "🚨 IceRoot API unavailable. Wait 2 minutes and press 🔄 Check now.",
        "api_recovered": "✅ API access recovered. No action needed.",
        "sync_recovered": "✅ Relay/API synchronized again. No action needed.",
        "sync_lost": "🚨 Relay/API lost synchronization. Action: check again in 5 minutes.",
        "lag_lost": "🚨 Attestation is stale. Action: check relay↔forger connectivity.",
        "lag_recovered": "✅ Attestation is fresh again.",
        "link_recovered": "✅ Forger connection recovered.",
        "link_lost": "🚨 Forger connection not detected. Check networking and services.",
        "rank_changed": "📊 {label}: {old} → {new}.",
        "rank_label": "Rank", "seated_label": "Top placement", "status_label": "Validator status",
        "round_joined": "🧱 {name} assigned to round {round}, position {position}.",
        "language_saved": "✅ Language switched: English.",
    },
}


def tr(key, **params):
    return TEXTS[LANGUAGE][key].format(**params)


def keyboard():
    b = BUTTONS[LANGUAGE]
    return {"keyboard": [[{"text": b[0]}, {"text": b[1]}],
                         [{"text": b[2]}, {"text": b[3]}],
                         [{"text": b[4]}, {"text": b[5]}]],
            "resize_keyboard": True, "is_persistent": True}

LOG = logging.getLogger("iceroot-assistant")
LOCK = threading.Lock()

if not NAME or len(NAME) > 100:
    raise SystemExit("Set VALIDATOR_NAME in .env")
if not CHAT_ID.lstrip("-").isdigit():
    raise SystemExit("Set numeric CHAT_ID in .env")
if FORGER_PEER_IP:
    ipaddress.ip_address(FORGER_PEER_IP)
if not (1 <= FORGER_PORT <= 65535):
    raise SystemExit("Invalid FORGER_PORT")
if not (API_BASE.startswith("http://127.0.0.1:") or API_BASE.startswith("https://")):
    raise SystemExit("API_BASE must be localhost or HTTPS")


def json_request(url, payload, timeout=20):
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        result = json.load(reply)
    if not isinstance(result, dict) or result.get("code") and result.get("message"):
        raise ValueError("Invalid API response")
    return result


def telegram(method, payload, timeout=40):
    return json_request("https://api.telegram.org/bot" + TOKEN + "/" + method,
                        payload, timeout)


def send(text):
    return telegram("sendMessage", {"chat_id": CHAT_ID, "text": text[:4000],
                                     "reply_markup": keyboard()})


def api(path, payload):
    return json_request(API_BASE + path, payload, timeout=12)


def weight(value):
    try:
        return (lambda text: text.rstrip("0").rstrip(".") if "." in text else text)(format(Decimal(str(value)) / Decimal(10**18), "f"))
    except (InvalidOperation, ValueError, TypeError):
        return "—"


def forger_link():
    """Only a hint. Not a substitute for checking the forger itself."""
    if not FORGER_PEER_IP:
        return None
    try:
        p = subprocess.run(["ss", "-Htn", "state", "established"],
                           capture_output=True, text=True, timeout=5, check=False)
        if p.returncode != 0:
            return None
        for line in p.stdout.splitlines():
            # ss columns end with LOCAL:PORT and PEER:EPHEMERAL_PORT.
            # A forger connects OUTBOUND to relay P2P:17668, so its
            # remote port is ephemeral, not necessarily 17668.
            fields = line.split()
            if len(fields) < 2:
                continue
            local, peer = fields[-2], fields[-1]
            try:
                local_port = int(local.rsplit(":", 1)[1])
                peer_ip = peer.rsplit(":", 1)[0].strip("[]")
            except (IndexError, ValueError):
                continue
            if local_port == FORGER_PORT and peer_ip == FORGER_PEER_IP:
                return True
        return False
    except (OSError, subprocess.TimeoutExpired):
        return None


def collect():
    network = api("/api/network/status", NETWORK)
    validator = api("/api/validator",
                    {**NETWORK, "validator_identifier": {
                        "address" if NAME.startswith(("tice1", "ice1")) else "name": NAME
                    }}).get("validator") or {}
    rounds = api("/api/round/validators", NETWORK)
    if not validator.get("name"):
        raise ValueError("Validator not found in API response")
    ranking = validator.get("ranking") or {}
    attest = validator.get("attestation") or {}
    sync = network.get("sync_status") or {}
    current = network.get("current_block_identifier") or {}
    round_now = rounds.get("round", ranking.get("round"))
    chosen = next((v for v in rounds.get("validators", [])
                   if v.get("name") == validator.get("name", NAME)), None)
    try:
        lag = int(round_now) - int(attest["round"])
    except (ValueError, TypeError, KeyError):
        lag = None
    return {
        "name": str(validator.get("name") or NAME),
        "synced": sync.get("synced"),
        "height": current.get("index", sync.get("current_index", "—")),
        "target": sync.get("target_index", "—"),
        "forger": forger_link(),
        "status": validator.get("status", "неизвестно"),
        "rank": ranking.get("rank", "—"),
        "seated": bool(ranking.get("seated", ranking.get("within_cutoff", False))),
        "voters": ranking.get("voters", "—"),
        "weight": weight(ranking.get("vote_weight")),
        "attestation": attest.get("round", "—"),
        "version": attest.get("software_version") or attest.get("release") or "—",
        "round": round_now or "—",
        "lag": lag,
        "in_round": chosen is not None,
        "position": (chosen or {}).get("forging_position", "—"),
        "blocks": (chosen or {}).get("blocks_produced", 0),
    }


def show_link(value, lag=None):
    if value is None and lag is not None and lag <= 2:
        return tr("attestation_fresh")
    return tr("link_up" if value is True else "link_down" if value is False else "link_na")


def advice(s):
    if s["synced"] is False:
        return tr("sync_problem")
    if s["forger"] is False:
        return tr("link_problem")
    if s["lag"] is not None and s["lag"] > 2:
        return tr("lag_problem", lag=s["lag"])
    if s["in_round"]:
        return tr("assigned")
    if s["lag"] is None:
        return tr("lag_unknown")
    return tr("ok")


def status_text(s):
    return tr("status", name=s["name"],
              sync=tr("synced" if s["synced"] is True else
                      "unsynced" if s["synced"] is False else "unknown"),
              height=s["height"], target=s["target"],
              forger=show_link(s["forger"], s["lag"]), status=s["status"], rank=s["rank"],
              weight=s["weight"], voters=s["voters"], round=s["round"],
              attestation=s["attestation"], version=s["version"],
              assignment=tr("position", position=s["position"]) if s["in_round"]
              else tr("not_assigned"), advice=advice(s))


def blocks_text(s):
    return tr("blocks_assigned" if s["in_round"] else "blocks_not_assigned", **s)


def problem_text():
    return tr("guide")


def report_text(s):
    keys = ("name", "synced", "height", "target", "forger", "status", "rank",
            "weight", "voters", "round", "attestation", "lag", "in_round",
            "position", "blocks", "version")
    return tr("report") + "\n" + "\n".join(f"{k}={s[k]}" for k in keys)


def safe_json(path):
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError):
        return {}


def save_json(path, value):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)


def notify_changes(old, now):
    changes = []
    if old.get("synced") != now["synced"]:
        if now["synced"] is True:
            changes.append(tr("sync_recovered"))
        elif now["synced"] is False:
            changes.append(tr("sync_lost"))
    old_lag, lag = old.get("lag"), now.get("lag")
    if lag is not None and lag > 2 and (old_lag is None or old_lag <= 2):
        changes.append(tr("lag_lost"))
    elif lag is not None and lag <= 2 and old_lag is not None and old_lag > 2:
        changes.append(tr("lag_recovered"))
    if old.get("forger") != now["forger"] and now["forger"] is not None:
        changes.append(tr("link_recovered" if now["forger"] else "link_lost"))
    for key, label in (("rank", "rank_label"), ("seated", "seated_label"),
                       ("status", "status_label")):
        if old.get(key) != now.get(key):
            changes.append(tr("rank_changed", label=tr(label),
                              old=old.get(key, "—"), new=now.get(key, "—")))
    if not old.get("in_round") and now["in_round"]:
        changes.append(tr("round_joined", name=now["name"],
                          round=now["round"], position=now["position"]))
    return changes


def monitor():
    path = STATE_DIR / "status.json"
    error_path = STATE_DIR / "error.json"
    while True:
        try:
            new = collect()
            with LOCK:
                old = safe_json(path)
                had_error = error_path.exists()
                if had_error:
                    send(tr("api_recovered"))
                if not old:
                    send(tr("monitor_start", status=status_text(new)))
                else:
                    for item in notify_changes(old, new):
                        send(item)
                save_json(path, new)
                if had_error:
                    error_path.unlink(missing_ok=True)
        except Exception as exc:
            LOG.warning("monitor cycle error: %s", type(exc).__name__)
            with LOCK:
                if not error_path.exists():
                    try:
                        send(tr("api_down"))
                        save_json(error_path, {"error": type(exc).__name__})
                    except Exception:
                        pass
        time.sleep(CHECK_SECONDS)


def handle(text):
    global LANGUAGE
    # Any configured chat can toggle its own bot language. Stored across restarts.
    if text in ("/language", "/lang"):
        LANGUAGE = "en" if LANGUAGE == "ru" else "ru"
        save_json(STATE_DIR / "language.json", {"language": LANGUAGE})
        send(tr("language_saved"))
    elif text == "/start":
        send(tr("started"))
    elif text in (BUTTONS["ru"][0], BUTTONS["en"][0],
                  BUTTONS["ru"][1], BUTTONS["en"][1], "/status", "/check"):
        send(status_text(collect()))
    elif text in (BUTTONS["ru"][2], BUTTONS["en"][2], "/blocks"):
        send(blocks_text(collect()))
    elif text in (BUTTONS["ru"][3], BUTTONS["en"][3], "/help"):
        send(tr("help"))
    elif text in (BUTTONS["ru"][4], BUTTONS["en"][4], "/problems"):
        send(problem_text())
    elif text in (BUTTONS["ru"][5], BUTTONS["en"][5], "/report"):
        send(report_text(collect()))
    else:
        send(tr("unknown_command"))


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    global LANGUAGE
    stored_language = safe_json(STATE_DIR / "language.json").get("language")
    if stored_language in {"ru", "en"}:
        LANGUAGE = stored_language
    threading.Thread(target=monitor, daemon=True).start()
    offset_path = STATE_DIR / "offset.json"
    offset = int(safe_json(offset_path).get("offset", 0))
    if not offset:
        try:
            updates = telegram("getUpdates", {"offset": -1, "limit": 1, "timeout": 0})
            found = updates.get("result") or []
            if found:
                offset = int(found[-1]["update_id"]) + 1
        except Exception:
            pass
    while True:
        try:
            response = telegram("getUpdates",
                                {"offset": offset, "timeout": 25, "allowed_updates": ["message"]},
                                timeout=35)
            for update in response.get("result") or []:
                offset = max(offset, int(update["update_id"]) + 1)
                save_json(offset_path, {"offset": offset})
                message = update.get("message") or {}
                if str((message.get("chat") or {}).get("id")) != CHAT_ID:
                    continue
                text = str(message.get("text") or "").strip()
                if text:
                    try:
                        handle(text)
                    except Exception as exc:
                        LOG.warning("command error: %s", type(exc).__name__)
                        send(tr("check_error"))
        except Exception as exc:
            LOG.warning("Telegram polling error: %s", type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
