import json
import os

COMPANIES_FILE = os.path.join("data", "companies.json")
OUTBOX_FILE = os.path.join("results", "outbox.txt")


def load_companies():
    with open(COMPANIES_FILE, encoding="utf-8") as file:
        return json.load(file)


def search_company(name):
    companies = load_companies()
    key = name.strip().lower()
    if key not in companies:
        return {"found": False, "message": f"no mock data for {name}"}
    company = companies[key]
    return {"news": company["news"], "products": company["products"], "pain_points": company["pain_points"]}


def already_sent(message_id):
    if not os.path.exists(OUTBOX_FILE):
        return False
    with open(OUTBOX_FILE, encoding="utf-8") as file:
        return f"Message-Id: {message_id}\n" in file.read()


def send_email(to, subject, body, message_id):
    if already_sent(message_id):
        return {"sent": False, "duplicate": True, "message_id": message_id}
    os.makedirs(os.path.dirname(OUTBOX_FILE), exist_ok=True)
    with open(OUTBOX_FILE, "a", encoding="utf-8") as file:
        file.write(f"Message-Id: {message_id}\nTo: {to}\nSubject: {subject}\n\n{body}\n\n{'-' * 40}\n\n")
    return {"sent": True, "to": to, "subject": subject, "message_id": message_id}
