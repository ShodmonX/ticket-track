from unittest.mock import AsyncMock
from datetime import datetime, timezone

import pytest
from aiogram.types import CallbackQuery, User as TelegramUser
from aiogram.types import Message, Chat
from aiogram.methods import EditMessageText
from sqlalchemy import select

from shared.models import Subscription, SubscriptionState, User
from tracker import scheduler


async def test_back_to_menu_uses_a_new_message_for_reply_keyboard(monkeypatch):
    from bot.handlers import tracking

    monkeypatch.setattr(tracking, "get_user_lang", AsyncMock(return_value="en"))
    message = Message(
        message_id=1, date=datetime.now(timezone.utc), chat=Chat(id=1, type="private")
    )
    callback = CallbackQuery(
        id="test",
        from_user=TelegramUser(id=1, is_bot=False, first_name="Test"),
        chat_instance="test",
        data="track:back_to_menu",
        message=message,
    )

    async def edit_text(self, text, **kwargs):
        return EditMessageText(text=text, **kwargs)

    answer = AsyncMock()
    monkeypatch.setattr(Message, "edit_text", edit_text)
    monkeypatch.setattr(Message, "answer", answer)
    monkeypatch.setattr(CallbackQuery, "answer", AsyncMock())
    await tracking.track_back_to_menu_callback(callback)
    answer.assert_awaited_once()
    assert answer.await_args.kwargs["reply_markup"].keyboard


def bus_state(seats):
    return {
        "trains": {},
        "buses": {
            "08:00_Test": {
                "dep_time": "08:00",
                "arr_time": "10:00",
                "carrier": "Test",
                "seats": seats,
                "price": 100000,
            }
        },
    }


def test_train_normalization_and_class_disappearance():
    response = {
        "data": {
            "directions": {
                "forward": {
                    "trains": [
                        {
                            "number": "001",
                            "departureDate": "2099-01-01 08:00",
                            "arrivalDate": "2099-01-01 10:00",
                            "brand": "Test",
                            "cars": [
                                {
                                    "type": "Coupe",
                                    "tariffs": [
                                        {
                                            "classServiceType": "2A",
                                            "freeSeats": 3,
                                            "tariff": "100000",
                                        }
                                    ],
                                }
                            ],
                        }
                    ]
                }
            }
        }
    }
    trains = scheduler.parse_train_data(response)
    state = {"trains": trains, "buses": {}}
    empty = {"trains": {}, "buses": {}}
    assert trains["001_08:00"]["seats"]["Coupe_2A"]["seats"] == 3
    assert scheduler.compare_states(state, state, "en") == ([], [], [])
    assert list(map(bool, scheduler.compare_states(empty, state, "en"))) == [
        True,
        False,
        False,
    ]
    assert list(map(bool, scheduler.compare_states(state, empty, "en"))) == [
        False,
        False,
        True,
    ]


@pytest.mark.parametrize("lang", ["uz", "ru", "en"])
def test_state_changes_and_unchanged_silence(lang):
    empty = {"trains": {}, "buses": {}}
    assert scheduler.compare_states(bus_state(5), bus_state(5), lang) == ([], [], [])
    assert list(map(bool, scheduler.compare_states(empty, bus_state(5), lang))) == [
        True,
        False,
        False,
    ]
    assert list(
        map(bool, scheduler.compare_states(bus_state(5), bus_state(2), lang))
    ) == [False, True, False]
    assert list(map(bool, scheduler.compare_states(bus_state(2), empty, lang))) == [
        False,
        False,
        True,
    ]


async def seed(sessions, last_state=None):
    async with sessions() as session:
        user = User(telegram_id=1, chat_id=1, first_name="Test", language_code="en")
        sub = Subscription(
            user=user,
            origin_name="A",
            destination_name="B",
            date="2099-01-01",
            transport_type="bus",
            bus_dep_id="1",
            bus_arv_id="2",
        )
        sub.state = SubscriptionState(last_state=last_state)
        session.add(sub)
        await session.commit()
        return sub.id


@pytest.mark.parametrize(
    "handler_name,action",
    [
        ("track_detail_callback", "detail"),
        ("track_pause_callback", "pause"),
        ("track_resume_callback", "restore"),
        ("track_delete_callback", "delete"),
        ("track_permanent_delete_callback", "permdelete"),
        ("track_check_callback", "check"),
    ],
)
async def test_callbacks_cannot_access_another_users_subscription(
    sessions, monkeypatch, handler_name, action
):
    from bot.handlers import tracking

    sub_id = await seed(sessions)
    monkeypatch.setattr(tracking, "async_session", sessions)
    monkeypatch.setattr(tracking.redis_client, "ttl", AsyncMock(return_value=-2))
    monkeypatch.setattr(tracking.redis_client, "set", AsyncMock())
    callback = CallbackQuery(
        id="test",
        from_user=TelegramUser(id=2, is_bot=False, first_name="Other"),
        chat_instance="test",
        data=f"track:{action}:{sub_id}",
    )
    monkeypatch.setattr(CallbackQuery, "answer", AsyncMock())
    queries = []
    from sqlalchemy import event

    engine = sessions.kw["bind"]
    event.listen(
        engine.sync_engine,
        "before_cursor_execute",
        lambda conn, cursor, statement, parameters, context, many: queries.append(
            statement
        ),
    )
    await getattr(tracking, handler_name)(callback)
    target_queries = [q for q in queries if "WHERE subscriptions.id" in q]
    assert target_queries and all(
        "subscriptions.user_id" in q.split("WHERE", 1)[1] for q in target_queries
    )
    async with sessions() as session:
        sub = await session.get(Subscription, sub_id)
        assert sub is not None and sub.is_active


async def test_grouped_polling_baseline_failure_and_changed_notification(
    sessions, monkeypatch
):
    first = await seed(sessions)
    async with sessions() as session:
        sub = Subscription(
            user_id=1,
            origin_name="A",
            destination_name="B",
            date="2099-01-01",
            transport_type="bus",
            bus_dep_id="1",
            bus_arv_id="2",
        )
        sub.state = SubscriptionState()
        session.add(sub)
        await session.commit()
    monkeypatch.setattr(scheduler, "async_session", sessions)
    payload = {
        "success": True,
        "data": [
            {
                "trips": [
                    {
                        "departure_at": "2099-01-01 08:00",
                        "arrive_at": "2099-01-01 10:00",
                        "seats": 5,
                        "sold_seats": 0,
                        "price": 100000,
                        "transporter_name": "Test",
                    }
                ]
            }
        ],
    }
    fetch = AsyncMock(return_value=payload)
    send = AsyncMock()
    monkeypatch.setattr(scheduler, "fetch_avtoticket_trips", fetch)
    monkeypatch.setattr(scheduler.bot, "send_message", send)
    await scheduler.check_all_active_subscriptions()
    fetch.assert_awaited_once()
    send.assert_not_awaited()
    await scheduler.check_all_active_subscriptions()
    send.assert_not_awaited()
    fetch.return_value = None
    await scheduler.check_all_active_subscriptions()
    send.assert_not_awaited()
    async with sessions() as session:
        record = await session.scalar(
            select(SubscriptionState).where(SubscriptionState.subscription_id == first)
        )
        assert record.last_state == bus_state(5)
    fetch.return_value = payload
    payload["data"][0]["trips"][0]["sold_seats"] = 3
    await scheduler.check_all_active_subscriptions()
    assert send.await_count == 2
    async with sessions() as session:
        record = await session.get(SubscriptionState, first)
        assert record.last_state == bus_state(2)
