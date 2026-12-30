import pytest

from app import nlu
from app.actions import ActionError, Actions
from app.config import Config


def enabled_actions(monkeypatch):
    """Actions مفعّل فيها التحكم، والنظام متظاهر إنه ويندوز، من غير أي إدخال حقيقي."""
    from app import input_control

    calls = {"move": [], "click": [], "scroll": [], "type": [], "press": []}
    monkeypatch.setattr("app.actions.IS_WINDOWS", True)
    monkeypatch.setattr(input_control, "move", lambda dx=0, dy=0: calls["move"].append((dx, dy)))
    monkeypatch.setattr(input_control, "click", lambda button="left", count=1: calls["click"].append((button, count)))
    monkeypatch.setattr(input_control, "scroll", lambda amount=3: calls["scroll"].append(amount))
    monkeypatch.setattr(input_control, "type_text", lambda text: calls["type"].append(text))
    monkeypatch.setattr(input_control, "press", lambda combo: calls["press"].append(combo))
    return Actions(config=Config({"allow_input_control": True})), calls


def test_input_control_is_off_by_default():
    actions = Actions()
    for call in (actions.mouse_move, actions.mouse_click, actions.mouse_scroll, actions.type_text, actions.press_keys):
        with pytest.raises(ActionError) as error:
            call()
        assert "مقفول" in str(error.value)


def test_input_control_off_when_config_says_false():
    actions = Actions(config=Config({"allow_input_control": False}))
    with pytest.raises(ActionError):
        actions.mouse_click()


def test_input_control_needs_windows(monkeypatch):
    monkeypatch.setattr("app.actions.IS_WINDOWS", False)
    actions = Actions(config=Config({"allow_input_control": True}))
    with pytest.raises(ActionError) as error:
        actions.mouse_click()
    assert "ويندوز" in str(error.value)


def test_mouse_move_passes_relative_steps(monkeypatch):
    actions, calls = enabled_actions(monkeypatch)
    result = actions.mouse_move(dx=200, dy=-50)
    assert calls["move"] == [(200, -50)]
    assert "200" in result["text"]


def test_mouse_move_rejects_empty_step(monkeypatch):
    actions, _calls = enabled_actions(monkeypatch)
    with pytest.raises(ActionError):
        actions.mouse_move()


def test_click_and_double_click(monkeypatch):
    actions, calls = enabled_actions(monkeypatch)
    actions.mouse_click()
    actions.mouse_click(button="right", count=2)
    assert calls["click"] == [("left", 1), ("right", 2)]


def test_scroll_direction(monkeypatch):
    actions, calls = enabled_actions(monkeypatch)
    actions.mouse_scroll(amount=-5)
    assert calls["scroll"] == [-5]
    assert "لتحت" in actions.mouse_scroll(amount=-2)["text"]
    assert "لفوق" in actions.mouse_scroll(amount=2)["text"]


def test_type_text_limits_and_sends(monkeypatch):
    actions, calls = enabled_actions(monkeypatch)
    result = actions.type_text(text="مرحبا")
    assert calls["type"] == ["مرحبا"]
    assert "5" in result["text"]
    with pytest.raises(ActionError):
        actions.type_text(text="   ")


def test_press_keys_sends_combo(monkeypatch):
    actions, calls = enabled_actions(monkeypatch)
    actions.press_keys(keys="ctrl+s")
    assert calls["press"] == ["ctrl+s"]
    with pytest.raises(ActionError):
        actions.press_keys(keys="")


def test_nlu_mouse_move_directions():
    right = nlu.rules_interpret("حرك الماوس 300 يمين")
    assert right["action"] == "mouse_move"
    assert right["args"] == {"dx": 300, "dy": 0}
    up = nlu.rules_interpret("حرك الماوس 100 فوق")
    assert up["args"] == {"dx": 0, "dy": -100}
    down = nlu.rules_interpret("انقل الماوس 40 تحت")
    assert down["args"] == {"dx": 0, "dy": 40}


def test_nlu_click_variants():
    assert nlu.rules_interpret("كليك")["args"] == {"button": "left", "count": 1}
    assert nlu.rules_interpret("كليك يمين")["args"] == {"button": "right", "count": 1}
    assert nlu.rules_interpret("دبل كليك")["args"] == {"button": "left", "count": 2}


def test_nlu_scroll():
    assert nlu.rules_interpret("سكرول لتحت 5")["args"] == {"amount": -5}
    assert nlu.rules_interpret("سكرول لفوق")["args"] == {"amount": 3}


def test_nlu_type_text_keeps_raw_text():
    intent = nlu.rules_interpret("اكتب Hello World بالعربي")
    assert intent["action"] == "type_text"
    assert intent["args"]["text"] == "Hello World بالعربي"


def test_nlu_press_keys_combos():
    assert nlu.rules_interpret("اضغط انتر")["args"] == {"keys": "enter"}
    assert nlu.rules_interpret("اضغط ctrl+s")["args"] == {"keys": "ctrl+s"}
    assert nlu.rules_interpret("اضغط كنترول و شيفت و s")["args"] == {"keys": "ctrl+shift+s"}
    assert nlu.rules_interpret("اضغط alt+tab")["args"] == {"keys": "alt+tab"}


def test_nlu_keeps_old_commands():
    assert nlu.rules_interpret("صورة الشاشة")["action"] == "screenshot"
    assert nlu.rules_interpret("اقفل الجهاز")["action"] == "shutdown"
    assert nlu.rules_interpret("افتح كروم")["action"] == "open_app"


def test_gemini_parses_input_control_fields():
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": '{"action": "mouse_click", "button": "right", "count": 2}'}
                    ]
                }
            }
        ]
    }

    class Response:
        status_code = 200

        def json(self):
            return payload

    class Session:
        def post(self, url, json=None, timeout=None):
            return Response()

    result = nlu.gemini_interpret("دوس كليك يمين مرتين", "key", session=Session())
    assert result["action"] == "mouse_click"
    assert result["args"] == {"button": "right", "count": 2}
