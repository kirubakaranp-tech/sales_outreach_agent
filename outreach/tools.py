import json
import os

COMPANIES_FILE = os.path.join("data", "companies.json")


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


def send_email(to, subject, body):
    return {"sent": True, "to": to, "subject": subject}
