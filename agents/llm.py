"""استدعاء Qwen وإرجاع JSON متحقق منه (محاولتين)."""
import json, re
import requests
from models import qwen


class AgentError(Exception):
    pass


def ask_json(prompt, validate, llm=None):
    llm = llm or qwen
    error = ""
    for _ in range(2):
        try:
            out = llm(prompt + (f"\nالرد السابق فيه خطأ: {error}. أرجع JSON صحيح فقط." if error else ""))
            found = re.search(r"\{.*\}", out, re.S)
            if not found:
                raise ValueError("no JSON")
            return validate(json.loads(found.group()))
        except requests.RequestException as e:
            raise AgentError(f"Ollama/Qwen: {e}")
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            error = str(e)
    raise AgentError(f"Qwen invalid output: {error}")


def need_text(d, key):
    value = str(d[key]).strip()
    if not value:
        raise ValueError(f"empty {key}")
    return value
