"""Did the customer share an OTP/PIN/card details? Decides the liability input `fault` (D42, D53).

Seeing a code in the note is not the same as the customer having shared it: "got an SMS
with OTP 482913 but says she did not share it" contains an OTP and an explicit denial.
Until D53 any OTP value in the note set the flag, the calculator moved liability to the
customer and no credit was drafted. The value is still masked (pii.py); this module only
reads the words around it.

Verdict, per note:
  True   sharing language, not negated ("admits she read out the OTP to a caller")
  False  only negated sharing language ("says she did not share it", "never gave her PIN")
  None   neither, both ("refused at first, then gave it"), or hedged ("not sure if she shared
         the OTP", "may have given her PIN"): the agent is asked to confirm, which is the
         existing behaviour for unknown (D42).

What is NOT sharing (D62): receiving or seeing a code ("got an SMS with OTP 482913"), someone
else asking for it ("the caller asked her to share the OTP"), the credential being the subject
of another clause ("told her the OTP was needed for a refund", "shared her screen and the OTP
was visible"). Those give no verdict on their own, so a note made only of them is None, never
True. A wrong True moves liability to the customer and skips the credit; a wrong None only asks
the agent a question, so every doubt resolves towards None.

Rule-based on purpose: this input moves money, so it has to be explainable and unit-tested.
Limitation: English only, sentence-level. A note in Hinglish, or one that spreads the
statement over several sentences without naming the credential, lands on None."""

from __future__ import annotations

import re

_CRED = re.compile(r"\b(otp|otps|pin|cvv|password|passcode|card (?:details|number)|one[- ]time (?:code|password))\b", re.I)
_VERB = re.compile(r"\b(shar(?:e|ed|es|ing)|g[ai]ve|given|giving|t[eo]ll?s?|told|telling|disclos(?:e|ed|ing)|"
                   r"read(?:s)? (?:it |them )?out|enter(?:ed|s|ing)?|typ(?:e|ed|es|ing)|reveal(?:ed|s|ing)?|"
                   r"provid(?:e|ed|es|ing)|passed (?:it |them )?on|forward(?:ed)?)\b", re.I)
_PRONOUN = re.compile(r"^\W*(it|them|the code|the codes)\b", re.I)
# A negator up to three words before the verb: "did not share", "never gave", "no OTP was shared",
# "denies sharing", "hasn't given".
_NEG = re.compile(r"\b(not|never|no|didn'?t|did ?nt|doesn'?t|don'?t|hasn'?t|hadn'?t|wasn'?t|isn'?t|won'?t|wouldn'?t|"
                  r"can'?t|cannot|couldn'?t|denie[sd]|deny|denying|"
                  r"nobody|none|neither|nor|without)\b", re.I)
# Refusing to the fraudster is a denial even with an affirmative verb nearby ("told her to share
# the OTP but she refused").
_REFUSED = re.compile(r"\b(refused|declined|hung up|did not fall for|didn'?t fall for)\b", re.I)
# Reading a code out to the bank itself is not negligence: "read out the OTP to me for verification".
_TO_BANK = re.compile(r"\b(to me|to us|to the agent|for verification|to verify (?:her|him|them|the caller)|on this call)\b", re.I)
# Doubt in the few words before the verb makes the statement unknown, whichever way it leans:
# "not sure if she shared", "doesn't remember whether she gave", "may have entered".
_HEDGE = re.compile(r"\b(if|whether|maybe|perhaps|possibly|probably|unsure|may|might|could)\b", re.I)
_HEDGE_PHRASE = re.compile(r"\b(not sure|no idea|(?:doesn'?t|don'?t|didn'?t|can'?t|cannot|couldn'?t|does not|do not|"
                           r"did not) (?:remember|recall|know))\b", re.I)
# Someone asking for the code is not the customer giving it: "the caller asked her to share the OTP",
# "kept asking her to read it out". (Got / made / convinced / tricked her to share stay sharing.)
_REQUEST = re.compile(r"\b(ask(?:s|ed|ing)?|t[eo]ll?s?|told|telling|want(?:s|ed|ing)?|urg(?:e|es|ed|ing)|"
                      r"pressur(?:e|es|ed|ing)|request(?:s|ed|ing)?|instruct(?:s|ed|ing)?|insist(?:s|ed|ing)?|"
                      r"demand(?:s|ed|ing)?|push(?:es|ed|ing)?|tr(?:y|ies|ied|ying))\b", re.I)
# The credential starts a new clause ("the OTP was needed", "the OTP was visible"): it is not the
# object of the verb before it.
_CLAUSE_VERB = re.compile(r"^\W*(?:\[REDACTED\]\s*)?(was|is|were|are|would|will|had|has|came|arrived|"
                          r"showed|appeared|popped)\b", re.I)
_RECEIVED = re.compile(r"\b(got|get|gets|getting|received|receives|receiving|came|arrived|had|has)\b", re.I)
_SENTENCE = re.compile(r"[.;!?\n]+")


def _negated(sentence: str, verb_start: int) -> bool:
    before = sentence[:verb_start].split()[-3:]
    return any(_NEG.fullmatch(w.strip(",:'\"()")) for w in before)


def _hedged(sentence: str, verb_start: int) -> bool:
    before = sentence[:verb_start].split()[-6:]
    return any(_HEDGE.fullmatch(w.strip(",:'\"()")) for w in before) or bool(_HEDGE_PHRASE.search(" ".join(before)))


def _requested(sentence: str, m: re.Match) -> bool:
    """The verb is something asked for, not done: "asked her to share", "told him to read it out",
    or the asking verb itself when it is followed by "(object) to <sharing verb>"."""
    before = sentence[:m.start()].split()[-5:]
    if before and before[-1].lower() == "to" and any(_REQUEST.fullmatch(w.strip(",:'\"()")) for w in before[:-1]):
        return True
    after = sentence[m.end():]
    return bool(_REQUEST.fullmatch(m.group(0)) and re.match(r"\s+(?:\w+\s+){0,3}?to\s+", after) and
                _VERB.match(re.sub(r"^\s+(?:\w+\s+){0,3}?to\s+", "", after, count=1)))


def _about_credential(sentence: str, m: re.Match) -> bool:
    """The verb is about a credential only if one is right next to it: in the next five words
    ("shared the OTP", "told the caller her PIN"), as "it"/"them" ("did not share it"), or in
    the four words before it ("no OTP was shared"). "Customer told me she got an OTP" is not."""
    after = " ".join(sentence[m.end():].split()[:5])
    if (cred := _CRED.search(after)):
        # "told me she got an OTP": a second verb between them means the credential belongs to it.
        # "told her the OTP was needed": the credential is the subject of the next clause.
        rest = " ".join(sentence[m.end():].split())[cred.end():]
        if _RECEIVED.search(after[:cred.start()]) or _CLAUSE_VERB.search(rest):
            after = ""
    before = " ".join(sentence[:m.start()].split()[-4:])
    return bool(_CRED.search(after) or _PRONOUN.search(sentence[m.end():]) or _CRED.search(before))


def credential_sharing(text: str) -> bool | None:
    """True / False / None as described in the module docstring."""
    affirmed = denied = hedged = False
    prev_had_cred = False
    for sentence in _SENTENCE.split(text):
        has_cred = bool(_CRED.search(sentence))
        # "She got an OTP. She says she did not share it." -- the pronoun refers back one sentence.
        if not has_cred and not (prev_had_cred and re.search(r"\b(it|them)\b", sentence, re.I)):
            prev_had_cred = False
            continue
        prev_had_cred = has_cred
        if _REFUSED.search(sentence):
            denied = True
        for m in _VERB.finditer(sentence):
            if not _about_credential(sentence, m) or _requested(sentence, m):
                continue
            if _hedged(sentence, m.start()):
                hedged = True
            elif _negated(sentence, m.start()):
                denied = True
            elif not _TO_BANK.search(sentence):
                affirmed = True
    if hedged or (affirmed and denied):
        return None
    if affirmed:
        return True
    if denied:
        return False
    return None
