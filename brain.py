import json, warnings, subprocess
warnings.filterwarnings("ignore")
from config import USE_GIGACHAT

_last = "none"

def last_backend():
    return _last

def ask(prompt, timeout=60, allow_ollama=True):
    """GigaChat — основной. Ollama — запасной, только если разрешён."""
    global _last
    if USE_GIGACHAT:
        try:
            import gigachat
            text = gigachat.chat(prompt, timeout=timeout)
            if text and text.strip():
                _last = "gigachat"
                return text
        except Exception:
            pass
    if not allow_ollama:
        _last = "none"
        return ""
    try:
        r = subprocess.run(["ollama", "run", "qwen2.5:1.5b", prompt],
                           capture_output=True, text=True, timeout=timeout + 120)
        _last = "ollama"
        return r.stdout
    except subprocess.TimeoutExpired:
        _last = "none"
        return ""

def ask_json(prompt, timeout=60, allow_ollama=True):
    text = ask(prompt, timeout, allow_ollama)
    i, j = text.find("{"), text.rfind("}")
    if i == -1 or j <= i:
        return None
    try:
        return json.loads(text[i:j + 1])
    except ValueError:
        return None
