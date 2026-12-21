#!/usr/bin/env python3
"""IceRoot Telegram node assistant: one operator, one validator, read-only."""
import ipaddress
from datetime import datetime, timezone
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
# Missed-slot history comes from the read-only indexer, not the local relay.
INDEXER_API_BASE = os.environ.get("INDEXER_API_BASE",
    "https://api-testnet.iceroot.com/indexer/api" if NETWORK_NAME == "testnet" else "").rstrip("/")
PUBLIC_MODE = API_BASE.startswith("https://")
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
        "sync_unknown": "⚠️ Состояние синхронизации неизвестно: нет целевой высоты (возможно, отсутствуют пиры). Проверьте узел и сеть.",
        "public_sync_problem": "⚠️ Публичный API показывает отставание сети. Это не диагноз вашей локальной ноды.",
        "public_sync_lost": "⚠️ Публичный API сообщает о потере синхронизации. Состояние вашего relay неизвестно.",
        "public_sync_recovered": "✅ Публичный API снова синхронизирован. Это не проверка вашего relay.",
        "api_label_local": "Relay (локальный API)",
        "api_label_public": "Публичная сеть",
        "attestation_missing_advice": "🚨 Нет актуальной аттестации валидатора с местом в составе. Проверьте forger и связь relay↔forger; не запускайте второй forger.",
        "attestation_missing_alert": "🚨 ПРОБЛЕМА: у валидатора отсутствует актуальная аттестация две проверки подряд. Проверьте forger и связь с relay.",
        "unseated_advice": "ℹ️ Валидатор вне активного состава: место для производства блоков не выделено; проверьте ранг и голоса.",
        "seat_entered": "🟢 Валидатор вошёл в активный состав.",
        "seat_left": "🟠 Валидатор вышел из активного состава — сейчас нет места для блоков.",
        "sync_unknown_alert": "⚠️ Синхронизация relay неизвестна две проверки подряд: целевая высота отсутствует. Проверьте пиры и сеть; повторите проверку.",
        "public_sync_unknown_alert": "⚠️ Публичный API не сообщает состояние синхронизации две проверки подряд. Это не диагноз вашего relay.",
        "possible_missed_block": "⚠️ Возможный пропуск блока в раунде {round}: в последнем ответе было 0 произведённых блоков. Сверьте официальный индексер и логи.",
        "confirmed_missed_slot": "🚨 ПРОПУСКИ БЛОКОВ: {count} слот(ов) у {name}. Последний: {time} UTC. Проверьте forger и логи; не сбрасывайте signing record.",
        "missed_hourly": "⚠️ ПРОПУСКИ ПРОДОЛЖАЮТСЯ: за последний период ещё {count}, всего {total}. Проверьте forger и логи.",
        "missed_recovered": "✅ Пропуски блоков прекратились: 3 раунда без новых пропусков, актуальная аттестация. Всего в инциденте: {total}.",
        "missed_degraded": "⚠️ ПРОВЕРКА ПРОПУСКОВ НЕДОСТУПНА более 30 минут ({reason}). Уведомления о пропущенных блоках могут не приходить. Проверьте индексер.",
        "missed_restored": "✅ Проверка пропущенных блоков снова работает.",
        "missed_monitor_label": "Контроль пропусков",
        "missed_active": "🟢 работает", "missed_disabled": "⚪ отключён",
        "missed_unavailable": "🟡 индексер не отвечает", "missed_lagging": "🟡 индексер отстаёт",
        "missed_truncated": "🟡 неполная история (ограничение страниц)",
        "missed_finality_unknown": "🟡 нет подтверждённой высоты финализации",
        "rank_readout": "Ранг: {rank}",
        "validator_missing": "🚨 Валидатор не найден: проверьте VALIDATOR_NAME в .env.",
        "relay_unreachable": "🚨 Ваш локальный relay API не отвечает. Проверьте сервис и порт 17669, не перезапускайте forger наугад.",
        "check_failed": "⚠️ Ошибка проверки состояния. Повторите проверку и посмотрите журнал бота.",
        "started": "✅ Мониторинг включён. Выберите кнопку внизу. /language — сменить язык.",
        "synced": "синхронизирован ✅", "unsynced": "нет синхронизации ❌",
        "unknown": "неизвестно", "link_up": "соединение видно ✅",
        "link_down": "соединение не обнаружено ⚠️", "link_na": "не проверяется",
        "attestation_fresh": "аттестация свежая ✅ (TCP не проверяется)",
        "sync_problem": "🔴 Проблема: relay не синхронизирован.\nЧто делать: проверьте через 5 минут. Если проблема осталась — отправьте «📤 Отчёт» оператору.",
        "link_problem": "⚠️ Не видно соединения forger с relay.\nЧто делать: проверьте сеть и службы на обоих серверах. Не запускайте второй forger.",
        "lag_unknown": "⚠️ Свежесть аттестации неизвестна. Проверьте данные валидатора и связь с relay.",
        "lag_problem": "🔴 Аттестация отстаёт на {lag} раунд(а).\nЧто делать: повторите проверку через 2 минуты, затем проверьте связь relay↔forger.",
        "assigned": "🧱 Валидатор в активном составе, но это не гарантирует блок в каждом раунде.",
        "ok": "✅ Явных проблем по доступным данным нет. Ничего делать не нужно.",
        "status": "🟢 СОСТОЯНИЕ {name}\n\n{api_label}: {sync}\nВысота: {height} / {target}\nForger: {forger}\nВалидатор: {status}\nРанг: {rank}\nВес голосов: {weight} tROOT\nГолосующих: {voters}\nРаунд: {round}\nАттестация: {attestation} (версия {version})\nВ составе раунда: {assignment}\n\n{advice}",
        "position": "да, место {position} (не гарантия блока)", "not_assigned": "нет — нормально",
        "blocks_assigned": "🧱 Раунд {round}: {name} в активном составе, место {position}, блоков в ответе: {blocks}. Наличие места не гарантирует блок.\n\nНе меняйте signing record и настройки подписи.",
        "blocks_not_assigned": "⏳ Раунд {round}: {name} вне состава. Сейчас нет места для производства блоков.",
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
        "sync_unknown": "⚠️ Synchronization status is unknown: target height is missing (possibly no peers). Check node connectivity.",
        "public_sync_problem": "⚠️ Public API reports unsynchronized network data. This does not diagnose your private relay.",
        "public_sync_lost": "⚠️ Public API reports lost synchronization. Your own relay status is unknown.",
        "public_sync_recovered": "✅ Public API is synchronized again. This does not verify your relay.",
        "api_label_local": "Relay (local API)",
        "api_label_public": "Public network",
        "attestation_missing_advice": "🚨 No current attestation for a seated validator. Check forger and relay↔forger connectivity; do not start a second forger.",
        "attestation_missing_alert": "🚨 PROBLEM: seated validator has no current attestation in two consecutive checks. Inspect forger and relay link.",
        "unseated_advice": "ℹ️ Validator is outside the active set: no seat for block production. Check ranking and votes.",
        "seat_entered": "🟢 Validator entered the active set.",
        "seat_left": "🟠 Validator left the active set — no block-production seat.",
        "sync_unknown_alert": "⚠️ Relay synchronization is unknown on two consecutive checks: target height is missing. Check peers and connectivity, then retry.",
        "public_sync_unknown_alert": "⚠️ Public API synchronization is unknown on two consecutive checks. This does not diagnose your private relay.",
        "possible_missed_block": "⚠️ Possible missed block in round {round}: last reported block count was zero. Verify via official indexer and logs.",
        "confirmed_missed_slot": "🚨 MISSED BLOCKS: {count} slot(s) for {name}. Latest: {time} UTC. Check forger and logs; do not reset the signing record.",
        "missed_hourly": "⚠️ MISSES CONTINUE: {count} more since last update, {total} total. Check forger and logs.",
        "missed_recovered": "✅ Block production appears recovered: 3 rounds without new missed slots and fresh attestation. {total} missed slots in the incident.",
        "missed_degraded": "⚠️ MISSED-BLOCK MONITORING UNAVAILABLE for over 30 minutes ({reason}). Alerts may be missing. Check the indexer.",
        "missed_restored": "✅ Missed-block monitoring is working again.",
        "missed_monitor_label": "Missed-slot monitoring",
        "missed_active": "🟢 active", "missed_disabled": "⚪ disabled",
        "missed_unavailable": "🟡 indexer unavailable", "missed_lagging": "🟡 indexer lagging",
        "missed_truncated": "🟡 incomplete history (page limit)",
        "missed_finality_unknown": "🟡 finalized height unknown",
        "rank_readout": "Rank: {rank}",
        "validator_missing": "🚨 Validator not found. Check VALIDATOR_NAME in .env.",
        "relay_unreachable": "🚨 Your local relay API is not responding. Check service and port 17669; do not blindly restart the forger.",
        "check_failed": "⚠️ Status check failed. Retry and inspect the bot logs.",
        "started": "✅ Monitoring enabled. Use the buttons below. /language — switch language.",
        "synced": "synchronized ✅", "unsynced": "not synchronized ❌",
        "unknown": "unknown", "link_up": "connection detected ✅",
        "link_down": "no connection detected ⚠️", "link_na": "not configured",
        "attestation_fresh": "attestation is fresh ✅ (TCP not checked)",
        "sync_problem": "🔴 Problem: relay is not synchronized.\nAction: check again in 5 minutes. If it persists, share the 📤 Report with your operator.",
        "link_problem": "⚠️ No relay–forger connection detected.\nAction: check networking and services on both hosts. Do not start a second forger.",
        "lag_unknown": "⚠️ Attestation freshness is unknown. Check validator data and relay connectivity.",
        "lag_problem": "🔴 Attestation is {lag} rounds behind.\nAction: retry in 2 minutes, then check relay↔forger connectivity.",
        "assigned": "🧱 Validator is in the active set. This does not guarantee block production.",
        "ok": "✅ No obvious issues in available data. No action needed.",
        "status": "🟢 STATUS {name}\n\n{api_label}: {sync}\nHeight: {height} / {target}\nForger: {forger}\nValidator: {status}\nRank: {rank}\nVote weight: {weight} tROOT\nVoters: {voters}\nRound: {round}\nAttestation: {attestation} (version {version})\nIn round roster: {assignment}\n\n{advice}",
        "position": "yes, seat {position} (not guaranteed block)", "not_assigned": "no — normal",
        "blocks_assigned": "🧱 Round {round}: {name} is seated, position {position}, blocks in response: {blocks}. A seat does not guarantee a block.\n\nDo not change the signing record or signing configuration.",
        "blocks_not_assigned": "⏳ Round {round}: {name} is outside the active set. No block-production seat.",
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
        raw = reply.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("API response exceeds 2 MiB")
        result = json.loads(raw)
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


def indexer_missed_slots():
    """Fetch bounded, snapshot-consistent pages of this validator's missed slots.

    A missing or malformed response MUST NOT be interpreted as zero misses.
    """
    if not INDEXER_API_BASE:
        return None
    ident = ("address" if NAME.lower().startswith(("tice1", "ice1")) else "name")
    records = []
    height = None
    offset = 0
    truncated = False
    for page in range(5):
        request = {**NETWORK, "validator_identifier": {ident: NAME}, "limit": 100,
                   "offset": offset}
        if height is not None:
            request["max_block"] = height
        response = json_request(INDEXER_API_BASE + "/search/missed-slots",
                                request, timeout=12)
        stamp = response.get("block_identifier") or {}
        chunk = response.get("missed_slots")
        if not isinstance(chunk, list) or not isinstance(stamp.get("index"), int):
            raise ValueError("invalid missed-slot indexer response")
        if height is None:
            height = stamp["index"]
        records.extend(chunk)
        next_offset = response.get("next_offset")
        if next_offset is None:
            break
        if not isinstance(next_offset, int) or next_offset <= offset:
            raise ValueError("invalid indexer pagination")
        offset = next_offset
        if page == 4:
            truncated = True
    return {"records": records, "height": height, "truncated": truncated}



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
            try:
                parsed_peer = ipaddress.ip_address(peer_ip)
                parsed_expected = ipaddress.ip_address(FORGER_PEER_IP)
                if isinstance(parsed_peer, ipaddress.IPv6Address) and parsed_peer.ipv4_mapped:
                    parsed_peer = parsed_peer.ipv4_mapped
                if isinstance(parsed_expected, ipaddress.IPv6Address) and parsed_expected.ipv4_mapped:
                    parsed_expected = parsed_expected.ipv4_mapped
            except ValueError:
                continue
            if local_port == FORGER_PORT and parsed_peer == parsed_expected:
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
    target_present = sync.get("target_index") is not None
    sync_state = sync.get("synced") if target_present else None
    try:
        missed_history = indexer_missed_slots()
    except Exception as exc:
        # Do not make missing indexer data look like zero missed slots.
        LOG.warning("missed-slot indexer unavailable: %s", type(exc).__name__)
        missed_history = None
    tip = current.get("index", sync.get("current_index"))
    finalized = (network.get("metadata") or {}).get("finalized_height")
    if not INDEXER_API_BASE:
        missed_monitor = "disabled"
    elif missed_history is None:
        missed_monitor = "unavailable"
    elif missed_history.get("truncated"):
        missed_monitor = "truncated"
    elif isinstance(tip, int) and tip - missed_history["height"] > 30:
        missed_monitor = "lagging"
    elif not isinstance(finalized, int):
        missed_monitor = "finality_unknown"
    else:
        missed_monitor = "active"
    return {
        "missed_history": missed_history,
        "missed_monitor": missed_monitor,
        "finalized_height": finalized,
        "name": str(validator.get("name") or NAME),
        "synced": sync_state,
        "height": current.get("index", sync.get("current_index", "—")),
        "target": sync.get("target_index", "—"),
        "forger": None if PUBLIC_MODE else forger_link(),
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
        "blocks_known": chosen is not None and chosen.get("blocks_produced") is not None,
        "position": (chosen or {}).get("forging_position", "—"),
        "blocks": (chosen or {}).get("blocks_produced", 0),
    }


def show_link(value, lag=None):
    if value is None and lag is not None and lag <= 2:
        return tr("attestation_fresh")
    return tr("link_up" if value is True else "link_down" if value is False else "link_na")


def advice(s):
    if s["synced"] is False:
        return tr("public_sync_problem" if PUBLIC_MODE else "sync_problem")
    if s["synced"] is None:
        return tr("sync_unknown")
    if s["forger"] is False and not PUBLIC_MODE:
        return tr("link_problem")
    if s["lag"] is not None and s["lag"] > 2:
        return tr("lag_problem", lag=s["lag"])
    if not s.get("seated"):
        return tr("unseated_advice")
    if s["lag"] is None:
        return tr("attestation_missing_advice")
    return tr("ok")


def missed_monitor_text(s):
    status = s.get("missed_monitor", "unavailable")
    return tr("missed_" + status) if status in ("active", "disabled", "unavailable",
                                                  "lagging", "truncated", "finality_unknown") else tr("missed_unavailable")


def status_text(s):
    return tr("status", name=s["name"],
              sync=tr("synced" if s["synced"] is True else
                      "unsynced" if s["synced"] is False else "unknown"),
              height=s["height"], target=s["target"],
              api_label=tr("api_label_public" if PUBLIC_MODE else "api_label_local"),
              forger=show_link(s["forger"], s["lag"]), status=s["status"], rank=s["rank"],
              weight=s["weight"], voters=s["voters"], round=s["round"],
              attestation=s["attestation"], version=s["version"],
              assignment=tr("position", position=s["position"]) if s["in_round"]
              else tr("not_assigned"), advice=advice(s)) + "\n" + tr("missed_monitor_label") + ": " + missed_monitor_text(s)


def blocks_text(s):
    return tr("blocks_assigned" if s["in_round"] else "blocks_not_assigned", **s) + "\n" + tr("rank_readout", rank=s["rank"])


def problem_text():
    return tr("guide")


def report_text(s):
    keys = ("name", "synced", "height", "target", "forger", "status", "rank",
            "weight", "voters", "round", "attestation", "lag", "in_round",
            "position", "blocks", "version")
    return tr("report") + "\n" + "\n".join(f"{k}={s[k]}" for k in keys) + "\nmissed_monitor=" + str(s.get("missed_monitor", "unavailable"))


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


def missed_slot_changes(old, now):
    """One incident per outage, not one Telegram message per block.

    Requires a finalized closing block AND two identical observations.
    An alerted-slots set replaces the lossy monotonic watermark.
    All state is saved with the Telegram outbox in status.json.
    """
    history = now.get("missed_history")
    state = now.get("missed_monitor")
    if state is None:
        # Compatibility for callers with manually constructed samples.
        state = "active" if isinstance(history, dict) else "unavailable"
    if not INDEXER_API_BASE:
        state = "disabled"
    previous = old.get("missed_slot_candidates", {})
    alerted = dict(old.get("missed_slot_alerted", {}))
    incident = dict(old.get("missed_incident", {}))
    baseline = old.get("missed_slot_baseline", old.get("missed_slot_watermark"))
    now["missed_slot_candidates"] = dict(previous) if isinstance(previous, dict) else {}
    now["missed_slot_alerted"] = alerted
    now["missed_incident"] = incident
    now["missed_slot_baseline"] = baseline
    now["missed_slot_watermark"] = old.get("missed_slot_watermark")
    messages = []
    now_ts = time.time()

    # Do not treat error/partial/stale data as healthy and do not clear candidates.
    degraded = state not in ("active", "disabled")
    since = old.get("missed_degraded_since")
    warned = bool(old.get("missed_degraded_warned", False))
    if degraded:
        if not isinstance(since, (int, float)):
            since = now_ts
        if now_ts - since >= 1800 and not warned:
            messages.append(tr("missed_degraded", reason=state))
            warned = True
    else:
        if warned and state == "active":
            messages.append(tr("missed_restored"))
        since = None
        warned = False
    now["missed_degraded_since"] = since
    now["missed_degraded_warned"] = warned
    if not isinstance(history, dict) or not isinstance(history.get("records"), list):
        return messages

    entries = {}
    name = NAME.strip().lower()
    for record in history["records"]:
        if not isinstance(record, dict):
            continue
        slot = record.get("slot")
        follow = record.get("next_block_identifier")
        validator = record.get("validator")
        if not isinstance(validator, dict):
            continue
        who = (validator.get("address") if name.startswith(("tice1", "ice1"))
               else validator.get("name"))
        if (not isinstance(who, str) or who.strip().lower() != name
                or type(slot) is not int or slot < 0
                or not isinstance(follow, dict)
                or type(follow.get("index")) is not int
                or not isinstance(follow.get("hash"), str) or not follow["hash"]):
            continue
        entries[slot] = record

    if baseline is None:
        # Migrate existing installations without replaying historic events.
        baseline = max(entries, default=0)
        now["missed_slot_baseline"] = baseline
        now["missed_slot_watermark"] = baseline
        return messages

    if state != "active":
        return messages

    final = now.get("finalized_height")
    if type(final) is not int:
        return messages

    fresh = {}
    newly_confirmed = []
    for slot in sorted(entries):
        key = str(slot)
        if slot <= baseline or key in alerted:
            continue
        record = entries[slot]
        follow = record["next_block_identifier"]
        signature = str(follow["index"]) + ":" + follow["hash"]
        before = previous.get(key) if isinstance(previous, dict) else None
        count = min(2, before.get("count", 0) + 1) if (
            isinstance(before, dict) and before.get("identity") == signature) else 1
        if count >= 2 and final >= follow["index"]:
            newly_confirmed.append(record)
            alerted[key] = follow["index"]
        else:
            fresh[key] = {"identity": signature, "count": count}
    # An incomplete page set cannot establish that absent candidates disappeared.
    if history.get("truncated") and isinstance(previous, dict):
        for key, candidate in previous.items():
            if key not in fresh and key not in alerted:
                fresh[key] = candidate
    now["missed_slot_candidates"] = fresh
    now["missed_slot_alerted"] = alerted

    # Deliberately keep all alerted slot IDs for durable deduplication.
    if newly_confirmed:
        total_new = len(newly_confirmed)
        incident["total"] = int(incident.get("total", 0)) + total_new
        incident["pending"] = int(incident.get("pending", 0)) + total_new
        incident["last_round"] = now.get("round")
        incident["last_miss_ts"] = now_ts
        if not incident.get("open"):
            incident["open"] = True
            incident["last_summary_ts"] = now_ts
            latest = max(newly_confirmed, key=lambda item: item["slot"])
            when = latest.get("time_ms")
            formatted = (datetime.fromtimestamp(when / 1000, timezone.utc)
                         .strftime("%Y-%m-%d %H:%M") if type(when) is int else "—")
            messages.append(tr("confirmed_missed_slot", count=total_new, name=NAME, time=formatted))
            incident["pending"] = 0
    if (incident.get("open") and incident.get("pending", 0)
            and now_ts - incident.get("last_summary_ts", now_ts) >= 3600):
        messages.append(tr("missed_hourly", count=incident["pending"],
                           total=incident["total"]))
        incident["pending"] = 0
        incident["last_summary_ts"] = now_ts

    # An incident closes only after three observed healthy rounds, so a single
    # good attestation or one block is never announced as "successful signing".
    current_round = now.get("round")
    last_round = incident.get("last_round")
    lag = now.get("lag")
    if (incident.get("open") and not newly_confirmed
            and type(current_round) is int and type(last_round) is int
            and current_round >= last_round + 3
            and type(lag) is int and lag <= 1):
        if incident.get("pending"):
            messages.append(tr("missed_hourly", count=incident["pending"],
                               total=incident["total"]))
        messages.append(tr("missed_recovered", total=incident["total"]))
        incident = {}
    now["missed_incident"] = incident
    return messages


def notify_changes(old, now):
    """Compare states; store debouncing counters on *now* before it is persisted."""
    changes = []
    # Heartwood suppresses old attestations entirely. Never infer health from
    # presence in /round/validators (that endpoint lists all seated validators).
    missing = bool(now.get("seated") and now.get("lag") is None)
    old_missing = bool(old.get("seated") and old.get("lag") is None)
    count = (int(old.get("missing_attestation_checks", 1 if old_missing else 0))
             + 1) if missing else 0
    now["missing_attestation_checks"] = min(count, 100000)
    old_count = int(old.get("missing_attestation_checks", 1 if old_missing else 0))
    if missing and count >= 2 and old_count < 2:
        changes.append(tr("attestation_missing_alert"))
    if not missing and old_count >= 2 and now.get("lag") is not None and now["lag"] <= 1:
        changes.append(tr("lag_recovered"))
    if not missing and now.get("lag") is not None and now["lag"] > 2:
        if old.get("lag") is None or old["lag"] <= 2:
            changes.append(tr("lag_lost"))
    if (not missing and old.get("lag") is not None
            and old["lag"] > 2 and now.get("lag") is not None
            and now["lag"] <= 2):
        changes.append(tr("lag_recovered"))
    # Avoid alarming on a single sync fluctuation (two consecutive samples).
    if old.get("synced") != now["synced"]:
        now["sync_candidate"] = now["synced"]
        now["sync_candidate_count"] = 1
    else:
        now["sync_candidate"] = now["synced"]
        now["sync_candidate_count"] = min(int(old.get("sync_candidate_count", 1)) + 1, 10000)
    # Compare with last notified stable sync state, not a one-cycle observation.
    stable = old.get("stable_synced", old.get("synced"))
    unknown_alerted = bool(old.get("sync_unknown_alerted", False))
    if now["synced"] is None and now["sync_candidate_count"] >= 2 and not unknown_alerted:
        changes.append(tr("public_sync_unknown_alert" if PUBLIC_MODE else "sync_unknown_alert"))
        unknown_alerted = True
    if now["synced"] is not None and now["sync_candidate_count"] >= 2:
        if unknown_alerted:
            changes.append(tr(("public_sync_recovered" if now["synced"] else "public_sync_lost") if PUBLIC_MODE else ("sync_recovered" if now["synced"] else "sync_lost")))
        elif stable is not None and stable != now["synced"]:
            changes.append(tr(("public_sync_recovered" if now["synced"] else "public_sync_lost") if PUBLIC_MODE else ("sync_recovered" if now["synced"] else "sync_lost")))
        stable = now["synced"]
        unknown_alerted = False
    now["sync_unknown_alerted"] = unknown_alerted
    now["stable_synced"] = stable
    # Require two identical abnormal link readings before notifying, to avoid
    # transient socket/ss sampling errors.
    link_base = old.get("notified_forger", old.get("forger"))
    now["notified_forger"] = link_base
    if not PUBLIC_MODE and now.get("forger") is not None and now["forger"] != link_base:
        link_count = (int(old.get("link_candidate_count", 0)) + 1
                      if old.get("link_candidate") == now["forger"] else 1)
        now["link_candidate"] = now["forger"]
        now["link_candidate_count"] = link_count
        if link_count >= 2:
            changes.append(tr("link_recovered" if now["forger"] else "link_lost"))
            now["notified_forger"] = now["forger"]
            now["link_candidate_count"] = 0
    else:
        now["link_candidate_count"] = 0
        now["link_candidate"] = None
    baseline_rank = old.get("notified_rank", old.get("rank"))
    now["notified_rank"] = baseline_rank
    if old.get("seated") != now.get("seated"):
        changes.append(tr("seat_entered" if now["seated"] else "seat_left"))
    elif (isinstance(baseline_rank, int) and isinstance(now.get("rank"), int)
          and abs(now["rank"] - baseline_rank) >= 3):
        rank_count = (int(old.get("rank_candidate_count", 0)) + 1
                      if old.get("rank_candidate") == now["rank"] else 1)
        now["rank_candidate"] = now["rank"]
        now["rank_candidate_count"] = rank_count
        if rank_count >= 2:
            changes.append(tr("rank_changed", label=tr("rank_label"),
                              old=baseline_rank, new=now["rank"]))
            now["notified_rank"] = now["rank"]
            now["rank_candidate_count"] = 0
    else:
        now["rank_candidate"] = None
        now["rank_candidate_count"] = 0
    if old.get("status") != now.get("status"):
        changes.append(tr("rank_changed", label=tr("status_label"),
                          old=old.get("status", "—"), new=now.get("status", "—")))
    changes.extend(missed_slot_changes(old, now))
    return changes


def classify_error(exc):
    # Heartwood returns HTTP 404 with validator_not_found for an unknown name.
    # HTTPError is also URLError; handle it first to avoid blaming the relay.
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 404:
            try:
                raw = exc.read(8192).decode("utf-8", errors="replace")
                message = str(json.loads(raw).get("message", ""))
            except (OSError, ValueError, UnicodeError, AttributeError):
                message = ""
            if "validator_not_found" in message or "name_not_found" in message:
                return "validator_missing"
        return "check_failed"
    if isinstance(exc, ValueError) and "Validator not found" in str(exc):
        return "validator_missing"
    if (not PUBLIC_MODE and isinstance(exc, (ConnectionRefusedError, urllib.error.URLError,
                                              ConnectionError, TimeoutError))):
        return "relay_unreachable"
    return "check_failed"


def flush_outbox(path):
    """Persist acknowledgement after every successful Telegram send.

    A crash after Telegram accepts a message but before this save can still
    cause a duplicate on restart (Telegram provides no idempotency key).
    """
    state = safe_json(path)
    while state.get("_outbox"):
        send(state["_outbox"][0])
        state["_outbox"].pop(0)
        save_json(path, state)


def delivery_delay(exc):
    """Honor Telegram flood-control hints without trusting unbounded delays."""
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
        retry = None
        try:
            retry = int(exc.headers.get("Retry-After", "")) if exc.headers else None
        except (TypeError, ValueError):
            pass
        if retry is None:
            try:
                body = json.loads(exc.read(8192))
                retry = int(body.get("parameters", {}).get("retry_after", 60))
            except (OSError, ValueError, AttributeError, TypeError):
                retry = 60
        return max(CHECK_SECONDS, min(max(1, retry), 3600))
    return CHECK_SECONDS


def monitor():
    path = STATE_DIR / "status.json"
    error_path = STATE_DIR / "error.json"
    while True:
        # First deliver persisted messages: never overwrite an unfinished batch.
        try:
            with LOCK:
                flush_outbox(path)
        except Exception as exc:
            LOG.warning("Pending Telegram delivery failed: %s", type(exc).__name__)
            time.sleep(delivery_delay(exc))
            continue
        try:
            new = collect()
        except Exception as exc:
            LOG.warning("status collection failed: %s", type(exc).__name__)
            with LOCK:
                kind = classify_error(exc)
                previous_error = safe_json(error_path).get("kind")
                if previous_error != kind:
                    try:
                        send(tr(kind))
                        save_json(error_path, {"kind": kind})
                    except Exception:
                        LOG.warning("Telegram delivery failed while reporting a collection error")
            time.sleep(CHECK_SECONDS)
            continue

        try:
            with LOCK:
                old = safe_json(path)
                had_error = error_path.exists()
                messages = [tr("api_recovered")] if had_error else []
                if not old:
                    if new.get("seated") and new.get("lag") is None:
                        new["missing_attestation_checks"] = 1
                    # Do not generate alerts for missed slots preceding installation.
                    missed_slot_changes({}, new)
                    messages.append(tr("monitor_start", status=status_text(new)))
                else:
                    messages.extend(notify_changes(old, new))
                # State and its notifications are committed in one atomic file.
                new["_outbox"] = messages
                save_json(path, new)
                if had_error:
                    error_path.unlink(missing_ok=True)
                flush_outbox(path)
        except Exception as exc:
            LOG.warning("Telegram delivery/state persistence error: %s", type(exc).__name__)
            time.sleep(delivery_delay(exc))
            continue
        time.sleep(CHECK_SECONDS)


def checked_collect():
    """Report collection errors with specific guidance for interactive commands."""
    try:
        return collect()
    except Exception as exc:
        LOG.warning("interactive collection failed: %s", type(exc).__name__)
        send(tr(classify_error(exc)))
        return None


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
        result = checked_collect()
        if result is not None:
            send(status_text(result))
    elif text in (BUTTONS["ru"][2], BUTTONS["en"][2], "/blocks"):
        result = checked_collect()
        if result is not None:
            send(blocks_text(result))
    elif text in (BUTTONS["ru"][3], BUTTONS["en"][3], "/help"):
        send(tr("help"))
    elif text in (BUTTONS["ru"][4], BUTTONS["en"][4], "/problems"):
        send(problem_text())
    elif text in (BUTTONS["ru"][5], BUTTONS["en"][5], "/report"):
        result = checked_collect()
        if result is not None:
            send(report_text(result))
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
