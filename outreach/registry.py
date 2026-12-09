from outreach.tools import search_company, send_email

RISK_LEVELS = ["READ", "WRITE", "DELETE_SEND"]
REGISTRY = {
    "search_company": {"fn": search_company, "risk": "READ", "required": ["name"],
                       "description": "Search the web for a company: news, products and pain points."},
    "send_email": {"fn": send_email, "risk": "DELETE_SEND", "required": ["to", "subject", "body", "message_id"],
                   "description": "Send an approved sales email. This is a mock, no real email is sent."},
}


def execute_tool(name, args, approved=False):
    if name not in REGISTRY:
        return {"ok": False, "error": "unknown tool"}
    tool = REGISTRY[name]
    if tool["risk"] not in RISK_LEVELS:
        return {"ok": False, "error": "this tool has no valid risk level, so it is blocked"}
    for argument in tool["required"]:
        if argument not in args:
            return {"ok": False, "error": f"missing argument: {argument}"}
    if tool["risk"] == "DELETE_SEND" and approved is not True:
        return {"ok": False, "error": "approval required"}
    try:
        return {"ok": True, "result": tool["fn"](**args), "risk": tool["risk"]}
    except Exception as error:
        return {"ok": False, "error": str(error)}


def main():
    for name in REGISTRY:
        print(f"Registered: {name} (risk {REGISTRY[name]['risk']})")
    print(f"search_company('Acme') -> {execute_tool('search_company', {'name': 'Acme'})['result']}")


if __name__ == "__main__":
    main()
