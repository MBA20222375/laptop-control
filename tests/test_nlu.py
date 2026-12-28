from app import nlu


def test_normalize_strips_diacritics_and_unifies():
    assert nlu.normalize("صورةُ الشَّاشة") == "صوره الشاشه"
    assert nlu.normalize("إفتح  كروم") == "افتح كروم"


def test_screenshot_phrases():
    for text in ["صورة الشاشة", "خد سكرين شوت", "screenshot", "صور الشاشة"]:
        assert nlu.rules_interpret(text)["action"] == "screenshot"


def test_lock_vs_shutdown():
    assert nlu.rules_interpret("اقفل الشاشة")["action"] == "lock"
    assert nlu.rules_interpret("اقفل الجهاز")["action"] == "shutdown"
    assert nlu.rules_interpret("اطفي اللابتوب")["action"] == "shutdown"


def test_open_and_close_app():
    opened = nlu.rules_interpret("افتح كروم")
    assert opened["action"] == "open_app"
    assert opened["args"]["name"] == "كروم"
    closed = nlu.rules_interpret("اقفل كروم")
    assert closed["action"] == "close_app"
    assert closed["args"]["name"] == "كروم"


def test_path_and_folder_extraction():
    assert nlu.rules_interpret("وريني الملفات في C:\\Users\\me\\Desktop")["args"]["path"] == "c:\\users\\me\\desktop"
    assert nlu.rules_interpret("رتب التنزيلات")["args"]["path"] == "downloads"


def test_unknown_phrase():
    assert nlu.rules_interpret("اعمل ايه في الحياة")["action"] in ("unknown", "help")


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append({"url": url, "json": json})
        return self.responses.pop(0)


def test_gemini_parses_action():
    payload = {
        "candidates": [{"content": {"parts": [{"text": '{"action": "open_app", "name": "chrome"}'}]}}]
    }
    session = FakeSession([FakeResponse(200, payload)])
    result = nlu.gemini_interpret("افتحلي جوجل كروم", "key", session=session)
    assert result["action"] == "open_app"
    assert result["args"]["name"] == "chrome"
    assert "key=key" in session.calls[0]["url"]


def test_gemini_retries_next_model_on_404():
    payload = {"candidates": [{"content": {"parts": [{"text": '{"action": "screenshot"}'}]}}]}
    session = FakeSession([FakeResponse(404, {}), FakeResponse(200, payload)])
    result = nlu.gemini_interpret("شوف الشاشة", "key", model="dead-model", session=session)
    assert result["action"] == "screenshot"
    assert len(session.calls) == 2


def test_falls_back_to_rules_when_ai_fails():
    session = FakeSession([FakeResponse(500, {})])
    result = nlu.interpret("صورة الشاشة", api_key="key", session=session)
    assert result["action"] == "screenshot"
    assert result["source"] == "rules"
