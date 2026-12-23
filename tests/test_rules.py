import pytest

from chatterg.rules import has_personal_data


@pytest.mark.parametrize("text", [
    "my PAN is ABCDE1234F", "abcde 1234 f exit load", "aadhaar 1234 5678 9012", "call 9876543210",
    "+91 98765 43210", "a.b@example.com", "account number 123456789012", "otp 4821", "4821 is my OTP",
    "folio 12345678", "my upi is name@okbank",
])
def test_personal_data_is_caught(text):
    assert has_personal_data(text)


@pytest.mark.parametrize("text", [
    "What is an exit load?", "Is the 80C limit 1,50,000?", "minimum SIP of 1000 in 2026", "exit load after 365 days",
    "Can I start a SIP with Rs. 500?", "What is a PAN card used for?", "NIFTY 500 benchmark",
])
def test_ordinary_questions_pass(text):
    assert not has_personal_data(text)
