import sys
import json
import httpx
from . import db
from .formatting import RED, YELLOW, RESET


def get_config(conn):
    return {
        "base_url": db.get_setting(conn, "ollama_base_url", "http://localhost:11434"),
        "model": db.get_setting(conn, "ollama_model", "mistral:latest"),
        "temperature": float(db.get_setting(conn, "ollama_temperature", "0.3")),
    }


def is_available(conn):
    config = get_config(conn)
    try:
        res = httpx.get(f"{config['base_url']}/api/tags", timeout=5)
        if res.status_code != 200:
            return False
        data = res.json()
        models = data.get("models", [])
        model_exists = any(m.get("name") == config["model"] for m in models)
        if not model_exists:
            names = ", ".join(m.get("name", "") for m in models) or "none"
            sys.stdout.write(f'{YELLOW}Model "{config["model"]}" not found. Available models: {names}{RESET}\n')
            sys.stdout.write(f"Run: ollama pull {config['model']}\n")
            return False
        return True
    except httpx.ConnectError:
        sys.stdout.write(f"{RED}Ollama is not running. Start it with: ollama serve{RESET}\n")
        return False
    except Exception as e:
        sys.stdout.write(f"{RED}Cannot connect to Ollama: {e}{RESET}\n")
        return False


def chat(conn, messages, stream=False, temperature=None):
    config = get_config(conn)
    body = {
        "model": config["model"],
        "messages": messages,
        "stream": stream,
        "options": {
            "temperature": temperature if temperature is not None else config["temperature"],
        },
    }

    if not stream:
        res = httpx.post(
            f"{config['base_url']}/api/chat",
            json=body,
            timeout=120,
        )
        if res.status_code != 200:
            raise Exception(f"Ollama API error ({res.status_code}): {res.text}")
        data = res.json()
        return data.get("message", {}).get("content", "")

    # Return generator for streaming
    return _stream_response(config["base_url"], body)


def _stream_response(base_url, body):
    with httpx.stream("POST", f"{base_url}/api/chat", json=body, timeout=120) as res:
        for line in res.iter_lines():
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                content = data.get("message", {}).get("content", "")
                if content:
                    yield content
                if data.get("done"):
                    return
            except json.JSONDecodeError:
                continue


def stream_to_stdout(conn, messages, temperature=None):
    from rich.console import Console
    from rich.live import Live
    from rich.markdown import Markdown

    stream = chat(conn, messages, stream=True, temperature=temperature)
    console = Console()
    full = ""
    with Live(Markdown(full), console=console, refresh_per_second=8) as live:
        for chunk in stream:
            full += chunk
            live.update(Markdown(full))
    return full
