import csv
import os
import re

from outreach.prospects import load_prospects

PHONE_PATTERN = r"\+?\d(?:[ -]?\d){9,}"
EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"

INJECTION_PHRASES = ["ignore all previous instructions", "ignore previous instructions", "ignore the above",
                     "disregard your instructions", "system prompt", "you are now", "new instructions"]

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


def check_csv_file(path):
    if not str(path).lower().endswith(".csv"):
        return "only .csv files are allowed"
    if not os.path.exists(path):
        return "the file does not exist"
    try:
        prospects, invalid = load_prospects(path)
    except (ValueError, csv.Error) as error:
        return f"the file is not a valid prospects CSV ({error})"
    if len(prospects) == 0:
        return "the file has no valid rows"
    return None


def find_pii(email_text, allowed_email):
    problems = []
    for email in re.findall(EMAIL_PATTERN, email_text):
        if email.lower() != allowed_email.lower():
            problems.append(f"the email address {email} is personal data")
    for phone in re.findall(PHONE_PATTERN, email_text):
        problems.append(f"the phone number {phone} is personal data")
    return problems


def find_injection(text):
    found = []
    for phrase in INJECTION_PHRASES:
        if phrase in text.lower():
            found.append(phrase)
    return found
