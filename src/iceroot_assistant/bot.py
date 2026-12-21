from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from functools import wraps

from aiogram import Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .api import IceRootAPI, IceRootAPIError
from .config import Settings
from .db import Database
from .formatters import format_network, format_validator, troot, validator_state
from .i18n import tr


class RateLimiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.events: dict[int, deque[float]] = defaultdict(deque)

    def allow(self, user_id: int) -> bool:
        now = time.monotonic()
        bucket = self.events[user_id]
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True


def build_router(api: IceRootAPI, db: Database, settings: Settings) -> Router:
    router = Router()
    limiter = RateLimiter(settings.commands_per_minute)

    async def language(message: Message) -> str:
        return await db.language(message.from_user.id)

    async def menu(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [
                    KeyboardButton(text=tr(lang, "button_status")),
                    KeyboardButton(text=tr(lang, "button_network")),
                ],
                [
                    KeyboardButton(text=tr(lang, "button_top")),
                    KeyboardButton(text=tr(lang, "button_list")),
                ],
                [
                    KeyboardButton(text=tr(lang, "button_problems")),
                    KeyboardButton(text=tr(lang, "button_language")),
                ],
            ],
            resize_keyboard=True,
            is_persistent=True,
        )

    def guarded(
        handler: Callable[..., Awaitable[None]],
    ) -> Callable[..., Awaitable[None]]:
        @wraps(handler)
        async def wrapped(message: Message, *args, **kwargs) -> None:
            if not message.from_user or not limiter.allow(message.from_user.id):
                return
            await handler(message, *args, **kwargs)

        return wrapped

    @router.message(CommandStart())
    @guarded
    async def start(message: Message) -> None:
        await db.ensure_user(message.from_user.id)
        lang = await language(message)
        await message.answer(tr(lang, "welcome"), reply_markup=await menu(lang))

    @router.message(Command("help"))
    @guarded
    async def help_command(message: Message) -> None:
        await message.answer(tr(await language(message), "help"))

    async def language_choice(message: Message) -> None:
        builder = InlineKeyboardBuilder()
        builder.button(text="Русский", callback_data="lang:ru")
        builder.button(text="English", callback_data="lang:en")
        await message.answer(
            tr(await language(message), "choose_language"),
            reply_markup=builder.as_markup(),
        )

    router.message.register(guarded(language_choice), Command("language"))
    router.message.register(
        guarded(language_choice), F.text.in_({"🌍 Language", "🌍 Язык"})
    )

    @router.callback_query(F.data.startswith("lang:"))
    async def language_callback(callback: CallbackQuery) -> None:
        if not limiter.allow(callback.from_user.id):
            await callback.answer()
            return
        selected = callback.data.split(":", 1)[1]
        if selected not in {"ru", "en"}:
            await callback.answer()
            return
        await db.set_language(callback.from_user.id, selected)
        await callback.answer()
        if callback.message:
            await callback.message.answer(
                tr(selected, "language_saved"), reply_markup=await menu(selected)
            )

    @router.message(Command("watch"))
    @guarded
    async def watch(message: Message, command: CommandObject) -> None:
        lang = await language(message)
        identifier = (command.args or "").strip()
        if not identifier or len(identifier) > 100:
            await message.answer(tr(lang, "watch_usage"))
            return
        try:
            reply = await api.validator(identifier)
            item = reply.get("validator") or {}
            name, address = str(item.get("name") or ""), str(item.get("address") or "")
            if not name or not address:
                raise IceRootAPIError("not_found")
            added = await db.add_watch(
                message.from_user.id, name, address, settings.max_watches_per_user
            )
            await message.answer(
                tr(lang, "watch_added", name=name) if added else tr(lang, "watch_limit")
            )
        except IceRootAPIError:
            await message.answer(tr(lang, "not_found"))

    @router.message(Command("unwatch"))
    @guarded
    async def unwatch(message: Message, command: CommandObject) -> None:
        lang = await language(message)
        identifier = (command.args or "").strip()
        if not identifier:
            await message.answer(tr(lang, "unwatch_usage"))
            return
        removed = await db.remove_watch(message.from_user.id, identifier)
        await message.answer(tr(lang, "watch_removed" if removed else "watch_missing"))

    async def list_watches(message: Message) -> None:
        lang = await language(message)
        items = await db.watches(message.from_user.id)
        if not items:
            await message.answer(tr(lang, "empty_list"))
            return
        lines = [tr(lang, "list_title")]
        lines.extend(
            f"• {item['validator_name']} — {item['validator_address']}"
            for item in items
        )
        await message.answer("\n".join(lines))

    router.message.register(guarded(list_watches), Command("list"))
    router.message.register(
        guarded(list_watches), F.text.in_({"👁 My validators", "👁 Мои валидаторы"})
    )

    async def status_for(message: Message, identifier: str | None = None) -> None:
        lang = await language(message)
        if not identifier:
            items = await db.watches(message.from_user.id)
            identifier = items[0]["validator_key"] if len(items) == 1 else None
        if not identifier:
            await message.answer(tr(lang, "status_usage"))
            return
        try:
            network = await api.network_status()
            round_value = int((network.get("metadata") or {}).get("round") or 0)
            state = validator_state(await api.validator(identifier), round_value)
            await message.answer(format_validator(lang, state))
        except IceRootAPIError:
            await message.answer(tr(lang, "api_error"))

    @router.message(Command("status"))
    @guarded
    async def status_command(message: Message, command: CommandObject) -> None:
        await status_for(message, (command.args or "").strip() or None)

    router.message.register(guarded(status_for), F.text.in_({"🌲 Status", "🌲 Статус"}))

    async def network(message: Message) -> None:
        lang = await language(message)
        try:
            await message.answer(format_network(lang, await api.network_status()))
        except IceRootAPIError:
            await message.answer(tr(lang, "api_error"))

    router.message.register(guarded(network), Command("network"))
    router.message.register(guarded(network), F.text.in_({"🌐 Network", "🌐 Сеть"}))

    @router.message(Command("health"))
    @guarded
    async def health(message: Message) -> None:
        lang = await language(message)
        try:
            network_reply = await api.network_status()
            round_value = int((network_reply.get("metadata") or {}).get("round") or 0)
            items = await db.watches(message.from_user.id)
            lines = [
                tr(lang, "health_title", network=format_network(lang, network_reply))
            ]
            if not items:
                lines.append(tr(lang, "empty_list"))
            for item in items:
                state = validator_state(
                    await api.validator(item["validator_key"]), round_value
                )
                lines.append(tr(lang, "health_line", **state))
            await message.answer("\n".join(lines))
        except IceRootAPIError:
            await message.answer(tr(lang, "api_error"))

    async def top(message: Message) -> None:
        lang = await language(message)
        try:
            reply = await api.validator_list(100)
            validators = sorted(
                reply.get("validators") or [],
                key=lambda x: int((x.get("ranking") or {}).get("rank") or 9999),
            )[:53]
            lines = [tr(lang, "top_title", count=len(validators))]
            for item in validators:
                ranking = item.get("ranking") or {}
                lines.append(
                    tr(
                        lang,
                        "top_line",
                        rank=ranking.get("rank", "—"),
                        name=item.get("name", "—"),
                        weight=troot(ranking.get("vote_weight")),
                        voters=ranking.get("voters", "—"),
                    )
                )
            chunks = [lines[i : i + 25] for i in range(0, len(lines), 25)]
            for chunk in chunks:
                await message.answer("\n".join(chunk))
        except IceRootAPIError:
            await message.answer(tr(lang, "api_error"))

    router.message.register(guarded(top), Command("top"))
    router.message.register(guarded(top), F.text.in_({"🏆 Top-53"}))

    async def problems(message: Message) -> None:
        await message.answer(tr(await language(message), "problem_guide"))

    router.message.register(guarded(problems), Command("problems"))
    router.message.register(
        guarded(problems), F.text.in_({"🧰 Problems", "🧰 Поломки"})
    )

    @router.message(Command("local"))
    @guarded
    async def local_probe_info(message: Message) -> None:
        await message.answer(tr(await language(message), "local_info"))

    @router.message(Command("id"))
    @guarded
    async def telegram_id(message: Message) -> None:
        await message.answer(
            tr(await language(message), "your_id", id=message.from_user.id)
        )

    @router.message(Command("delete_me"))
    @guarded
    async def delete_me(message: Message) -> None:
        lang = await language(message)
        await db.delete_user(message.from_user.id)
        await message.answer(tr(lang, "deleted"))

    return router


def build_dispatcher(api: IceRootAPI, db: Database, settings: Settings) -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router(api, db, settings))
    return dispatcher
