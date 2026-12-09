import json
import os

COMPANIES_FILE = os.path.join("data", "companies.json")
OUTBOX_FILE = os.path.join("results", "outbox.txt")


def search_company(name):
    with open(COMPANIES_FILE, encoding="utf-8") as file:
        companies = json.load(file)
    company = companies.get(name.strip().lower())
    if company is None:
        return {"found": False, "message": f"no mock data for {name}"}
    return {"news": company["news"], "products": company["products"], "pain_points": company["pain_points"]}


def send_email(to, subject, body, message_id):
    if os.path.exists(OUTBOX_FILE):
        with open(OUTBOX_FILE, encoding="utf-8") as file:
            if f"Message-Id: {message_id}\n" in file.read():
                return {"sent": False, "duplicate": True, "message_id": message_id}
    os.makedirs(os.path.dirname(OUTBOX_FILE), exist_ok=True)
    with open(OUTBOX_FILE, "a", encoding="utf-8") as file:
        file.write(f"Message-Id: {message_id}\nTo: {to}\nSubject: {subject}\n\n{body}\n\n{'-' * 40}\n\n")
    return {"sent": True, "to": to, "subject": subject, "message_id": message_id}
