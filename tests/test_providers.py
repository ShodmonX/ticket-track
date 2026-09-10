from unittest.mock import AsyncMock, MagicMock

import httpx

from tracker import avtoticket, railway


async def test_railway_retries_and_reports_exhaustion(monkeypatch):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.get.side_effect = httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "AsyncClient", MagicMock(return_value=client))
    sleep = AsyncMock()
    alert = AsyncMock()
    monkeypatch.setattr(railway.asyncio, "sleep", sleep)
    monkeypatch.setattr(railway, "send_admin_alert", alert)
    assert await railway.fast_ticket_track("2099-01-01", "1", "2") is None
    assert client.get.await_count == 3
    assert [call.args[0] for call in sleep.await_args_list] == [2, 4, 8]
    alert.assert_awaited_once()


async def test_bus_failure_is_not_an_empty_success(monkeypatch):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.return_value = httpx.Response(
        200,
        json={"success": False, "data": []},
        request=httpx.Request("POST", "https://example.com"),
    )
    monkeypatch.setattr(httpx, "AsyncClient", MagicMock(return_value=client))
    assert await avtoticket.fetch_avtoticket_trips("2099-01-01", 1, 2) is None


async def test_admin_alert_does_not_log_bot_token(monkeypatch, caplog):
    original = httpx.AsyncClient
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"ok": True})
    )
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: original(transport=transport, **kwargs)
    )
    # Also stub Aiogram's transport, so this regression remains offline after the fix.
    from aiogram import Bot

    monkeypatch.setattr(Bot, "send_message", AsyncMock())
    with caplog.at_level("INFO"):
        await railway.send_admin_alert("Test only")
    assert railway.settings.BOT_TOKEN not in caplog.text
