"""Optional direct text-only draft request. No retries or secondary provider."""
import json
import os
import requests


def allowed(uid, size):
    accounts = os.getenv("NAML_SUBQ_DRAFT_USERS", "").split(",")
    return (36000 < size <= 160000 and bool(uid)
            and str(uid) in {v.strip() for v in accounts}
            and bool(os.getenv("SUBQ_API_KEY", "").strip()))


def read_draft(uid, instruction, payload):
    context = {k: v for k, v in payload.items() if k != "examples"}
    if not allowed(uid, len(json.dumps(context, ensure_ascii=False))):
        return None
    try:
        response = requests.post(
            "https://api.subq.ai/v1/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["SUBQ_API_KEY"].strip()},
            json={"model": "subq-savant-latest", "max_tokens": 4096,
                  "messages": [{"role": "system", "content": instruction},
                               {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]},
            timeout=(4, 22), allow_redirects=False,
        )
        if response.status_code != 200:
            return None
        choice = response.json()["choices"][0]
        if choice.get("finish_reason") != "stop":
            return None
        data = json.loads(choice["message"]["content"])
        return data if isinstance(data, dict) else None
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None
