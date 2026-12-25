"""Learner controls. Only literal, short boundary words may become reply style."""

import re

from .lessons import tr


# A dict of literal words is kept outside teaching prompts and grading history.
WORD = r"([A-Za-z]{1,20}|[ऀ-ॿ]{1,20})(?!\w)"
UNIT = r"(?:(?:my|your|all|the|each|every|all your|every single|each of your) )?(?:sentences?|responses?|replies|reply|answers?|messages?|lines?|it|them)"
START = r"(?:start(?:ing)?|begin(?:ning)?|prefix)"
END = r"(?:end(?:ing)?|finish(?:ing)?|suffix)"
WITH = r"(?:by|with|using|saying|say)(?: saying| the word| the phrase)?"
BOTH = rf"\b(?:{START} and {END}|{END} and {START})(?: {UNIT})? {WITH} {WORD}"
STOP = re.compile(
    r"\b(?:end|stop|finish|close|wrap up)(?: (?:the|this|our|my|today's|current|this current))? (?:lesson|class|session|conversation|call|chat|discussion|practice)\b"
    r"|\b(?:let'?s (?:stop|finish|end) (?:here|now)|i(?:'m| am) done (?:for today|with (?:this|the) (?:lesson|session))|stop (?:asking|quizzing) me|that'?s (?:all|enough) for today)\b"
    r"|(?:बातचीत|पाठ|सेशन|क्लास|कॉल|चैट)(?: को)? (?:यहीं )?(?:बंद|खत्म|ख़त्म|खतम|समाप्त|रोक) (?:करो|कर दो|कीजिए|दो|दीजिए)"
    r"|\b(?:lesson|session|class|call|chat|baat)\s+(?:band|khatam|khatm) (?:karo|kar do)\b"
)
CLEAR = re.compile(
    r"\b(?:use normal (?:sentences|replies)|speak normally|talk normally|(?:reset|clear|remove|forget) (?:the |my |your )?(?:sentence |reply |response |speaking )?(?:style|format|prefix and suffix)|stop (?:starting|ending) (?:each |every )?(?:sentence|reply)s? with)\b"
    r"|सामान्य तरीके से बात करो|पहले की तरह बात करो"
)


def normalize(text):
    # Voice transcripts can spell a single word as "P I K A" or "P. I. K. A."
    text = re.sub(
        r"\b(?:[A-Za-z][.\s-]+){2,11}[A-Za-z]\b",
        lambda m: re.sub("[^A-Za-z]", "", m.group()).capitalize(),
        text,
    )
    return " ".join(
        re.sub(r"""[“”"‘’,.?!।:;…]+""", " ", text.replace("’", "'")).split()
    )


def boundary_words(text, current):
    msg = normalize(text)
    lower = msg.casefold()
    current = current or {}
    if re.match(
        r"^(?:how (?:do|can|should)|why (?:does|should|would)|what (?:if|does)) (?:i|we|they|he|she) ",
        lower,
    ):
        return None
    if CLEAR.search(lower) or any(
        re.search(
            r"(?:stop (?:saying|using|adding|doing the)|remove|drop|forget|don'?t say) "
            + re.escape(word.casefold())
            + r"(?: |$)",
            lower,
        )
        or word.casefold() + " मत बोल" in lower
        for word in current.values()
    ):
        return {}
    if re.search(
        r"\b(?:don't|do not|never|shouldn't) (?:start|begin|finish|end)\b", lower
    ):
        return None
    updates = {}

    def set_word(side, word):
        if word.casefold() in {
            "a",
            "the",
            "that",
            "this",
            "and",
            "it",
            "please",
            "to",
            "with",
            "using",
            "something",
            "me",
            "an",
            "you",
            "your",
            "aap",
            "my",
            "each",
            "every",
            "some",
        }:
            return
        if word.islower() and word.isascii():
            word = word.capitalize()
        updates[side] = word

    both = re.search(BOTH, msg, re.I)
    if both:
        set_word("prefix", both[1])
        set_word("suffix", both[1])
    for side, verb in (("prefix", START), ("suffix", END)):
        match = re.search(
            rf"\b{verb} {UNIT} (?:you should |you must )?{WITH} {WORD}", msg, re.I
        )
        if not match and (
            updates
            or (current and re.search(r"\b(?:ending|starting) also\b", lower))
            or re.search(r"\b(?:sentence|reply|answer|response)s?\b", lower)
        ):
            match = re.search(rf"\b{verb} (?:also |{WITH} ){WORD}", msg, re.I)
        if match:
            set_word(side, match[1])
    hindi = re.search(
        rf"(?:शुरू|शुरुआत|shuru|start)(?: में| mein)? (?:और|aur|and) (?:अंत|आखिर|आख़िर|एंड|end)(?: में| mein) (?:भी |bhi )?{WORD}",
        msg,
        re.I,
    )
    if hindi:
        set_word("prefix", hindi[1])
        set_word("suffix", hindi[1])
    if not updates:
        return None
    return {**current, **updates}


def parse(text, style=None):
    msg = normalize(text).casefold()
    end = bool(STOP.search(msg)) and not re.search(
        r"\b(?:don'?t|do not|never|shouldn'?t|how (?:do|can) i|how to) (?:please )?(?:end|stop|finish|close)\b|मत (?:करो|करना|कीजिए)",
        msg,
    )
    return boundary_words(text, style), end


def acknowledgement(language, change, ending):
    if ending and change is not None:
        return tr(
            language,
            "I’ve ended the lesson and saved your preference.|पाठ समाप्त हो गया। आपकी पसंद सहेज ली गई है।|Lesson khatam hua. Aapki preference save ho gayi hai.",
        )
    if ending:
        return tr(
            language,
            "I’ve ended the lesson and saved your progress.|पाठ यहीं समाप्त हुआ। आपकी प्रगति सहेज ली गई है।|Lesson yahin khatam hua. Aapki progress save ho gayi hai.",
        )
    if not change:
        return tr(
            language,
            "I’ll speak normally again.|अब मैं पहले की तरह बात करूँगा।|Ab main pehle ki tarah baat karunga.",
        )
    return tr(
        language,
        "I’ll remember this for your next lessons too.|मैं अगले पाठों में भी यह याद रखूँगा।|Main agle lessons mein bhi ye yaad rakhunga.",
    )


def format_reply(text, style):
    if not text or not style:
        return text
    # Split after sentence punctuation, never inside 2.5, SKILL.md, or code.
    prefix, suffix = style.get("prefix", ""), style.get("suffix", "")
    # Sometimes the model puts the closing word after the sentence punctuation.
    # Move it inside the sentence instead of wrapping it as another sentence.
    if suffix:
        text = re.sub(
            r"(?<=[.?!।])\s+" + re.escape(suffix) + r"[.?!।]*\s*$", "", text, flags=re.I
        )

    def wrap(m):
        body, punctuation = m.groups()
        # A conversational model may already have echoed a requested word.
        if prefix:
            while body.casefold().startswith(prefix.casefold() + " "):
                body = body[len(prefix) :].lstrip()
            body = prefix + " " + body
        if suffix:
            while body.casefold().endswith(" " + suffix.casefold()):
                body = body[: -len(suffix)].rstrip()
            body += " " + suffix
        return body + punctuation

    return re.sub(r"(\S.*?)([.?!।]+(?=\s|$)|(?=\n|$))", wrap, text)


def present(view, style):
    for key in ("opening", "quick", "notice", "question"):
        if view.get(key):
            view[key] = format_reply(view[key], style)
    # A new preference never rewrites turns from before it was enabled.
    history = []
    for raw in view["turns"]:
        row = dict(raw)
        previous = row.pop("reply_style", None)
        if previous:
            for key in ("question", "note", "spoken_note"):
                if row.get(key):
                    row[key] = format_reply(row[key], previous)
        history.append(row)
    view["turns"] = history
    return view
