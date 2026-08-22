from notify import send_sms_alert


class FakeClient:
    def __init__(self):
        self.calls = []

    class Messages:
        def __init__(self, parent):
            self.parent = parent

        def create(self, **kwargs):
            self.parent.calls.append(kwargs)

    @property
    def messages(self):
        return FakeClient.Messages(self)


def test_send_sms_alert_normalizes_phone_number(monkeypatch):
    fake_client = FakeClient()
    monkeypatch.setattr("notify._client", fake_client)
    monkeypatch.setattr("notify.TWILIO_NUMBER", "+17372508034")

    send_sms_alert("9876543210", "Test message")

    assert fake_client.calls[0]["to"] == "+919876543210"
