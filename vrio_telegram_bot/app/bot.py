from __future__ import annotations

import html
import logging
from typing import Final

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes

from app.config import Settings, load_settings
from app.vrio import OrderSnapshot, VrioApiError, VrioClient


LOGGER: Final = logging.getLogger(__name__)
USAGE_TEXT: Final = (
    "Use <code>/order &lt;vrio_order_id&gt;</code> to fetch a VRIO order.\n"
    "Example: <code>/order 123456</code>"
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _is_allowed(update, context):
        return

    if update.effective_message:
        await update.effective_message.reply_html(USAGE_TEXT)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start_command(update, context)


async def order_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _is_allowed(update, context):
        return

    message = update.effective_message
    if message is None:
        return

    if not context.args:
        await message.reply_html(USAGE_TEXT)
        return

    order_id = context.args[0].strip()
    if not order_id:
        await message.reply_html(USAGE_TEXT)
        return

    await context.bot.send_chat_action(chat_id=message.chat_id, action=ChatAction.TYPING)

    vrio_client: VrioClient = context.application.bot_data["vrio_client"]
    try:
        snapshot = await vrio_client.get_order_snapshot(order_id)
    except VrioApiError as exc:
        await message.reply_text(str(exc))
        return

    await message.reply_text(
        format_order_snapshot(snapshot),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


def format_order_snapshot(snapshot: OrderSnapshot) -> str:
    lines = [
        "<b>VRIO order details</b>",
        f"<b>Order ID:</b> <code>{html.escape(snapshot.order_id)}</code>",
        f"<b>Price:</b> <code>{html.escape(snapshot.price or 'Not found')}</code>",
        f"<b>Campaign ID:</b> <code>{html.escape(snapshot.campaign_id or 'Not found')}</code>",
    ]

    if snapshot.tracking:
        lines.append("<b>Tracking parameters:</b>")
        for key, value in snapshot.tracking.items():
            lines.append(f"<code>{html.escape(key)}</code>: {html.escape(value)}")
    else:
        lines.append("<b>Tracking parameters:</b> none returned by VRIO")

    return "\n".join(lines)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    LOGGER.exception("Unhandled Telegram bot error", exc_info=context.error)

    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text("Unexpected error while processing the request.")


async def post_init(application: Application) -> None:
    LOGGER.info("Telegram bot started.")


async def post_shutdown(application: Application) -> None:
    vrio_client: VrioClient | None = application.bot_data.get("vrio_client")
    if vrio_client is not None:
        await vrio_client.aclose()


async def _is_allowed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    settings: Settings = context.application.bot_data["settings"]
    allowed_chat_ids = settings.telegram_allowed_chat_ids

    if not allowed_chat_ids:
        return True

    chat = update.effective_chat
    if chat and chat.id in allowed_chat_ids:
        return True

    if update.effective_message:
        await update.effective_message.reply_text("This chat is not allowed to use the bot.")
    return False


def run_bot() -> None:
    logging.basicConfig(
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        level=logging.INFO,
    )

    settings = load_settings()
    vrio_client = VrioClient(
        api_key=settings.vrio_api_key,
        base_url=settings.vrio_api_base_url,
    )

    application = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    application.bot_data["settings"] = settings
    application.bot_data["vrio_client"] = vrio_client

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("order", order_command))
    application.add_error_handler(error_handler)

    application.run_polling(drop_pending_updates=True)
