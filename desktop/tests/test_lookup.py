"""The reader's look-ups (Wiktionary, Wikipedia), with the web answered here."""

import pytest

from curo_desktop.curoread import lookup


def test_define_puts_the_books_language_first_and_strips_markup(monkeypatch):
    lookup.define.cache_clear()
    answer = {"en": [{"language": "English", "partOfSpeech": "Noun", "definitions": [{"definition": "a <a href='x'>house</a>"}]}],
              "ro": [{"language": "Romanian", "partOfSpeech": "Noun", "definitions": [{"definition": "house, home"}]}]}
    asked = []
    monkeypatch.setattr(lookup, "_get", lambda url: asked.append(url) or answer)
    got = lookup.define("Casa,", "ro")
    assert got[0]["language"] == "Romanian" and got[1]["meanings"] == ["a house"]
    assert asked[0].endswith("/definition/Casa")


def test_define_says_when_there_is_nothing(monkeypatch):
    lookup.define.cache_clear()

    def none(url):
        raise lookup.LookupFailed("Nothing found")

    monkeypatch.setattr(lookup, "_get", none)
    with pytest.raises(lookup.LookupFailed, match="No entry"):
        lookup.define("qwzx", "en")


def test_wikipedia_tries_the_books_language_then_english(monkeypatch):
    lookup.wikipedia.cache_clear()

    def get(url):
        if "//ro." in url:
            raise lookup.LookupFailed("Nothing found")
        return {"title": "Solenoid", "extract": "A novel.", "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Solenoid"}}}

    monkeypatch.setattr(lookup, "_get", get)
    assert lookup.wikipedia("Solenoid", "ro")["text"] == "A novel."


def test_the_books_language():
    assert lookup.language({"language": "rum"}) == "ro" and lookup.language({}) == "en" and lookup.language({"language": ["fr"]}) == "fr"
