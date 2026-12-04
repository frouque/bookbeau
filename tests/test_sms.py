import pytest
from twilio.base.exceptions import TwilioRestException
from twilio.http.response import Response
from twilio.rest import Client

from bookbeau.integrations import PermanentError, sms


@pytest.fixture
def twilio(monkeypatch):
    """Real Twilio client whose HTTP layer returns a canned response; nothing is sent."""

    class FakeHttp:
        response = Response(201, '{"sid": "SM1"}')

        def request(self, method, uri, **kwargs):
            self.requests.append((method, uri, kwargs))
            return self.response

    http = FakeHttp()
    http.requests = []
    client = Client("ACtest", "token", http_client=http)
    monkeypatch.setattr(sms, "_client", lambda: client)
    monkeypatch.setattr(sms.settings, "sms_backend", "twilio")
    monkeypatch.setattr(sms.settings, "twilio_from_number", "+15145550100")
    return http


def test_sms_is_posted_to_twilio(twilio):
    sms.send_sms("+15145550199", "hello", "outbox-1")
    [(method, uri, kwargs)] = twilio.requests
    assert method == "POST"
    assert uri == "https://api.twilio.com/2010-04-01/Accounts/ACtest/Messages.json"
    assert kwargs["data"] == {"To": "+15145550199", "From": "+15145550100", "Body": "hello"}
    assert kwargs["headers"]["Idempotency-Key"] == "outbox-1"


@pytest.mark.parametrize("status", [400, 401])
def test_rejected_sms_is_a_permanent_error(twilio, status):
    twilio.response = Response(status, '{"code": 21211, "message": "Invalid number"}')
    with pytest.raises(PermanentError, match="21211.*Invalid number"):
        sms.send_sms("+15145550199", "hello", "outbox-1")


@pytest.mark.parametrize("status", [429, 500, 503])
def test_rate_limit_or_outage_can_be_retried(twilio, status):
    twilio.response = Response(status, "not json")
    with pytest.raises(TwilioRestException):
        sms.send_sms("+15145550199", "hello", "outbox-1")
