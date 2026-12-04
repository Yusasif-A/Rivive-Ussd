"""
Output guard: what the caller must never hear.

Two jobs:

  sanitize_for_tts            strip markdown and the LLM's reasoning-channel
                              markup so the TTS does not read "asterisk" or
                              "channel thought" aloud.
  mentions_forbidden_credential
                              a backstop that stops the agent ASKING for a PIN,
                              OTP, password, CVV or BVN even if the prompt fails.
"""

from __future__ import annotations

import re

FORBIDDEN_CREDENTIALS = (
    "pin",
    "password",
    "otp",
    "one time password",
    "one-time password",
    "cvv",
    "card number",
    "bvn",
    "maiden name",
)

SAFE_CONTEXTS = (
    "never ask",
    "never asks",
    "will not ask",
    "won't ask",
    "would never ask",
    "do not ask",
    "does not ask",
    "not ask you",
    "never share",
    "never give",
    "do not share",
    "do not give",
    "should not give",
    "should never",
    "no one should",
    "nobody should",
    "anyone who asks",
    "anyone who calls",
    "i have not asked",
    "i did not ask",
    "without asking",
)

REQUEST_CUES = (
    "what is your",
    "what's your",
    "whats your",
    "tell me your",
    "tell me the",
    "give me your",
    "give me the",
    "provide your",
    "provide the",
    "confirm your",
    "confirm the",
    "enter your",
    "enter the",
    "type your",
    "read out your",
    "read out the",
    "read me your",
    "read me the",
    "read back the",
    "send me the",
    "send me your",
    "say your",
    "share your",
    "may i have your",
    "can i have your",
    "could i have your",
    "can you give me",
    "can you provide",
    "i need your",
    "i will need your",
    "please provide",
    "please confirm",
    "please enter",
    "what are the",
    "what is the",
)

_SPACED_LETTERS = re.compile(r"\b(?:[a-z]\s+){1,}[a-z]\b")

def _despace_initialisms(lowered: str) -> str:
    """
    Collapse "p i n" to "pin" before matching.

    The voice-formatting rule tells the agent to space initialisms out so the TTS
    reads them as letters, so the guard never sees the word it is looking for.
    That is not cosmetic: "Tell me your B V N" sailed straight through a matcher
    that only knew "bvn".
    """
    return _SPACED_LETTERS.sub(lambda m: m.group().replace(" ", ""), lowered)


def mentions_forbidden_credential(text: str) -> str | None:
    """
    Return the forbidden credential this text ASKS FOR, if any.

    A backstop on the agent's own output. The prompt already forbids asking, and
    the model mostly obeys - but on a live call it ran out of its listed security
    questions, invented one, and asked the customer for their mother's maiden
    name. A prompt is guidance; this is the thing that stops the sentence
    reaching the caller.

    It must fire on a request and stay silent on a mention. Blocking mentions
    censors the warnings that protect the customer, which is the opposite of the
    point.
    """
    lowered = _despace_initialisms(text.lower())

    # Longest first, so "one time password" is reported rather than "password".
    named = next(
        (t for t in sorted(FORBIDDEN_CREDENTIALS, key=len, reverse=True) if t in lowered),
        None,
    )
    if named is None:
        return None

    # Refusing, warning or reassuring. Let it through.
    if any(ctx in lowered for ctx in SAFE_CONTEXTS):
        return None

    if any(cue in lowered for cue in REQUEST_CUES):
        return named

    # No explicit cue. A question that names a credential is still a request
    # ("Your P I N?"), but a statement that merely mentions one is not.
    if "?" in lowered:
        return named

    return None


def strip_channel_tokens(text: str) -> str:
    """
    Remove the model's reasoning-channel markup.

    gemma-4 emits harmony-style control tokens, and on a live call the customer
    heard the agent say "channel thought channel What is your favourite food".
    The real reply is whatever follows the last closing marker, so keep that and
    drop the scaffolding. Anything left over is stripped token by token, since
    reasoning leaking into a fraud call is worse than an odd clipped word.
    """
    if "<|" in text or "|>" in text:
        # Content after the final <channel|> is the actual utterance.
        tail = re.split(r"<\s*channel\s*\|\s*>", text)
        if len(tail) > 1:
            text = tail[-1]
        # Drop "<|channel>thought" style openers along with their channel label.
        text = re.sub(r"<\s*\|\s*channel\s*>\s*\w*", " ", text)
        # Any remaining control tokens of either orientation.
        text = re.sub(r"<\s*\|[^>]*>", " ", text)
        text = re.sub(r"<[^<>|]*\|\s*>", " ", text)
    return text


def sanitize_for_tts(text: str) -> str:
    """Strip control tokens and markdown so the TTS does not read them aloud."""
    text = strip_channel_tokens(text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\*{1,3}|_{1,3}", "", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"`[^`]*`", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class ChannelFilter:
    """
    Remove Gemma's reasoning channel from a token stream as it arrives.

    The model can emit "<|channel>thought ...reasoning...<channel|>reply". Cleaning
    sentence by sentence is not enough: reasoning that spans several sentences
    would be spoken before the closing marker arrives. This tracks state across
    chunks, so everything between the opener and the closer is dropped, even
    when a marker is split across two chunks.
    """

    OPEN = "<|channel>"
    CLOSE = "<channel|>"

    def __init__(self) -> None:
        self._buf = ""
        self._hidden = False
        # Some servers strip the "<|channel>" opener as a special token and
        # send only "thought ... <channel|>". Hold the first few characters
        # back until we can tell whether the reply starts that way.
        self._started = False

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        if not self._started:
            head = self._buf.lstrip()
            if len(head) < len("thought") and "thought".startswith(head):
                return ""
            self._started = True
            if head.startswith("thought") and not self._buf.lstrip().startswith(self.OPEN):
                self._buf = head[len("thought") :]
                self._hidden = True
        out = []
        while True:
            marker = self.CLOSE if self._hidden else self.OPEN
            idx = self._buf.find(marker)
            if idx >= 0:
                if not self._hidden:
                    out.append(self._buf[:idx])
                self._buf = self._buf[idx + len(marker) :]
                self._hidden = not self._hidden
                continue
            # Keep back anything that could be the start of a split marker.
            keep = 0
            for n in range(1, len(marker)):
                if self._buf.endswith(marker[:n]):
                    keep = n
            emit, self._buf = self._buf[: len(self._buf) - keep], self._buf[len(self._buf) - keep :]
            if not self._hidden:
                out.append(emit)
            return "".join(out)

    def flush(self) -> str:
        rest, self._buf = ("" if self._hidden else self._buf), ""
        return rest
