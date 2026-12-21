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
KEYBOARD = {"keyboard": [
    [{"text": "🟢 Статус"}, {"text": "🔄 Проверить сейчас"}],
    [{"text": "🧱 Блоки и место"}, {"text": "📋 Что делать?"}],
    [{"text": "⚠️ Возможные проблемы"}, {"text": "📤 Отчёт"}],
], "resize_keyboard": True, "is_persistent": True}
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
                                     "reply_markup": KEYBOARD})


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
            if re.search(re.escape(FORGER_PEER_IP) + r":" + str(FORGER_PORT) + r"\b", line):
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


def show_link(value):
    return {True: "соединение видно ✅", False: "соединение не обнаружено ⚠️",
            None: "не проверяется"}.get(value, "не проверяется")


def advice(s):
    if s["synced"] is False:
        return ("🔴 Проблема: relay не синхронизирован.\n"
                "Что делать: проверьте через 5 минут. Если проблема осталась — отправьте «📤 Отчёт» оператору.")
    if s["forger"] is False:
        return ("⚠️ Не видно соединения forger с relay.\n"
                "Что делать: проверьте сеть и службы на обоих серверах. Не запускайте второй forger.")
    if s["lag"] is not None and s["lag"] > 2:
        return ("🔴 Аттестация отстаёт на " + str(s["lag"]) + " раунд(а).\n"
                "Что делать: повторите проверку через 2 минуты, затем проверьте связь relay↔forger.")
    if s["in_round"]:
        return "🧱 Валидатор назначен в текущий раунд. Вмешиваться не нужно."
    return "✅ Явных проблем по доступным данным нет. Ничего делать не нужно."


def status_text(s):
    return (f"🟢 СОСТОЯНИЕ {s['name']}\n\n"
            f"Relay/API: {'синхронизирован ✅' if s['synced'] else 'нет синхронизации ❌' if s['synced'] is False else 'неизвестно'}\n"
            f"Высота: {s['height']} / {s['target']}\n"
            f"Forger: {show_link(s['forger'])}\n"
            f"Валидатор: {s['status']}\n"
            f"Ранг: {s['rank']}\n"
            f"Вес голосов: {s['weight']} tROOT\n"
            f"Голосующих: {s['voters']}\n"
            f"Раунд: {s['round']}\n"
            f"Аттестация: {s['attestation']} (версия {s['version']})\n"
            f"Назначен в раунд: {'да, позиция ' + str(s['position']) if s['in_round'] else 'нет — нормально'}\n\n"
            + advice(s))


def blocks_text(s):
    if s["in_round"]:
        return (f"🧱 Раунд {s['round']}: {s['name']} назначен, позиция {s['position']}, "
                f"блоков в ответе: {s['blocks']}.\n\nНе меняйте signing record и настройки подписи.")
    return f"⏳ Раунд {s['round']}: {s['name']} не назначен. Это нормально."


def problem_text():
    return ("⚠️ ЧАСТЫЕ ПРОБЛЕМЫ\n\n"
            "🔴 Relay не синхронизирован → подождите 5 минут, проверьте снова; затем логи relay.\n\n"
            "🔴 Forger не подключён → проверьте соединение и службы, не запускайте второй forger.\n\n"
            "🔴 Аттестация устарела → через 2 минуты повторите проверку, затем сверьте раунды и логи.\n\n"
            "🧱 Пропуск блока → проверьте назначение, соединение и логи.\n\n"
            "⬆️ Обновление Heartwood → только официальный релиз и проверка высоты активации.\n\n"
            "🔐 Никогда не удаляйте signing record и не отправляйте ключи, seed или пароли.")


def report_text(s):
    keys = ("name", "synced", "height", "target", "forger", "status", "rank",
            "weight", "voters", "round", "attestation", "lag", "in_round",
            "position", "blocks", "version")
    return "📤 ОТЧЁТ О НОДЕ\n" + "\n".join(f"{k}={s[k]}" for k in keys)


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
            changes.append("✅ Relay/API снова синхронизирован. Действий не требуется.")
        elif now["synced"] is False:
            changes.append("🚨 Relay/API потерял синхронизацию. Что делать: проверьте через 5 минут.")
    old_lag = old.get("lag")
    lag = now.get("lag")
    if lag is not None and lag > 2 and (old_lag is None or old_lag <= 2):
        changes.append("🚨 Аттестация устарела. Что делать: проверьте связь relay↔forger.")
    elif lag is not None and lag <= 2 and old_lag is not None and old_lag > 2:
        changes.append("✅ Аттестация снова свежая.")
    if old.get("forger") != now["forger"] and now["forger"] is not None:
        changes.append("✅ Соединение forger восстановилось." if now["forger"]
                       else "🚨 Не видно соединения forger. Проверьте связь и службы.")
    for key, title in (("rank", "Ранг"), ("seated", "Место в топе"),
                       ("status", "Статус валидатора")):
        if old.get(key) != now.get(key):
            changes.append(f"📊 {title}: {old.get(key, '—')} → {now.get(key, '—')}.")
    if not old.get("in_round") and now["in_round"]:
        changes.append(f"🧱 {now['name']} назначен в раунд {now['round']}, позиция {now['position']}.")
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
                    send("✅ Доступ к API восстановлен. Действий не требуется.")
                if not old:
                    send("🟢 Мониторинг запущен.\n\n" + status_text(new))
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
                        send("🚨 API IceRoot недоступен. Подождите 2 минуты и нажмите «🔄 Проверить сейчас».")
                        save_json(error_path, {"error": type(exc).__name__})
                    except Exception:
                        pass
        time.sleep(CHECK_SECONDS)


def handle(text):
    if text == "/start":
        send("✅ Мониторинг включён. Выберите кнопку внизу.")
    elif text in ("🟢 Статус", "🔄 Проверить сейчас", "/status", "/check"):
        send(status_text(collect()))
    elif text in ("🧱 Блоки и место", "/blocks"):
        send(blocks_text(collect()))
    elif text in ("📋 Что делать?", "/help"):
        send("📋 Если всё зелёное — ничего делать не нужно.\n"
             "При предупреждении сначала повторите проверку. Не трогайте ключи и signing record.\n"
             "Если проблема сохраняется — используйте «📤 Отчёт».")
    elif text in ("⚠️ Возможные проблемы", "/problems"):
        send(problem_text())
    elif text in ("📤 Отчёт", "/report"):
        send(report_text(collect()))
    else:
        send("Используйте кнопки внизу сообщения.")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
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
                        send("🔴 Не удалось проверить состояние. Повторите через 2 минуты.")
        except Exception as exc:
            LOG.warning("Telegram polling error: %s", type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
