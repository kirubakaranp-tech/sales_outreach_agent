import re

HYPE_WORDS = ["guarantee", "award", "#1", "number one", "best in", "leading", "world-class", "100%"]

COMMON_WORDS = ["I", "Hi", "Hello", "Dear", "Mr", "Ms", "Mrs", "Best", "Regards", "Thanks", "Thank", "Kind", "Warm",
                "Cheers", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def numbers_in(text):
    return re.findall(r"\d+(?:[.,]\d+)*", text)


def capital_words(text):
    words = []
    for sentence in re.split(r"[.!?\n:;]+", text):
        sentence_words = re.findall(r"[A-Za-z][A-Za-z0-9]*", sentence)
        for word in sentence_words[1:]:
            if word[0].isupper():
                words.append(word)
    return words


def find_unsupported_claims(email_text, allowed_text):
    allowed = allowed_text.lower()
    allowed_numbers = numbers_in(allowed_text)
    problems = []
    for number in numbers_in(email_text):
        if number not in allowed_numbers:
            problems.append(f"the number {number} is not in the research notes")
    for word in capital_words(email_text):
        if word not in COMMON_WORDS and word.lower() not in allowed:
            problems.append(f"{word} is not in the research notes")
    for word in HYPE_WORDS:
        if word in email_text.lower() and word not in allowed:
            problems.append(f"'{word}' is a claim we can not prove")

    unique = []
    for problem in problems:
        if problem not in unique:
            unique.append(problem)
    return unique
