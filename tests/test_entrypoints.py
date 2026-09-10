import runpy
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest


def test_bus_entrypoint_awaits_request(monkeypatch, capsys):
    response = httpx.Response(
        200,
        json={"success": True, "data": []},
        request=httpx.Request("POST", "https://example.com"),
    )
    client = AsyncMock()
    client.post.return_value = response
    client.__aenter__.return_value = client
    monkeypatch.setattr(httpx, "AsyncClient", MagicMock(return_value=client))
    runpy.run_path(str(Path("tracker/avtoticket.py")), run_name="__main__")
    client.post.assert_awaited_once()
    assert "0" in capsys.readouterr().out


async def test_bot_polling_failure_propagates_and_closes_resources(monkeypatch):
    from bot import main

    dispatcher = MagicMock()
    dispatcher.start_polling = AsyncMock(side_effect=RuntimeError("polling failed"))
    close = AsyncMock()
    monkeypatch.setattr(main, "Dispatcher", MagicMock(return_value=dispatcher))
    monkeypatch.setattr(main.bot.session, "close", close)
    with pytest.raises(RuntimeError, match="polling failed"):
        await main.main()
    close.assert_awaited()


async def test_worker_failure_propagates_and_closes_resources(monkeypatch):
    from tracker import main

    monkeypatch.setattr(
        main, "start_scheduler", AsyncMock(side_effect=RuntimeError("worker failed"))
    )
    close = AsyncMock()
    dispose = AsyncMock()
    monkeypatch.setattr(main.bot.session, "close", close)
    monkeypatch.setattr(main, "engine", MagicMock(dispose=dispose))
    with pytest.raises(RuntimeError, match="worker failed"):
        await main.main()
    close.assert_awaited_once()
    dispose.assert_awaited_once()
