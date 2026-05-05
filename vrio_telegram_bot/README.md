# VRIO Telegram Bot

Simple Telegram bot that fetches VRIO order details with:

- order ID
- order price
- campaign ID
- tracking parameters (`tracking1` through `tracking20`)

## Commands

- `/start` shows usage
- `/help` shows usage
- `/order <vrio_order_id>` fetches the VRIO order summary

## Setup

1. Create or activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Credentials are loaded from `.env`.

Optional:

- Set `TELEGRAM_ALLOWED_CHAT_IDS` to a comma-separated list of Telegram chat IDs if you want to restrict who can query the bot.

## Run

```bash
python main.py
```

## Notes

- The bot uses long polling, so you do not need to configure a webhook.
- VRIO order lookup is based on `GET /orders/{order_id}`.
- The client requests `with=order_offers` and then extracts price and tracking values from the response payload.

## References

- VRIO API Reference: https://docs.vrio.com/reference/orders_id
- VRIO Tracking Variables: https://docs.vrio.com/docs/tracking-variables

