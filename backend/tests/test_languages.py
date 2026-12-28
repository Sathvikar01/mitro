"""Every language has all that the app needs, and Mitro understands what a reader says in it."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from string import Formatter
from typing import Any

import pytest
from conftest import FakeTelegram, Reader, chat_id, reply, update
from test_companion import LETTER, brief

from mitro.ai.prompts import brief_system_prompt, recap_system_prompt
from mitro.ai.retrieval import Passage, is_english
from mitro.ai.routing import choose_route
from mitro.ai.sarvam import BCP47, VOICE
from mitro.ai.speech import _SHORT
from mitro.ai.validation import InvalidAnswer, check_answer, script_share
from mitro.companion.assembly import sentences
from mitro.companion.briefing import check_brief
from mitro.companion.pause import pause_days, wants_again
from mitro.companion.plan import minutes_in
from mitro.companion.replies import choose_way
from mitro.companion.telegram import ask_text
from mitro.languages import _FILES, CODES, LANGUAGES, language_of, texts
from mitro.memory.recall import asks_for_example, is_wish

NEW = [code for code in CODES if code not in ("en", "kn", "hi")]
ENGLISH = _FILES["en"].TEXT
# These stand between English words on purpose.
LATIN = r"\{\w+\}|/\w+|\b(?:Mitro|Mira|AI|History|Settings)\b"


def flat(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    return [
        text
        for part in (value.values() if isinstance(value, dict) else value)
        for text in flat(part)
    ]


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


@pytest.mark.parametrize("code", CODES)
def test_each_language_has_every_sentence_with_the_same_fields(code: str) -> None:
    own = _FILES[code].TEXT
    assert own.keys() == ENGLISH.keys()
    for key, english in ENGLISH.items():
        assert type(own[key]) is type(english), key
        if isinstance(english, dict):
            assert own[key].keys() == english.keys(), key
        pairs = list(zip(flat(own[key]), flat(english), strict=True))
        assert [fields(one) for one, _ in pairs] == [fields(two) for _, two in pairs], key
        # A part that is joined to another one brings its own space.
        assert all(one[:1].isspace() == two[:1].isspace() for one, two in pairs), key


@pytest.mark.parametrize("code", CODES)
def test_each_sentence_is_in_the_script_of_its_language(code: str) -> None:
    """A letter of a neighbour script looks almost the same, and a font or a voice fails on it."""
    low, high = LANGUAGES[code].block
    for key, value in _FILES[code].TEXT.items():
        for text in flat(value):
            plain = re.sub(LATIN, "", text) if code != "en" else text
            letters = [
                c for c in plain if c.isalpha() or (0x900 <= ord(c) <= 0xDFF and c not in "।॥")
            ]
            assert letters and all(low <= ord(c) <= high for c in letters), (key, text)


@pytest.mark.parametrize("code", NEW)
def test_each_rule_is_in_the_script_of_its_language(code: str) -> None:
    low, high = LANGUAGES[code].block
    file = _FILES[code]
    assert file.RULES.keys() == _FILES["te"].RULES.keys()
    for text in [*file.RULES.values(), *file.NUMBERS]:
        assert all(low <= ord(c) <= high for c in text if 0x900 <= ord(c) <= 0xDFF), text


def test_each_language_has_a_code_and_a_voice_of_its_own() -> None:
    assert tuple(LANGUAGES) == CODES
    assert BCP47["or"] == "od-IN"
    assert _SHORT["od-IN"] == _SHORT["or-IN"] == "or"
    assert all(_SHORT[BCP47[code]] == code for code in CODES)
    assert all(f"_{code}_" in VOICE[code] for code in CODES) and len(set(VOICE.values())) == 11


def test_the_database_allows_exactly_these_languages(
    sql: Callable[..., list[dict[str, Any]]],
) -> None:
    rules = sql(
        "select conrelid::regclass::text as name, pg_get_constraintdef(oid) as rule"
        " from pg_constraint where contype = 'c' and pg_get_constraintdef(oid) like '%%''kn''%%'"
    )
    assert {r["name"].split(".")[-1] for r in rules} == {
        "profiles", "briefings", "briefing_scenes", "connections", "chapter_recaps",
    }  # fmt: skip
    for rule in rules:
        assert set(re.findall(r"'(\w+)'", rule["rule"])) == set(CODES), rule["name"]


@pytest.mark.parametrize("code", CODES)
def test_the_examples_of_the_prompts_pass_the_checks_of_the_app(code: str) -> None:
    for prompt in (brief_system_prompt(code), recap_system_prompt(code)):
        assert not re.search(r"[{}]", prompt) and LANGUAGES[code].name in prompt
    scene, question = texts("brief_example")[code]
    page = Passage(uuid.uuid4(), 1, LETTER, "paragraph", "One")
    raw = brief(scene, "Meera found a torn letter", question, names="Mira")
    assert check_brief(raw, [page], code).question == question
    assert len(sentences(scene)) == 2


@pytest.mark.parametrize("code", CODES)
def test_a_reader_can_choose_each_language(reader: Reader, code: str) -> None:
    statement = {"event_type": "PREFERENCE_STATED", "preference": "answer_language", "value": code}
    body = {"statement": statement, "idempotency_key": uuid.uuid4().hex}
    assert (
        reader.client.post("/api/v1/statements", json=body, headers=reader.headers).status_code
        == 201
    )
    assert reader.ok("GET", "/me")["answer_language"] == code


# What a reader says ------------------------------------------------------------------------

SAID: dict[str, dict[str, Any]] = {
    "te": {
        "stop": ["ఆపండి", "సందేశాలు వద్దు"],
        "days": {"ఈ రోజు వద్దు": 1, "రేపు గుర్తు చేయండి": 1, "మూడు రోజులు సందేశాలు వద్దు": 3, "ఒక వారం వద్దు": 7, "విరామం": 7},
        "again": "సందేశాలు మళ్ళీ పంపండి",
        "recap": ["ఇప్పటివరకు కథ చెప్పండి", "సారాంశం కావాలి", "ఇప్పటివరకు ఏమి జరిగింది?"],
        "answer": "మీరా దీపం ఎందుకు తెచ్చింది",
        "noted": ["ఈ కథ నాకు నచ్చింది", "ఈ రోజు దీపం వద్దు అని మీరా చెప్పింది", "ఆమె పది నిమిషాలు ఎదురుచూసి వెళ్ళిపోయింది", "గేటు దగ్గర ఎవరూ లేరు"],
        "spoiler": ["తర్వాత ఏమి జరుగుతుంది?", "కథ ఎలా ముగుస్తుంది?"],
        "past": "గేటు దగ్గర ఏమి జరిగింది?",
        "translate": "దీన్ని అనువాదం చేయండి",
        "me": ("Mira ఇంటికి వెళ్ళింది. నా భర్త లేఖ చూడలేదు.", "Mira ఇంటికి వెళ్ళింది. ఆమె నాన్న లేఖ చూడలేదు."),
    },
    "ta": {
        "stop": ["நிறுத்துங்கள்", "செய்திகள் வேண்டாம்"],
        "days": {"இன்று வேண்டாம்": 1, "நாளை நினைவூட்டுங்கள்": 1, "மூன்று நாட்களுக்கு செய்தி வேண்டாம்": 3, "ஒரு வாரம் வேண்டாம்": 7, "இடைவேளை வேண்டும்": 7},
        "again": "மீண்டும் செய்திகளை அனுப்புங்கள்",
        "recap": ["இதுவரை நடந்த கதை சொல்லுங்கள்", "சுருக்கம் வேண்டும்", "இதுவரை என்ன நடந்தது?"],
        "answer": "மீரா விளக்கை ஏன் கொண்டு வந்தாள்",
        "noted": ["இந்தக் கதை எனக்குப் பிடிக்கும்", "இன்று விளக்கு வேண்டாம் என்று மீரா சொன்னாள்", "அவள் பத்து நிமிடங்கள் காத்திருந்து பின் சென்றாள்", "வாசல் அருகே யாரும் இல்லை"],
        "spoiler": ["அடுத்து என்ன நடக்கும்?", "கதை எப்படி முடியும்?"],
        "past": "வாசல் அருகே என்ன நடந்தது?",
        "translate": "இதை மொழிபெயர்க்கவும்",
        "me": ("Mira வீட்டிற்குச் சென்றாள். என் கணவர் கடிதத்தைப் பார்க்கவில்லை.", "Mira வீட்டிற்குச் சென்றாள். என்ன நடந்தது என்று அவள் பார்க்கவில்லை."),
    },
    "ml": {
        "stop": ["നിർത്തൂ", "സന്ദേശങ്ങൾ വേണ്ട"],
        "days": {"ഇന്ന് വേണ്ട": 1, "നാളെ ഓർമ്മിപ്പിക്കൂ": 1, "മൂന്ന് ദിവസത്തേക്ക് സന്ദേശങ്ങൾ വേണ്ട": 3, "ഒരാഴ്ച വേണ്ട": 7, "ഒരു ആഴ്ച വേണ്ട": 7, "ഇടവേള വേണം": 7},
        "again": "സന്ദേശങ്ങൾ വീണ്ടും തുടങ്ങൂ",
        "recap": ["ഇതുവരെയുള്ള കഥ പറയൂ", "സംഗ്രഹം തരൂ", "ഇതുവരെ എന്ത് സംഭവിച്ചു?"],
        "answer": "മീര വിളക്ക് എന്തിന് കൊണ്ടുവന്നു",
        "noted": ["ഈ കഥ എനിക്ക് ഇഷ്ടമായി", "ഇന്ന് വിളക്ക് വേണ്ട എന്ന് മീര പറഞ്ഞു", "അവൾ പത്ത് മിനിറ്റ് കാത്തുനിന്ന് പിന്നെ പോയി", "ഗേറ്റിനടുത്ത് ആരും ഇല്ല"],
        "spoiler": ["ഇനി എന്ത് സംഭവിക്കും?", "കഥ എങ്ങനെ അവസാനിക്കും?"],
        "past": "ഗേറ്റിനടുത്ത് എന്ത് സംഭവിച്ചു?",
        "translate": "ഇത് വിവർത്തനം ചെയ്യൂ",
        "me": ("Mira വീട്ടിലേക്ക് പോയി. എന്റെ ഭർത്താവ് കത്ത് കണ്ടില്ല.", "Mira വീട്ടിലേക്ക് പോയി. എന്നിട്ടും അവൾ കത്ത് കണ്ടില്ല."),
    },
    "mr": {
        "stop": ["थांबवा", "संदेश नकोत"],
        "days": {"आज नको": 1, "उद्या आठवण करा": 1, "तीन दिवस संदेश नकोत": 3, "एक आठवडा नको": 7, "विराम हवा": 7},
        "again": "संदेश पुन्हा सुरू करा",
        "recap": ["आतापर्यंतची गोष्ट सांगा", "सारांश द्या", "आतापर्यंत काय झाले?"],
        "answer": "मीराने दिवा कशासाठी आणला",
        "noted": ["ही गोष्ट मला आवडली", "आज दिवा नको असे मीरा म्हणाली", "ती दहा मिनिटे थांबून मग निघून गेली", "फाटकाजवळ कोणीही नव्हते"],
        "spoiler": ["पुढे काय होईल?", "गोष्ट कशी संपते?"],
        "past": "फाटकाजवळ काय झाले?",
        "translate": "याचे भाषांतर करा",
        "me": ("Mira घरी गेली. माझ्या नवऱ्याने पत्र पाहिले नाही.", "Mira घरी गेली. तिच्या नवऱ्याने पत्र पाहिले नाही."),
    },
    "bn": {
        "stop": ["বন্ধ করুন", "মেসেজ পাঠাবেন না"],
        "days": {"আজ না": 1, "কাল মনে করিয়ে দিন": 1, "তিন দিন মেসেজ পাঠাবেন না": 3, "এক সপ্তাহের জন্য বন্ধ রাখুন": 7, "বিরতি চাই": 7},
        "again": "আবার মেসেজ পাঠান",
        "recap": ["এ পর্যন্ত গল্প বলুন", "সারাংশ চাই", "এ পর্যন্ত কী হয়েছে?"],
        "answer": "মীরা প্রদীপটা কেন এনেছিল",
        "noted": ["এই গল্পটা ভালো লাগল", "আজ প্রদীপ না জ্বালাতে মীরা বলল", "সে দশ মিনিট অপেক্ষা করে তারপর চলে গেল", "ফটকের কাছে কেউ ছিল না"],
        "spoiler": ["এরপর কী হবে?", "গল্পটা কীভাবে শেষ হয়?"],
        "past": "ফটকের কাছে কী হয়েছিল?",
        "translate": "এটা অনুবাদ করুন",
        "me": ("Mira বাড়ি গেল। আমার স্বামী চিঠিটা দেখেননি।", "Mira বাড়ি গেল। সে আমগাছের নিচে চিঠিটা দেখেনি।"),
    },
    "gu": {
        "stop": ["બંધ કરો", "સંદેશા ન મોકલો"],
        "days": {"આજે નહીં": 1, "કાલે યાદ કરાવજો": 1, "ત્રણ દિવસ સુધી સંદેશા ન મોકલો": 3, "એક અઠવાડિયા માટે બંધ રાખો": 7, "વિરામ જોઈએ": 7},
        "again": "સંદેશા ફરી શરૂ કરો",
        "recap": ["અત્યાર સુધીની વાર્તા કહો", "સારાંશ આપો", "અત્યાર સુધી શું થયું?"],
        "answer": "મીરા દીવો શા માટે લાવી",
        "noted": ["આ વાર્તા ખૂબ ગમી", "આજે દીવો નહીં એમ મીરાએ કહ્યું", "તે દસ મિનિટ રાહ જોઈને પછી ચાલી ગઈ", "દરવાજા પાસે કોઈ નહોતું"],
        "spoiler": ["આગળ શું થશે?", "વાર્તા કેવી રીતે પૂરી થાય છે?"],
        "past": "દરવાજા પાસે શું થયું?",
        "translate": "આનો અનુવાદ કરો",
        "me": ("Mira ઘરે ગઈ. મારા પતિએ પત્ર જોયો નહીં.", "Mira ઘરે ગઈ. તેના પતિએ પત્ર જોયો નહીં."),
    },
    "pa": {
        "stop": ["ਬੰਦ ਕਰੋ", "ਸੁਨੇਹੇ ਨਾ ਭੇਜੋ"],
        "days": {"ਅੱਜ ਨਹੀਂ": 1, "ਕੱਲ੍ਹ ਯਾਦ ਕਰਵਾਉਣਾ": 1, "ਤਿੰਨ ਦਿਨ ਸੁਨੇਹੇ ਨਾ ਭੇਜੋ": 3, "ਇੱਕ ਹਫ਼ਤੇ ਲਈ ਬੰਦ ਰੱਖੋ": 7, "ਇੱਕ ਹਫਤਾ ਨਹੀਂ": 7, "ਵਿਰਾਮ ਚਾਹੀਦਾ ਹੈ": 7},
        "again": "ਸੁਨੇਹੇ ਫਿਰ ਸ਼ੁਰੂ ਕਰੋ",
        "recap": ["ਹੁਣ ਤੱਕ ਦੀ ਕਹਾਣੀ ਸੁਣਾਓ", "ਮੈਨੂੰ ਸਾਰ ਦਿਓ", "ਹੁਣ ਤੱਕ ਕੀ ਹੋਇਆ?"],
        "answer": "ਮੀਰਾ ਦੀਵਾ ਕਿਉਂ ਲਿਆਈ",
        "noted": ["ਇਹ ਕਹਾਣੀ ਬਹੁਤ ਚੰਗੀ ਲੱਗੀ", "ਅੱਜ ਦੀਵਾ ਨਹੀਂ ਜਗਾਉਣਾ ਮੀਰਾ ਨੇ ਕਿਹਾ", "ਉਹ ਦਸ ਮਿੰਟ ਉਡੀਕ ਕਰਕੇ ਫਿਰ ਚਲੀ ਗਈ", "ਫਾਟਕ ਕੋਲ ਕੋਈ ਨਹੀਂ ਸੀ"],
        "spoiler": ["ਅੱਗੇ ਕੀ ਹੋਵੇਗਾ?", "ਕਹਾਣੀ ਕਿਵੇਂ ਖ਼ਤਮ ਹੁੰਦੀ ਹੈ?"],
        "past": "ਫਾਟਕ ਕੋਲ ਕੀ ਹੋਇਆ ਸੀ?",
        "translate": "ਇਸ ਦਾ ਅਨੁਵਾਦ ਕਰੋ",
        "me": ("Mira ਘਰ ਗਈ। ਮੇਰੇ ਪਤੀ ਨੇ ਚਿੱਠੀ ਨਹੀਂ ਦੇਖੀ।", "Mira ਘਰ ਗਈ। ਉਸ ਦੇ ਪਤੀ ਨੇ ਚਿੱਠੀ ਨਹੀਂ ਦੇਖੀ।"),
    },
    "or": {
        "stop": ["ବନ୍ଦ କରନ୍ତୁ", "ସନ୍ଦେଶ ପଠାନ୍ତୁ ନାହିଁ"],
        "days": {"ଆଜି ନାହିଁ": 1, "କାଲି ମନେ ପକାନ୍ତୁ": 1, "ତିନି ଦିନ ପାଇଁ ସନ୍ଦେଶ ପଠାନ୍ତୁ ନାହିଁ": 3, "ଏକ ସପ୍ତାହ ବନ୍ଦ ରଖନ୍ତୁ": 7, "ବିରତି ଦରକାର": 7},
        "again": "ସନ୍ଦେଶ ପୁଣି ଆରମ୍ଭ କରନ୍ତୁ",
        "recap": ["ଏପର୍ଯ୍ୟନ୍ତର କାହାଣୀ କୁହନ୍ତୁ", "ସାରାଂଶ ଦିଅନ୍ତୁ", "ଏପର୍ଯ୍ୟନ୍ତ କ'ଣ ହେଲା?"],
        "answer": "ମୀରା ଦୀପ କାହିଁକି ଆଣିଲା",
        "noted": ["ଏହି କାହାଣୀ ବହୁତ ଭଲ ଲାଗିଲା", "ଆଜି ଦୀପ ନାହିଁ ବୋଲି ମୀରା କହିଲା", "ସେ ଦଶ ମିନିଟ ଅପେକ୍ଷା କରି ଚାଲିଗଲା", "ଫାଟକ ପାଖରେ କେହି ନଥିଲେ"],
        "spoiler": ["ଆଗକୁ କ'ଣ ହେବ?", "କାହାଣୀ କିପରି ଶେଷ ହୁଏ?"],
        "past": "ଫାଟକ ପାଖରେ କ'ଣ ହେଲା?",
        "translate": "ଏହାର ଅନୁବାଦ କରନ୍ତୁ",
        "me": ("Mira ଘରକୁ ଗଲା। ମୋ ସ୍ୱାମୀ ଚିଠି ଦେଖିଲେ ନାହିଁ।", "Mira ଘରକୁ ଗଲା। ତା ସ୍ୱାମୀ ଚିଠି ଦେଖିଲେ ନାହିଁ।"),
    },
}  # fmt: skip


def test_each_new_language_has_examples() -> None:
    assert list(SAID) == NEW


@pytest.mark.parametrize("code", NEW)
def test_an_order_to_the_app_is_understood(code: str) -> None:
    said = SAID[code]
    assert [choose_way(text) for text in said["stop"]] == ["paused", "paused"]
    assert {text: pause_days(text) for text in said["days"]} == said["days"]
    assert {choose_way(text) for text in said["days"]} == {"quiet"}
    assert wants_again(said["again"]) and choose_way(said["again"]) == "resumed"
    assert [choose_way(text) for text in said["recap"]] == ["recap"] * 3


@pytest.mark.parametrize("code", NEW)
def test_a_thought_about_the_book_is_never_an_order(code: str) -> None:
    assert {text: choose_way(text) for text in SAID[code]["noted"]} == dict.fromkeys(
        SAID[code]["noted"], "noted"
    )
    assert choose_way(SAID[code]["answer"]) == "answer"


@pytest.mark.parametrize("code", [c for c in CODES if c != "en"])
def test_the_example_of_the_help_text_makes_a_plan(code: str) -> None:
    example = re.search(r"“(.+?)”", _FILES[code].TEXT["help"])
    assert example and minutes_in(example[1]) == 10
    assert choose_way(example[1]) == "plan"


@pytest.mark.parametrize("code", NEW)
def test_a_question_goes_the_right_way(code: str) -> None:
    said = SAID[code]
    for text in said["spoiler"]:
        assert choose_route(text, has_selection=False, finished=False) == "spoiler_request", text
        assert choose_route(text, has_selection=False, finished=True) == "ask_book"
    assert choose_route(said["past"], has_selection=False, finished=False) == "ask_book"
    route = choose_route(said["translate"], has_selection=True, finished=False)
    assert route == "translate_selection"
    name = LANGUAGES[code].name
    assert choose_route(f"Say it in {name}", has_selection=True, finished=False) == route
    assert is_wish("preference", f"Prefers {name}.", typed=False)
    assert not is_english(said["past"])


@pytest.mark.parametrize("code", NEW)
def test_mitro_is_no_person_in_the_book(code: str) -> None:
    page = Passage(uuid.uuid4(), 1, LETTER, "paragraph", "One")
    question = texts("brief_example")[code][1]
    wrong, right = SAID[code]["me"]
    with pytest.raises(InvalidAnswer, match="not a person in the book"):
        check_brief(brief(wrong, "Meera found a torn letter", question, "Mira"), [page], code)
    assert check_brief(brief(right, "Meera found a torn letter", question, "Mira"), [page], code)
    mixed = right.replace("Mira ", right.split()[1] + "house ")
    with pytest.raises(InvalidAnswer, match="two scripts"):
        check_brief(brief(mixed, "Meera found a torn letter", question, "Mira"), [page], code)


@pytest.mark.parametrize("code", NEW)
def test_an_answer_in_another_script_is_refused(code: str) -> None:
    raw = reply(SAID[code]["me"][1], "P1 | Meera found a torn letter")
    assert check_answer(raw, {"P1": LETTER}, code).status == "answered"
    other = "kn" if code != "kn" else "te"
    assert script_share(SAID[code]["me"][1], other) < 0.1
    with pytest.raises(InvalidAnswer, match="language and script"):
        check_answer(raw, {"P1": LETTER}, other)


@pytest.mark.parametrize("code", NEW)
def test_the_script_tells_the_language(code: str) -> None:
    for text in (*SAID[code]["noted"], SAID[code]["answer"]):
        assert language_of(text, code) == code
    if code != "mr":
        assert language_of(SAID[code]["answer"], "en") == code


@pytest.mark.parametrize(
    ("text", "usual", "language"),
    [
        ("ही गोष्ट मला आवडली", "en", "mr"),
        ("गेटजवळ काय झाले?", "hi", "mr"),
        ("मुझे यह कहानी पसंद है", "mr", "hi"),
        ("गेट के पास क्या हुआ?", "en", "hi"),
        ("सारांश", "mr", "mr"),  # A word of both languages.
        ("सारांश", "hi", "hi"),
        ("सारांश", "te", "hi"),
        ("naaku padi nimishalu", "te", "te"),
        ("Hello।", "ta", "ta"),
    ],
)
def test_hindi_and_marathi_share_a_script(text: str, usual: str, language: str) -> None:
    assert language_of(text, usual) == language


@pytest.mark.parametrize("code", NEW)
def test_a_wish_for_an_example_is_found(code: str) -> None:
    word = {
        "te": "ఉదాహరణతో చెప్పండి", "ta": "உதாரணத்துடன் சொல்லுங்கள்", "ml": "ഉദാഹരണം സഹിതം പറയൂ",
        "mr": "उदाहरण देऊन सांगा", "bn": "উদাহরণ দিয়ে বলুন", "gu": "ઉદાહરણ સાથે કહો",
        "pa": "ਉਦਾਹਰਨ ਦੇ ਕੇ ਦੱਸੋ", "or": "ଉଦାହରଣ ଦେଇ କୁହନ୍ତୁ",
    }[code]  # fmt: skip
    assert asks_for_example(word)


# The chat ----------------------------------------------------------------------------------


def test_the_chat_asks_in_the_language_of_the_phone_too(
    reader: Reader, telegram: FakeTelegram
) -> None:
    always = ask_text("a***@example.test", "en")
    assert always == ask_text("a***@example.test", "") == ask_text("a***@example.test", "fr")
    assert always.count("/yes") == 3
    code = reader.ok("POST", "/companion/telegram/link")["url"].split("start=")[1]
    update(
        reader, chat_id(), text=f"/start {code}", **{"from": {"id": 1, "language_code": "te-IN"}}
    )
    assert telegram.text.count("/yes") == 4 and "ఖాతా" in telegram.text
