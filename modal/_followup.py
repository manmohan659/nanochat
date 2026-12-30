"""
What a short message means in its conversation.

"How about now?" after a question about Kerala asks that question again. "What about
Punjab?" asks it about Punjab. "How old is he?" is about the person before. The search
query and the tool rules need the whole question, and so does a small model.

The rules only fire on messages that cannot stand alone. Any other message is kept.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Iterator

MAX_CHARS = 300  # longer messages stand alone
MAX_TURNS = 12

_COUNTRIES = """afghanistan argentina australia austria bangladesh belgium bhutan brazil britain canada chile china colombia
cuba denmark egypt england ethiopia finland france germany greece hungary iceland india indonesia iran iraq ireland israel
italy japan kenya malaysia maldives mexico morocco myanmar nepal netherlands nigeria norway pakistan peru philippines poland
portugal qatar russia scotland singapore spain sweden switzerland taiwan thailand turkey uae uk ukraine usa vietnam wales"""
_INDIA = """assam bihar chhattisgarh goa gujarat haryana jharkhand karnataka kashmir kerala ladakh lakshadweep maharashtra
manipur meghalaya mizoram nagaland odisha puducherry punjab rajasthan sikkim telangana tripura uttarakhand agra ahmedabad
amritsar bangalore bengaluru bhopal bhubaneswar chandigarh chennai coimbatore dehradun delhi gurgaon guwahati hyderabad indore
jaipur jodhpur kanpur kochi kolkata lucknow madurai mangalore mumbai mysore nagpur nashik noida patna pune raipur ranchi
srinagar surat thiruvananthapuram trivandrum udaipur vadodara varanasi visakhapatnam"""
_CITIES = """amsterdam athens bangkok barcelona beijing berlin boston cairo chicago colombo copenhagen dallas dhaka dubai dublin
houston istanbul jakarta karachi kathmandu lahore lisbon london madrid melbourne miami moscow nairobi osaka oslo paris prague
rome seattle seoul shanghai stockholm sydney tokyo toronto vancouver vienna warsaw zurich"""
_TWO_WORDS = ["andhra pradesh", "arunachal pradesh", "himachal pradesh", "madhya pradesh", "uttar pradesh", "tamil nadu",
              "west bengal", "jammu and kashmir", "new delhi", "new york", "new zealand", "south africa", "south korea",
              "north korea", "saudi arabia", "sri lanka", "united kingdom", "united states", "hong kong", "los angeles",
              "san francisco", "abu dhabi", "kuala lumpur"]
_PLACE_RX = re.compile(r"\b(?:" + "|".join(_TWO_WORDS + f"{_COUNTRIES} {_INDIA} {_CITIES}".split()) + r")\b", re.I)
_NAME_RX = re.compile(r"\b[A-Z][\w&.-]*[\w](?:\s+[A-Z][\w&.-]*\w)*")
_NOT_NAMES = set("""i who what what's when where which why how is are was were do does did can could will would should tell
give show the a an and or in on for of at to compare explain describe find search please hey hi hello name list my it he
she they whats whos also so but if""".split())

_START = r"^(?:(?:ok(?:ay)?|so|and|but|or|well|hmm+|hey|please|now|then|also|bro|no|yes|alright)[\s,.!]+)*"
_WEB = r"(?:the\s+)?(?:web|internet|net|online|google)"
_AGAIN_RX = re.compile(
    _START + r"(?:(?:how|what)\s+about\s+(?:now|this\s+time|it\s+now)|now|(?:please\s+)?(?:try|retry|check|search|answer|look|do)"
    r"(?:\s+(?:it|that|this|for|up|on|now|again|please|online|once\s+more|" + _WEB + r"))*|again|google\s+(?:it|that)|look\s+(?:it|that)\s+up"
    r"|go\s+ahead|use\s+(?:the\s+)?(?:web\s*search|web|internet|search)|(?:can|could|will|would)\s+you\s+(?:please\s+)?(?:now\s+)?(?:try|check|search|answer|look|find|do|google)"
    r"(?:\s+(?:it|that|this|for|up|on|out|now|again|please|" + _WEB + r"))*"
    r"|(?:i(?:'ve|\s+have)?\s+)?(?:just\s+)?(?:turned|switched|enabled)\s+(?:on\s+)?(?:the\s+)?(?:web\s*)?search(?:\s+on)?(?:\s+now)?"
    r"|(?:the\s+)?(?:web\s*)?search\s+is\s+(?:on|enabled)(?:\s+now)?|you\s+can\s+search(?:\s+now)?|ab(?:\s+batao)?|phir\s+se|अब(?:\s+बताओ)?|फिर\s+से)\s*[?.!।]*$", re.I)
_MORE_RX = re.compile(
    _START + r"(?:tell\s+me\s+more|more(?:\s+(?:details?|info(?:rmation)?))?|explain(?:\s+more)?|elaborate|go\s+on|continue|really"
    r"|are\s+you\s+sure|is\s+(?:that|this|it)\s+(?:true|right|correct)|what\s+else|anything\s+else)\s*[?.!]*$", re.I)
# Work on the answer that is already there: nothing to search for
_EDIT_RX = re.compile(
    _START + r"(?:can\s+you\s+)?(?:(?:make|keep)\s+(?:it|this|that|them)\b|(?:rewrite|rephrase|translate|shorten|summari[sz]e|simplify|convert|turn|put|say|write|repeat"
    r"|explain|format|show)\s+(?:it|this|that|them|your\s+(?:answer|reply)|in|into|to|as)\b|(?:shorter|longer|simpler|in\s+(?:simple|simpler|easy|plain|one|two|three|\d+|hindi|english"
    r"|hinglish|tamil|telugu|marathi|gujarati|malayalam|kannada|bengali|punjabi|a\s+table|bullet)\b))", re.I)
_WHY_RX = re.compile(_START + r"(why|how|when|where|who|how\s+(?:much|many|come|long|old|big|far))\s*[?.!]*$", re.I)
_ABOUT_RX = re.compile(r"^(?:(?:ok(?:ay)?|so|and|but|well|hmm+|hey|then|now)[\s,]+)*(?:(?:how|what)\s+about|and|or|aur)\s+(.+)$", re.I)
_PREP_RX = re.compile(r"^(in|for|at|of|from|on|with|during)\s+(.+)$", re.I)
_TIME = r"(?:right\s+now|now|today|tonight|tomorrow|yesterday|(?:this|last|next)\s+(?:week(?:end)?|month|year|season)|(?:in\s+)?(?:19|20)\d\d)"
_TIME_RX = re.compile(rf"\b{_TIME}\b", re.I)

# "Which one is the cheapest?", "any others?", "when should I go?": words that name nothing
_VAGUE_RX = re.compile(
    r"\b(?:which|first|second|third|last|other|another|best|cheapest|\d+)\s+ones?\b|^(?:any|some|what)\s+(?:more|others?|else)\b"
    r"|^(?:give|show|tell)\s+me\s+(?:\w+\s+)?(?:more|others?)\W*$"
    r"|^(?:when|where|how|which|who)\s+(?:(?:should|can|could|do|does|did|would|will|to|i|we|one|much|long|many|days?|go|get|start|visit|"
    r"buy|do|won|need|take|takes|cost|costs|best|time|the|is|yesterday|today)\W*)+$", re.I)

_HE_RX = re.compile(r"\b(he|she|him|her|his|hers)\b", re.I)
_IT_RX = re.compile(
    r"\b(its?|this|that)\b(?=\s*[?.!,]*$|\s+(?:one|place|city|state|country|person|company|outfit|dress|dish|festival|made|worn|called|"
    r"cost|mean|work|taste|look|in\b|from\b|for\b|so\b|famous|popular|important|different|located|used|eaten|celebrated|history|population|capital))"
    r"|(?<=\bis )it\b|(?<=\bdoes )it\b|(?<=\bdid )it\b|(?<=\bwas )it\b|(?<=\bare )it\b|\bits\b"
    r"|(?<=\babout )(?:it|that|this)\b|(?<=\bof )it\b|(?<=\bcompare )(?:it|that|this)\b|(?<=\bvisit )it\b|(?<=\bwear )it\b|(?<=\bbuy )it\b|(?<=\bcook )it\b|(?<=\bmake )it\b", re.I)
_EMPTY_IT_RX = re.compile(r"\bit(?:'s|\s+is|\s+was)?\s+(?:rain|snow|hot|cold|warm|sunny|cloudy|going|(?:safe|possible)\s+to|true|time|ok|okay|worth|better|in\s+[A-Z])"
                          r"|\bwhat\s+(?:time|day|date|year)\s+is\s+it\b", re.I)
_THEY_RX = re.compile(r"\b(they|them|their|those|these)\b(?!\s+days\b)", re.I)
_THERE_RX = re.compile(r"(?<!\bis )(?<!\bare )(?<!\bhi )(?<!\bhey )\b(there)\b(?=\s*[?.!,]*$|\s+(?:today|now|tomorrow)\b)", re.I)
_SUBJECT_RX = re.compile(
    r"^(?:who|what|where|when)(?:['’]?s|\s+(?:is|was|are|were))\s+(.+)$|^(?:tell\s+me|explain|describe|talk)\s+(?:to\s+me\s+)?(?:about\s+)?(.+)$", re.I)

_GREETING_RX = re.compile(r"^(?:hey|hi|hello|yo|namaste|ok(?:ay)?|so|um+|uh+|well|please|bro|bhai|dude)(?:\s+(?:there|bro|samosachaat))?"
                          r"(?:\s*[,!.:]+\s*|\s+(?=(?:who|what|when|where|which|why|how|can|could|would|will|is|are|do|does|did|tell|"
                          r"search|find|give|show|explain|look|google|um+|uh+|like|please|so)\b|(?:what|who|how|where)['’]?s\b))", re.I)
_ASK = r"(?=(?:who|what|when|where|which|why|how)(?:['’]?s)?\b|tell\b|search\b|find\b|look\b|google\b)"
_CAN_YOU_RX = re.compile(r"^(?:(?:can|could|would|will)\s+(?:you|u)|do\s+you\s+know)[\s,]+(?:(?:like|please|just|kindly|maybe)[\s,]+)*" + _ASK
                         + r"|^(?:like|please|just)[\s,]+" + _ASK, re.I)
_SEARCH_RX = re.compile(
    rf"^(?:do\s+a\s+)?(?:web\s*)?(?:search(?:\s+up)?(?:\s+(?:on\s+)?{_WEB})?\s+(?:for|about)|search\s+(?:on\s+)?{_WEB}|google(?=\s+(?:for|what|who|how|when|where|why|the|a)\b)(?:\s+for)?|look\s+up|find\s+online)\s+(?=\S)", re.I)
_CHAT_RX = re.compile(r"^(?:thanks?(?:\s+you)?|thx|ty|ok(?:ay)?|cool|nice|great|awesome|wow|lol|haha+|yes|no|yeah|nope|sure|good|"
                      r"hi|hello|hey|yo|namaste|bye|good\s+\w+)(?:\s+(?:there|bro|you|so\s+much|a\s+lot))?\s*[!.?]*$", re.I)

# The model's own claim that it has no web access, although the server can search for it
_REFUSAL_RX = re.compile(
    r"\b(?:I\s+(?:can(?:no|['’])t|can\s+not|am\s+(?:not\s+able|unable)\s+to|do(?:n['’]t|\s+not)\s+have|am\s+not\s+connected)|I['’]m\s+(?:not\s+able|unable)\s+to"
    r"|unable\s+to|no(?=\s+(?:access|real|live|internet|ability)))\b[^.!?\n]{0,80}\b(?:search|brows(?:e|ing)|look\s+(?:that|this|it|things)?\s*up|real[- ]time|live\s+(?:data|information)"
    r"|(?:access\s+to|connect\w*\s+to|access|use)\s+(?:the\s+)?(?:web|internet|current|up-to-date))\b", re.I)


@dataclass(frozen=True)
class Question:
    text: str             # the question as it would be asked alone; "" if there is nothing to ask again
    changed: bool = False  # the message only makes sense as this text, so the model should read it too


def clean_question(text: str) -> str:
    """The question without "Hey, can you like" in front."""
    text = text.strip()
    for short, word in (("u", "you"), ("ur", "your"), ("abt", "about"), ("bout", "about"), ("pls", "please"), ("plz", "please")):
        text = re.sub(rf"\b{short}\b", word, text)
    for _ in range(4):
        shorter = _CAN_YOU_RX.sub("", _GREETING_RX.sub("", text, count=1), count=1).strip()
        if shorter == text or len(shorter.split()) < 2:
            break
        text = shorter
    return text


def search_request(text: str) -> str:
    """What to search for, if the message is an order to search: "search for X", "google X"."""
    found = None if re.search(r"\b(?:my|this|the\s+following)\s+(?:code|text|list|file|data|table|paragraph)\b", text, re.I) else _SEARCH_RX.match(text)
    return text[found.end():].strip() if found else ""


_FACT_FORM_RX = re.compile(
    r"^(?:what|who|whom|whose|where|when|which|how\s+(?:many|much|old|big|tall|long|far|high|deep|large)|tell\s+me\s+(?:something\s+)?about"
    r"|name|list|is|was|are|were|did|does|do)\b|\b(?:kya|kaun|kahan|kab)\b|\?\s*$", re.I)
_FACT_TOPIC_RX = re.compile(
    r"\b(?:traditional|famous|capital|currency|population|festivals?|invent(?:ed|or)|discover(?:ed|er)|found(?:ed|er)|born|died|author|wrote"
    r"|tallest|largest|longest|highest|oldest|deepest|national|temples?|monuments?|dynasty|empire|battle)\b", re.I)
# Work for the model itself: code, sums, writing, advice about the user's own things
_NOT_FACT_RX = re.compile(
    r"\b(?:code|python|java(?:script)?|typescript|sql|html|css|c\+\+|rust|bash|linux|git|regex|function|script|program|algorithm|excel|array|loop|api"
    r"|write|draft|poem|story|essay|email|letter|joke|song|caption|translate|rewrite|rephrase|imagine|pretend|solve|calculate"
    r"|my|i|me\s+(?:a|an)|we|our|your?|should)\b|```|[=^{}]", re.I)


_STORY_RX = re.compile(r"^(?:if|suppose|imagine|assume|say|given)\b", re.I)
_NUMBER_RX = re.compile(r"(?<![\w.])(?!(?:19|20)\d\d\b)\d+(?:[.,]\d+)*|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|dozen|half|twice)\b", re.I)
_CONTACT_RX = re.compile(
    r"\b(?:phone|mobile|cell|whatsapp|contact|telephone|account|card)\s*(?:number|no|details?|info(?:rmation)?)?\b|\b(?:e-?mail|address|password|aadhaar|passport"
    r"|salary|medical|diagnos\w+|allerg\w+)\b|\bwhere\s+(?:does|do)\s+.+\s+live\b", re.I)
_TOLD_RX = re.compile(r"\b(?:friend|sister|brother|son|daughter|wife|husband|mother|father|mom|dad|cousin|uncle|aunt|boss|teacher|colleague|neighbou?r|dog|cat"
                      r"|named|called|name\s+is)\s+(?:is\s+)?([^\W\d_]{3,})", re.I)


def is_private(text: str, user_messages: list[str]) -> bool:
    """Asks for contact details, or about somebody the user told us about: not for a search provider.

    user_messages includes the message itself, which can open with a story and then ask.
    """
    if _CONTACT_RX.search(text):
        return True
    told = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", "\n".join(user_messages[-MAX_TURNS:])[-4000:]):
        sentence = clean_question(sentence)
        if sentence.endswith("?") or _FACT_FORM_RX.search(sentence) or _SEARCH_RX.match(sentence) or _ABOUT_RX.match(sentence):
            continue
        spoken = [m.group() for m in _names(sentence) if m.start() or len(sentence) > m.end()] + _TOLD_RX.findall(sentence)
        told.update(w.lower() for name in spoken for w in re.findall(r"[^\W\d_]{3,}", name))
    told -= _NOT_NAMES
    return any(w.lower() in told for w in re.findall(r"[^\W\d_]{3,}", text))


def asks_for_a_fact(text: str) -> bool:
    """A question about a named place, person or thing. A small model makes such answers up."""
    if len(text) > MAX_CHARS or not _FACT_FORM_RX.search(text) or _STORY_RX.match(text) or len(_NUMBER_RX.findall(text)) >= 2:
        return False
    if _NOT_FACT_RX.search(re.sub(r"^tell\s+me\b", "", text, flags=re.I)):
        return False
    return bool(_FACT_TOPIC_RX.search(text) or _PLACE_RX.search(text) or _names(text))


def is_refusal(text: str) -> bool:
    return _REFUSAL_RX.search(text) is not None


def _names(text: str) -> list[re.Match]:
    """Capitalized names that are not places, without a question word that starts the sentence."""
    found = []
    for m in _NAME_RX.finditer(text):
        first = m.group().split()[0].lower()
        if first in _NOT_NAMES:
            m = _NAME_RX.search(text, m.start() + len(first))
            if not m or m.group().split()[0].lower() in _NOT_NAMES:
                continue
        if not _PLACE_RX.fullmatch(m.group()) and m.span() not in [f.span() for f in found]:
            found.append(m)
    return found


def _put(text: str, spot: re.Match, new: str) -> str:
    return text[:spot.start()] + new + text[spot.end():]


def _swap(topic: str, part: str) -> tuple[str, bool]:
    """The earlier question asked about something else: "What about Punjab?"."""
    prep = _PREP_RX.match(part)
    word = prep[2] if prep else part
    word = re.sub(r"['’]s$", "", word)
    if number := re.fullmatch(r"[\d.,]*\d\s*(%?)", part):
        olds = list(re.finditer(r"\d[\d.,]*\s*%" if number[1] else r"\d[\d.,]*\b(?!\s*%)", topic))
        if len(olds) == 1:
            return _put(topic, olds[0], part), True
    if _TIME_RX.fullmatch(part):
        old = _TIME_RX.search(topic)
        return (_put(topic, old, part) if old else f"{topic} {part}"), True
    places = _PLACE_RX.sub("", word).lower().replace("and", "").replace("or", "").strip(" ,") == ""
    names = _names(word)
    if places or (len(names) == 1 and names[0].group() == word):
        olds = list(_PLACE_RX.finditer(topic)) if places else _names(topic)
        if olds:
            return _put(topic, olds[-1], word), True
    thing = _SUBJECT_RX.match(topic)
    if thing and not prep and len((thing[1] or thing[2]).split()) <= 2 and len(word.split()) <= 2 and not _names(topic) and not _PLACE_RX.search(topic):
        return topic[: thing.start(1 if thing[1] else 2)] + word, True  # "What is python?" "What about java?"
    return (f"{topic} {part}" if prep else f"{topic}, {part}"), False


def _subject(topic: str, person: bool, place: bool, one: bool) -> str:
    """What "he", "it" or "there" stands for."""
    places = list(_PLACE_RX.finditer(topic))
    names = [n for n in _names(topic) if n.start() or not re.match(r"\s+(?:an?|the|me|my|to|about|some)\b", topic[n.end():])]  # "Plan a trip"
    if place:
        return "in " + places[-1].group() if places else ""
    if person and (who := re.match(r"^who\s+(?!is\b|was\b|are\b|were\b)(\w+\s.+)$", topic, re.I)):
        return "the person who " + who[1]
    found = None if one and re.match(r"^\w+\s+(?:are|were)\b", topic, re.I) else _SUBJECT_RX.match(topic)
    phrase = next((g for g in found.groups() if g), "") if found else ""
    if phrase and len(phrase.split()) <= 10:
        return phrase
    if names:
        return names[-1].group()
    return "" if person or not places else places[-1].group()


def _resolve(text: str, topic: str) -> Question:
    """One message, given the question before it."""
    alone = Question(text)
    if len(text) > MAX_CHARS:
        return alone
    if re.search(r"\babout\s+(?:you|yourself|me|us)\W*$", text, re.I):
        return alone
    if _AGAIN_RX.match(text):
        now = re.search(r"\b(?:right\s+)?now\b", text, re.I)
        old = _TIME_RX.search(topic) if now else None
        return Question(_put(topic, old, now.group()) if old else topic, bool(topic))
    if not topic or _SEARCH_RX.match(text):
        return alone
    if _EDIT_RX.match(text) and len(text.split()) <= 12:
        return Question("")
    if _MORE_RX.match(text):
        return Question(topic)
    if why := _WHY_RX.match(text):
        return Question(f"{topic} {why[1].lower()}")

    bare = text.strip(" ?.!")
    names = _names(bare)
    if _PLACE_RX.fullmatch(bare) or (names and names[0].group() == bare):  # "Punjab?"
        swapped, same_kind = _swap(topic, bare)
        return Question(swapped, True) if same_kind and bare.lower() != topic.lower() else alone
    if _VAGUE_RX.search(text) and len(text.split()) <= 8 and not names and not _PLACE_RX.search(text):
        return Question(f"{topic}, {bare}")

    about = _ABOUT_RX.match(text)
    prep = None if about else _PREP_RX.match(text)
    pronouns = any(rx.search(text) for rx in (_HE_RX, _IT_RX, _THEY_RX, _THERE_RX))
    if (about or prep) and not pronouns:
        part = (about[1] if about else text).strip(" ?.!")
        part = re.sub(r"\s+(?:then|too|also|instead)$", "", part, flags=re.I)
        whole = _PLACE_RX.sub("x", part)
        if len(re.findall(r"\w+", re.sub(r"\b(?:the|a|an|in|for|at|of|from|on|with|and|or)\b", " ", whole, flags=re.I))) <= 2 or (
            _names(part) and _names(part)[0].group() == part
        ):
            return Question(*_swap(topic, part))
        return Question(part) if about and re.match(r"^\W*(?:\w+\W+)*?(?:how|what)\s+about\b", text, re.I) else alone
    if not pronouns or len(text.split()) > 25 or _EMPTY_IT_RX.search(text):
        return alone

    for rx in (_HE_RX, _IT_RX, _THEY_RX, _THERE_RX):
        spot = rx.search(text)
        if not spot:
            continue
        before = text[:spot.start()]
        if _PLACE_RX.search(before) or _names(before) or re.search(r"\b(?:my|an?)\s+\w+", before, re.I):
            return alone  # "Who is Modi and where was he born?"
        subject = _subject(topic, person=rx is _HE_RX, place=rx is _THERE_RX, one=rx is _IT_RX)
        if not subject:
            return Question(f"{topic} {text}")
        word = spot.group().lower()
        if word == "there" and re.search(r"\b(?:get|go|travel|reach|drive|fly|move|been|going)\s+$", before, re.I):
            subject = "to" + subject.removeprefix("in")
        owner = word in ("his", "its", "their", "hers") or (word == "her" and re.match(r"\s+\w", text[spot.end():]) is not None)
        end = spot.end()
        if word in ("this", "that", "those", "these") and (noun := re.match(r"\s+(?:one|place|city|state|country|person|company|outfit|dress|dish|festival)\b", text[end:])):
            end += noun.end()
        return Question(text[:spot.start()] + subject + ("'s" if owner else "") + text[end:])
    return alone


def standalone_question(user_messages: list[str]) -> Question:
    """The last message as a question that can be asked, or searched for, alone."""
    topic, question = "", Question("")
    for message in user_messages[-MAX_TURNS:]:
        text = clean_question(message)
        question = _resolve(text, topic)
        kept = question.text.strip(" ?.!")
        if kept and not _CHAT_RX.match(text) and len(kept) <= MAX_CHARS:
            topic = search_request(kept) or kept
        elif len(kept) > MAX_CHARS:
            topic = ""  # pasted text: "how about now?" cannot repeat it
    return question


# A reply that may turn out to be a refusal says so in its first words
_DOUBT_RX = re.compile(r"\b(?:I|I['’]m|sorry|apolog\w+|unfortunately|unable|as\s+an\s+ai)\b", re.I)
DOUBT_CHARS, HELD_CHARS = 30, 160


def catch_refusal(events: Iterable[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    """Pass on the events of generate_reply, but stop at an answer that opens with "I can't search".

    Then the last event is ("refused", everything passed on so far, which is only thinking).
    An answer that starts with doubt is held back for a sentence or two, others hardly at all.
    """
    passed, held, state = "", "", "start"
    for kind, value in events:
        if state == "released":
            yield kind, value
            continue
        if kind == "text":
            held += value
            if state == "start" and held.lstrip().startswith("<think>"):
                state = "thinking"
            if state == "thinking":  # thoughts are shown as they come
                passed += held
                yield "text", held
                held = ""
                if "</think>" in passed:
                    state = "answer"
                continue
            answer = held.strip()
            if "<|" not in held and len(answer) < HELD_CHARS and (len(answer) < DOUBT_CHARS or _DOUBT_RX.search(answer)):
                continue
        if state != "thinking" and is_refusal(held):
            yield "refused", passed
            return
        state = "released"
        if held:
            yield "text", held
        if kind != "text":
            yield kind, value
