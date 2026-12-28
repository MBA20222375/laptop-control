from app.router import Router


class FakeTelegram:
    def __init__(self):
        self.messages = []
        self.photos = []
        self.callbacks = []
        self.edits = []

    def send_message(self, chat_id, text, reply_markup=None):
        self.messages.append({"chat_id": chat_id, "text": text, "markup": reply_markup})

    def send_photo(self, chat_id, path, caption=None):
        self.photos.append({"chat_id": chat_id, "path": path, "caption": caption})

    def answer_callback_query(self, callback_id, text=None):
        self.callbacks.append({"id": callback_id, "text": text})

    def edit_message_reply_markup(self, chat_id, message_id):
        self.edits.append((chat_id, message_id))


class FakeActions:
    def screenshot(self, **kwargs):
        return {"text": "صورة", "photo": "/tmp/x.jpg"}

    def shutdown(self, confirm=False, **kwargs):
        if not confirm:
            return {"text": "هقفل الجهاز", "preview": True}
        return {"text": "قفلت"}

    def sysinfo(self, **kwargs):
        return {"text": "بطارية 80%"}

    def help(self, **kwargs):
        return {"text": "قائمة الأوامر"}


def owner_message(text, user=7, chat_type="private"):
    return {
        "message": {
            "message_id": 10,
            "from": {"id": user},
            "chat": {"id": user, "type": chat_type},
            "text": text,
        }
    }


def make(owner=7, confirm=True, clock=lambda: 1000.0):
    tg = FakeTelegram()
    actions = FakeActions()
    config = {"owner_id": owner, "confirm_destructive": confirm, "gemini_key": ""}
    return Router(config, tg, actions, clock=clock), tg, actions


def test_ignores_strangers():
    router, tg, actions = make()
    router.handle_update(owner_message("صورة الشاشة", user=999))
    assert tg.messages == [] and tg.photos == []


def test_stranger_shutdown_ignored():
    router, tg, actions = make()
    router.handle_update(owner_message("اقفل الجهاز", user=999))
    assert tg.messages == []


def test_answers_with_id_when_no_owner():
    router, tg, actions = make(owner=0)
    router.handle_update(owner_message("صورة الشاشة", user=555))
    assert "555" in tg.messages[0]["text"]


def test_sends_photo():
    router, tg, actions = make()
    router.handle_update(owner_message("صورة الشاشة"))
    assert tg.photos and tg.photos[0]["path"] == "/tmp/x.jpg"


def test_destructive_needs_confirmation_then_runs():
    router, tg, actions = make()
    router.handle_update(owner_message("اقفل الجهاز"))
    assert tg.messages[-1]["markup"]["inline_keyboard"]
    token = tg.messages[-1]["markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    router.handle_update(
        {"callback_query": {"id": "cb1", "from": {"id": 7}, "data": "ok:" + token, "message": {"message_id": 11, "chat": {"id": 7}}}}
    )
    assert any("قفلت" in m["text"] for m in tg.messages)


def test_cancel_does_nothing():
    router, tg, actions = make()
    router.handle_update(owner_message("اقفل الجهاز"))
    token = tg.messages[-1]["markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    router.handle_update(
        {"callback_query": {"id": "cb2", "from": {"id": 7}, "data": "no:" + token, "message": {"message_id": 11, "chat": {"id": 7}}}}
    )
    assert not any("قفلت" in m["text"] for m in tg.messages)


def test_stranger_cannot_confirm():
    router, tg, actions = make()
    router.handle_update(owner_message("اقفل الجهاز"))
    token = tg.messages[-1]["markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    router.handle_update(
        {"callback_query": {"id": "cb3", "from": {"id": 999}, "data": "ok:" + token, "message": {"message_id": 11, "chat": {"id": 999}}}}
    )
    assert not any("قفلت" in m["text"] for m in tg.messages)


def test_expired_confirmation_ignored():
    now = [1000.0]
    router, tg, actions = make(clock=lambda: now[0])
    router.handle_update(owner_message("اقفل الجهاز"))
    token = tg.messages[-1]["markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    now[0] += 400
    router.handle_update(
        {"callback_query": {"id": "cb4", "from": {"id": 7}, "data": "ok:" + token, "message": {"message_id": 11, "chat": {"id": 7}}}}
    )
    assert not any("قفلت" in m["text"] for m in tg.messages)


def test_group_chat_refused():
    router, tg, actions = make()
    router.handle_update(owner_message("صورة الشاشة", chat_type="group"))
    assert tg.photos == []
    assert "الجروبات" in tg.messages[0]["text"]


def test_help_for_unknown():
    router, tg, actions = make()
    router.handle_update(owner_message("كلام ملوش لازمة"))
    assert "قائمة الأوامر" in tg.messages[-1]["text"]
