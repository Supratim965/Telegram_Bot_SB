from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any

import httpx


TRACKING_KEY_PATTERN = re.compile(r"^tracking([1-9]|1\d|20)$")
PRICE_FIELDS = (
    "ordertotal",
    "order_total",
    "total_price",
    "total_amount",
    "order_price",
    "order_subtotal",
    "subtotal",
    "total",
    "price",
    "amount",
)


class VrioApiError(RuntimeError):
    """Raised when a VRIO API request fails."""


@dataclass(slots=True)
class OrderSnapshot:
    order_id: str
    price: str | None
    campaign_id: str | None
    tracking: dict[str, str]
    raw_order: dict[str, Any]


class VrioClient:
    def __init__(self, api_key: str, base_url: str) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={
                "X-Api-Key": api_key,
                "Accept": "application/json",
            },
            timeout=20.0,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_order_snapshot(self, order_id: str) -> OrderSnapshot:
        order = await self._get_order(order_id)
        if _extract_order_price(order) is None:
            order_with_offers = await self._get_order(order_id, include_order_offers=True, optional=True)
            if order_with_offers is not None:
                order = order_with_offers

        order_identifier = str(order.get("order_id") or order_id)

        return OrderSnapshot(
            order_id=order_identifier,
            price=_extract_order_price(order),
            campaign_id=_as_string(order.get("campaign_id")),
            tracking=_extract_tracking(order),
            raw_order=order,
        )

    async def _get_order(
        self,
        order_id: str,
        *,
        include_order_offers: bool = False,
        optional: bool = False,
    ) -> dict[str, Any] | None:
        try:
            response = await self._client.get(
                f"/orders/{order_id}",
                params={"with": "order_offers"} if include_order_offers else None,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code == 404:
                raise VrioApiError(f"VRIO order {order_id} was not found.") from exc

            if optional and status_code == 403:
                return None

            message = _extract_error_message(exc.response)
            raise VrioApiError(f"VRIO API returned {status_code}: {message}") from exc
        except httpx.HTTPError as exc:
            raise VrioApiError(f"VRIO request failed: {exc}") from exc

        payload = response.json()
        return _unwrap_order_payload(payload)


def _unwrap_order_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise VrioApiError("VRIO returned an unexpected response format.")

    if "order_id" in payload:
        return payload

    for key in ("order", "data", "result"):
        nested = payload.get(key)
        if isinstance(nested, dict) and ("order_id" in nested or "campaign_id" in nested):
            return nested

    return payload


def _extract_tracking(order: dict[str, Any]) -> dict[str, str]:
    tracking: dict[str, str] = {}
    for key, value in order.items():
        if value is None:
            continue
        if TRACKING_KEY_PATTERN.match(key):
            tracking[key] = str(value)
    return dict(sorted(tracking.items(), key=lambda item: int(item[0].replace("tracking", ""))))


def _extract_order_price(order: dict[str, Any]) -> str | None:
    for field in PRICE_FIELDS:
        value = order.get(field)
        normalized = _normalize_money(value)
        if normalized is not None:
            return normalized

    totals = order.get("totals")
    if isinstance(totals, dict):
        for field in PRICE_FIELDS:
            normalized = _normalize_money(totals.get(field))
            if normalized is not None:
                return normalized

    order_offers = order.get("order_offers")
    if isinstance(order_offers, list):
        total = Decimal("0")
        found_price = False

        for offer in order_offers:
            if not isinstance(offer, dict):
                continue

            price_value = None
            for field in ("order_offer_price", "price", "offer_price", "line_total"):
                normalized = _normalize_money(offer.get(field))
                if normalized is not None:
                    price_value = Decimal(normalized)
                    break

            if price_value is None:
                continue

            quantity = _normalize_quantity(
                offer.get("order_offer_quantity", offer.get("quantity", 1))
            )
            total += price_value * quantity
            found_price = True

        if found_price:
            return _decimal_to_money(total)

    return None


def _normalize_quantity(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 1))
    except (InvalidOperation, ValueError):
        return Decimal("1")


def _normalize_money(value: Any) -> str | None:
    if value is None or value == "":
        return None

    try:
        cleaned = str(value).replace(",", "").replace("$", "").strip()
        decimal_value = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None

    return _decimal_to_money(decimal_value)


def _decimal_to_money(value: Decimal) -> str:
    quantized = value.quantize(Decimal("0.01"))
    return f"{quantized}"


def _as_string(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def _extract_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or "Unknown error"

    if isinstance(payload, dict):
        for key in ("message", "error", "detail"):
            value = payload.get(key)
            if value:
                return str(value)

    return str(payload)
