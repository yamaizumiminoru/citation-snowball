"""Small, dependency-free Japanese matching helpers. Never rewrite the display string."""
import re
import unicodedata

# Hiragana, katakana (including long-vowel marks), CJK extensions and iteration marks.
JP = r"ぁ-ゖゝゞァ-ヺーヽヾㇰ-ㇿ㐀-䶿一-鿿々〆〇〻\U00020000-\U000323af"
RUN = re.compile("[" + JP + "]+")
NOT_TERM = re.compile("[^a-z0-9" + JP + "]+")
LEFT_RIGHT = re.compile("(?<=[" + JP + "]) +(?=[" + JP + "])")


def japanese(text):
    return bool(RUN.search(unicodedata.normalize("NFKC", text or "")))


def norm(text):
    """Compatibility-normalize, preserving Japanese. Do not segment into pseudo words."""
    return NOT_TERM.sub(" ", unicodedata.normalize("NFKC", text or "").lower()).strip()


def compact(text):
    return norm(text).replace(" ", "")


def acceptable(title):
    return japanese(title) or len(norm(title).split()) >= 2


def bigrams(text):
    """For retrieval, never as an identity test. Keep isolated Japanese particles."""
    result = set()
    for run in RUN.findall(LEFT_RIGHT.sub("", norm(text))):
        if len(run) == 1:
            result.add(run)
        else:
            result.update(run[i:i + 2] for i in range(len(run) - 1))
    return result


def contains(text, term):
    """Japanese substring search, English whole words with optional plural."""
    term = norm(term)
    if not term:
        return False
    if japanese(term):
        return compact(term) in compact(text)
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"s?(?![a-z0-9])", norm(text)))
