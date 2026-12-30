"""The server must not force a web search when the message already holds the data."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "modal"))
from _query_classifier import needs_web_search, needs_web_search_contextual  # noqa: E402


@pytest.mark.parametrize("text", [
    "Plot snacks sold today: samosa 40, dosa 22, idli 31",
    "Bird counts from this morning: sparrow 31, crow 12, myna 24, kite 3. A bar graph would help.",
    "I'd love a picture of my savings growth: 2021 1500, 2022 2300, 2023 2100, 2024 3900",
    "Can you visualise monthly rainfall? Feb was 216, Mar was 250 and Apr was 28",
    "Month,Cairo,Oslo\nMay,29,33\nJun,-9,12",
    "Turn this into a card. Asha works in sales in Osaka, joined in 2026 and is on extension 399.",
])
def test_own_data_is_not_searched(text):
    assert needs_web_search(text)[0] is False


@pytest.mark.parametrize("text", [
    "What's the weather in Mumbai today?",
    "who is the current president of France",
    "population of India in 2022, 2023 and 2024",
    "Who won the World Cup in 2010, the Euros in 2012 and the Olympics in 2016?",
    "Summarise this week's news from Delhi",
    "Make a chart of the gold price this year",
    "bitcoin price today",
    "What is the latest iPhone 17 price in India and the US right now?",
])
def test_live_questions_are_still_searched(text):
    assert needs_web_search(text)[0] is True


def test_contextual_path_uses_the_same_rule():
    text = "Compare temperature today: Oslo -3, Cairo 31, Lima 19"
    assert needs_web_search_contextual([{"role": "user", "content": text}])[0] is False


@pytest.mark.parametrize("query, day", [
    ("News yesterday", "2026-12-30"),
    ("News today", "2026-12-31"),
    ("News tomorrow", "2027-01-01"),
    ("News tonight", "2026-12-31"),
])
def test_relative_queries_use_reader_date(query, day):
    from datetime import date
    assert needs_web_search(query, today=date(2026, 12, 31)) == (True, f"{query} ({day})")


@pytest.mark.parametrize("query", [
    "weather in Delhi today", "Mumbai weather tomorrow", "weather Sydney today", "headlines in Japan yesterday",
    "FIFA World Cup 1998", "weather on January 2", "prices on 30 May", "concert on 01/02/2020", "news 2024-12-20",
])
def test_explicit_place_or_date_is_not_rewritten_in_a_different_zone(query):
    from datetime import date
    from _query_classifier import anchor_query
    assert anchor_query(query, date(2026, 12, 31)) == query


def test_independent_news_question_after_greeting_and_identity_followup():
    from datetime import date
    today = date(2026, 12, 31)
    def ask(prior, text):
        return needs_web_search_contextual([{"role": "user", "content": prior},
                                            {"role": "assistant", "content": "Manmohan Sharma."},
                                            {"role": "user", "content": text}], today=today)
    assert ask("Hi", "Weather in Tokyo today?") == (True, "Weather in Tokyo today")
    assert ask("Hi", "News this week?") == (True, "News this week 2026")
    assert ask("Who made you?", "Tell me more about him") == (False, "")
    assert ask("Who made you?", "What time is it in Seoul?")[0]


@pytest.mark.parametrize("text", [
    "What does the idiom ‘here today, gone tomorrow’ mean?",
    "Explain the expression \"the time is now\".",
    "What does 'the present' mean?",
    "What’s the meaning of the phrase “yesterday’s news”?",
    "In English grammar, how do the simple past and present perfect differ?",
    "Explain the present continuous tense.",
    "Write a four-line poem about the queen of the bees.",
    "Write me a short story about tomorrow.",
])
def test_language_and_creative_requests_stay_local(text):
    assert not needs_web_search_contextual([{"role": "user", "content": text}])[0]


@pytest.mark.parametrize("text", [
    "What does the current president of India do?",
    "What is the weather in Delhi today?",
    "What does the new forecast mean for Mumbai tomorrow?",
    "What does 'yesterday' mean? What is today's gold price?",
    "Search online for the phrase 'now or never'.",
    "Who is the present prime minister of India?",
    "What is the latest release of the book 'Tomorrow'?",
])
def test_language_disambiguation_preserves_live_questions(text):
    assert needs_web_search(text)[0]


# ---- Follow-ups: what a short message means in its conversation ------------------

from _followup import asks_for_a_fact, catch_refusal, clean_question, is_private, is_refusal, search_request, standalone_question  # noqa: E402

KERALA = "Hey, can you like what's a traditional outfit for Kerala?"
OUTFIT = "what's a traditional outfit for Kerala"


@pytest.mark.parametrize("messages, meaning", [
    ([KERALA, "How about now?"], OUTFIT),
    ([KERALA, "can you search it now"], OUTFIT),
    ([KERALA, "I turned on web search"], OUTFIT),
    ([KERALA, "thanks", "try again"], OUTFIT),
    ([KERALA, "what about tamil nadu"], "what's a traditional outfit for tamil nadu"),
    ([KERALA, "What about Punjab?", "How about now?"], "what's a traditional outfit for Punjab"),
    (["Weather in Delhi today?", "what about tomorrow?"], "Weather in Delhi tomorrow"),
    (["Who is the president of France?", "And Germany?"], "Who is the president of Germany"),
    (["When did India win the World Cup?", "what about Brazil?"], "When did Brazil win the World Cup"),
    (["Who is Narendra Modi?", "what about Rahul Gandhi?"], "Who is Rahul Gandhi"),
    (["What are the best places to visit in Rajasthan?", "ok what abt gujarat then"], "What are the best places to visit in gujarat"),
    (["What are the best places to visit in Rajasthan?", "Kerala?"], "What are the best places to visit in Kerala"),
    (["What is 18% of 2400?", "and 20%?"], "What is 20% of 2400"),
    (["what is python", "what about java"], "what is java"),
    (["केरल की पारंपरिक पोशाक क्या है?", "अब?"], "केरल की पारंपरिक पोशाक क्या है"),
])
def test_a_follow_up_becomes_the_question_it_stands_for(messages, meaning):
    question = standalone_question(messages)
    assert (question.text, question.changed) == (meaning, True)


@pytest.mark.parametrize("messages, query", [
    ([KERALA, "How about now?", "and for men?"], f"{OUTFIT} for men"),
    ([KERALA, "What do women wear there?"], "What do women wear in Kerala?"),
    (["Who is Narendra Modi?", "how old is he?"], "how old is Narendra Modi?"),
    (["Who is the president of France?", "How old is he?"], "How old is the president of France?"),
    (["Tell me about Onam", "what do people eat during it?"], "what do people eat during Onam?"),
    ([KERALA, "how do I get there?"], "how do I get to Kerala?"),
    (["Best places in Goa?", "which one is the cheapest?"], "Best places in Goa, which one is the cheapest"),
    (["Who founded Microsoft?", "when did he leave?"], "when did the person who founded Microsoft leave?"),
    ([KERALA, "why?"], f"{OUTFIT} why"),
])
def test_a_search_gets_the_missing_words(messages, query):
    question = standalone_question(messages)
    assert (question.text, question.changed) == (query, False)  # the model still reads the user's own words


@pytest.mark.parametrize("text", [
    "Who is the CEO of Microsoft?", "Is it raining in Delhi?", "What is the movie that won the Oscar in 2020?", "and what is 7+8?",
    "Who is Rahul Gandhi and where was he born?", "How are you?", "Write a poem about the sea", "What time is it?",
    "What about you?" , "How many days are there in a leap year?", "Is there a train from Pune to Goa?", "in python how do I sort a list",
])
def test_a_message_that_stands_alone_is_kept(text):
    question = standalone_question([KERALA, text])
    assert (question.text, question.changed) == (text, False)


@pytest.mark.parametrize("text", ["make it shorter", "Translate that to Hindi", "in simple words please", "can you rewrite it as a table"])
def test_work_on_the_last_answer_is_not_a_search(text):
    assert standalone_question([KERALA, text]) == standalone_question([])


def test_nothing_is_made_up_without_an_earlier_question():
    assert standalone_question(["hi", "How about now?"]).text == ""
    assert standalone_question([KERALA, "word " * 200, "How about now?"]).text == ""  # pasted text is not a search


def test_filler_and_orders_to_search():
    assert clean_question(KERALA) == OUTFIT + "?"
    assert clean_question("hello world program in python") == "hello world program in python"
    assert search_request("search for best biryani in Hyderabad") == "best biryani in Hyderabad"
    assert not any(map(search_request, ("google stock price", "search algorithm in python", "search for bugs in my code")))


@pytest.mark.parametrize("text, refused", [
    ("I'm sorry, but I can't search the web right now.", True), ("I cannot browse the internet.", True),
    ("As an AI, I am unable to access current data.", True), ("I don’t have access to real-time information.", True),
    ("Kerala's traditional outfit is the mundu.", False), ("I can't tell you that.", False), ("You are able to search the web.", False),
    ("There is no search function in Java lists.", False),
])
def test_refusals_to_search_are_recognised(text, refused):
    assert is_refusal(text) is refused


def events(text, size=3):
    return [("text", text[i:i + size]) for i in range(0, len(text), size)] + [("done", "stop")]


def test_a_refusal_is_caught_before_it_is_shown():
    refusal = "I'm sorry, but I can't search the web right now. Try later."
    assert list(catch_refusal(events(refusal))) == [("refused", "")]
    out = list(catch_refusal(events("<think>Let me see.</think>" + refusal)))
    assert out[-1][0] == "refused" and out[-1][1].startswith("<think>Let me see.</think>")
    assert "".join(v for k, v in out[:-1]) == out[-1][1] and "sorry" not in out[-1][1]


@pytest.mark.parametrize("text", [
    "The mundu is worn in Kerala. " * 9, "Hi", "", "I think it is the mundu, a white cloth. " * 9, "<think>I can't search.</think>It is the mundu.",
    '<|python_start|>{"tool":"web_search"}<|python_end|>', "<think>cut off", "I can help.",
])
def test_other_replies_pass_unchanged(text):
    out = list(catch_refusal(events(text)))
    assert "".join(v for k, v in out if k == "text") == text and out[-1] == ("done", "stop")


@pytest.mark.parametrize("text", [
    "what's a traditional outfit for Kerala?", "what do people eat in tamil nadu", "Where is the Hampi temple?", "Who wrote Godan?",
    "When was Akbar born?", "What is the capital of Bhutan?", "Tell me about the Taj Mahal", "how tall is Mount Everest",
    "What are the best places to visit in Rajasthan?", "who invented the telephone", "Which festival is celebrated in Nagaland?",
])
def test_questions_about_the_world_are_facts(text):
    assert asks_for_a_fact(text)


@pytest.mark.parametrize("text", [
    "Write a poem about Kerala", "What is recursion?", "How do I reverse a list in Python?", "What should I cook tonight?", "hi", "thanks",
    "What is 12 * 4?", "Can you plan a trip to Goa for me?", "Explain photosynthesis", "What is love?", "I live in Pune.", "make it shorter",
    "What is your favourite place in India?", "Which function sorts an array in Java?", "How are you?", "Solve x + 3 = 10",
])
def test_other_requests_are_not_facts(text):
    assert not asks_for_a_fact(text)


@pytest.mark.parametrize("text", [
    "If Rahul has 3 apples and gives 1 to Priya, how many are left?", "A train leaves Delhi at 9 and reaches Agra at 12. How long did it take?",
    "Rahul is 5 years older than Priya, who is 12. How old is Rahul?", "Suppose Asha runs to Pune. How far is it?",
    "Priya has two cats and buys three more. How many cats does Priya have?",
])
def test_stories_with_their_own_numbers_are_not_facts(text):
    assert not asks_for_a_fact(text)


def test_years_are_not_a_story():
    assert asks_for_a_fact("Who won the World Cup in 2010 and 2014?")


@pytest.mark.parametrize("messages", [
    ["My friend Asha is allergic to peanuts.", "What did Asha say earlier?"], ["Asha Patel joined our team today", "Where was Asha born?"],
    ["my sister meena loves mangoes", "who is meena?"], ["What is Rahul Sharma's phone number?"], ["Where does Rahul Sharma live?"],
    ["Rahul moved to Pune. When did Rahul move?"],
])
def test_people_the_user_talks_about_are_private(messages):
    assert is_private(messages[-1], messages)


@pytest.mark.parametrize("messages", [
    [KERALA], ["Who is Narendra Modi?", "When was Narendra Modi born?"], ["Tell me about Virat Kohli", "Where was Virat Kohli born?"],
    ["My friend Asha is allergic to peanuts.", "Who is the president of France?"], ["I am going to Kerala", "What is a traditional outfit for Kerala?"],
    ["search for Narendra Modi", "How old is Narendra Modi?"], ["What about Rahul Gandhi", "Who is Rahul Gandhi"],
])
def test_public_questions_are_not_private(messages):
    assert not is_private(messages[-1], messages)
