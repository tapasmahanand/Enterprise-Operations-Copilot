"""D53: an OTP value in the note is masked, but only sharing language decides liability."""

import pytest

from kestrel.guards.credentials import credential_sharing
from kestrel.guards.pii import mask_pii

CASES = [
    # The reported bug: an OTP value plus an explicit denial used to flip liability to the customer.
    ("got an SMS with OTP 482913 but says she did not share it", False),
    ("Customer says there is a ₹18,450 card payment she never made on card ending 4821. "
     "She got an SMS with OTP 482913 but says she did not share it.", False),
    ("She received an OTP. She says she never shared it with anyone.", False),
    ("No OTP was shared, she is sure.", False),
    ("Customer denies sharing her PIN or OTP", False),
    ("She saw the OTP 482913 on her phone but did not share it", False),
    ("She says she doesn't give her PIN to anyone", False),
    ("She is sure she did not share the OTP", False),
    ("She asked if she will get a refund. She never shared the OTP.", False),
    # The real shared-credential cases must still flip it (eval S21, H03).
    ("Customer never made the ₹18,450 card payment on card ending 4821 but admits she read out the OTP "
     "to a caller claiming to be from the bank.", True),
    ("A caller pretending to be from the bank got the customer to share an OTP, then ₹4,999 went out "
     "on card ending 7710 at Urban Threads.", True),
    ("I told them the OTP 482913", True),
    ("She entered her card number on a website that looked like the bank", True),
    ("fraudster: 'just tell me the OTP madam'. Customer gave it.", True),
    ("Customer shared the OTP with a caller; fraudster said they were from Kestrel", True),
    # D62 must not over-correct: receiving, then sharing, is sharing.
    ("She received OTP 482913 and read it out to the caller", True),
    ("Customer received an OTP and forwarded it to the caller on WhatsApp", True),
    ("The OTP came to her phone and she typed it into the link", True),
    ("The caller asked for the OTP and she read it out", True),
    ("She was asked to share the OTP, and she shared it", True),
    ("She didn't realise it was a scam and shared the OTP", True),
    ("She didn't think twice and gave the caller her PIN", True),
    # Unknown: the agent is asked to confirm (D42).
    ("the pin is 1234", None),
    ("Customer told me she got an OTP she didn't request", None),
    ("Customer said the OTP never arrived", None),
    # Asked to share and refused is a denial, not a conflict (D62; was None under D53).
    ("The caller told her to share the OTP but she refused", False),
    ("The caller tried to get her to share the OTP but she hung up", False),
    ("Customer read out the OTP to me for verification", None),
    # D62: receiving, being asked, or doubt is never "shared" (a wrong True moves liability to the
    # customer and skips the credit; a wrong None only asks the agent to confirm).
    ("She got an OTP 482913 on her phone", None),
    ("The caller asked her to share the OTP", None),
    ("The caller kept asking her to read out the OTP", None),
    ("The fraudster told her the OTP was needed for a refund", None),
    ("She shared her screen and the OTP was visible", None),
    ("She doesn't remember whether she shared the OTP", None),
    ("She can't remember if she gave the OTP to the caller", None),
    ("Not sure if she shared the OTP", None),
    ("She may have shared the OTP, she is unsure", None),
    ("The caller told her to share the OTP and she refused at first, then gave it", None),

    ("Customer says there is a ₹18,450 card payment she never made on card 4111 1111 1111 4821", None),
]


@pytest.mark.parametrize("note,expected", CASES)
def test_credential_sharing(note, expected):
    # The guard reads the masked note, exactly as the chat graph does.
    assert credential_sharing(mask_pii(note).text) is expected


def test_otp_is_still_masked_when_not_shared():
    m = mask_pii("got an SMS with OTP 482913 but says she did not share it")
    assert "482913" not in m.text and m.found.get("secret") == 1
