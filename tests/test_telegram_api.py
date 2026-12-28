import pytest

from app.telegram_api import Telegram, TelegramError


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, data=None, files=None, timeout=None):
        self.calls.append({"url": url, "data": data, "timeout": timeout})
        return self.response


def test_send_message_posts_to_bot_url():
    session = FakeSession(FakeResponse(200, {"ok": True, "result": {"message_id": 5}}))
    telegram = Telegram("123:ABC", session=session)
    telegram.send_message(42, "أهلًا")
    assert session.calls[0]["url"] == "https://api.telegram.org/bot123:ABC/sendMessage"
    assert session.calls[0]["data"]["chat_id"] == 42


def test_error_payload_raises():
    session = FakeSession(FakeResponse(401, {"ok": False, "description": "Unauthorized"}))
    telegram = Telegram("bad", session=session)
    with pytest.raises(TelegramError) as info:
        telegram.get_me()
    assert "Unauthorized" in str(info.value)


def test_missing_token_raises():
    with pytest.raises(TelegramError):
        Telegram("").get_me()
