from app.platform.desktop_shell import close_allowed_for_busy_state


def test_close_allowed_when_idle():
    assert close_allowed_for_busy_state(busy=False, confirm=lambda: False) is True


def test_close_cancelled_when_busy_and_user_declines():
    assert close_allowed_for_busy_state(busy=True, confirm=lambda: False) is False


def test_close_allowed_when_busy_and_user_confirms():
    assert close_allowed_for_busy_state(busy=True, confirm=lambda: True) is True
