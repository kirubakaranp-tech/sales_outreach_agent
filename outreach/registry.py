from outreach.tools import search_company, send_email

RISK_LEVELS = ["READ", "WRITE", "DELETE_SEND"]

REGISTRY = {
    "search_company": {
        "fn": search_company,
        "schema": {
            "description": "Search the web for a company: news, products and pain points.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Company name, for example Acme"}},
                "required": ["name"],
            },
        },
        "risk": "READ",
    },
    "send_email": {
        "fn": send_email,
        "schema": {
            "description": "Send an approved sales email. This is a mock, no real email is sent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Email address of the contact"},
                    "subject": {"type": "string", "description": "Email subject"},
                    "body": {"type": "string", "description": "Email body"},
                    "message_id": {"type": "string", "description": "Unique id, so the same email is never sent twice"},
                },
                "required": ["to", "subject", "body", "message_id"],
            },
        },
        "risk": "DELETE_SEND",
    },
}


def get_tool_schemas():
    schemas = []
    for name in REGISTRY:
        tool = REGISTRY[name]
        schemas.append({
            "type": "function",
            "function": {
                "name": name,
                "description": tool["schema"]["description"],
                "parameters": tool["schema"]["parameters"],
            },
        })
    return schemas


def execute_tool(name, args, approved=False):
    if name not in REGISTRY:
        return {"ok": False, "error": "unknown tool"}
    tool = REGISTRY[name]
    if tool["risk"] not in RISK_LEVELS:
        return {"ok": False, "error": "this tool has no valid risk level, so it is blocked"}
    for argument in tool["schema"]["parameters"]["required"]:
        if argument not in args:
            return {"ok": False, "error": f"missing argument: {argument}"}
    if tool["risk"] == "DELETE_SEND" and approved is not True:
        return {"ok": False, "error": "approval required"}

    try:
        result = tool["fn"](**args)
    except Exception as problem:
        return {"ok": False, "error": str(problem)}
    return {"ok": True, "result": result, "risk": tool["risk"]}


def main():
    for name in REGISTRY:
        print(f"Registered: {name} (risk {REGISTRY[name]['risk']})")
    result = execute_tool("search_company", {"name": "Acme"})
    print(f"search_company('Acme') -> {result['result']}")


if __name__ == "__main__":
    main()
