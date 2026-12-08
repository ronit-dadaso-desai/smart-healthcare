
import hmac
import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path

from flask import Flask, jsonify, request

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# Read token from environment first, then local token file.
def get_proxy_token():
    token = os.environ.get("OLLAMA_PROXY_TOKEN", "").strip()

    if token:
        return token

    token_path = Path(__file__).resolve().parent / ".ollama_proxy_token"

    try:
        return token_path.read_text(encoding="utf-8").strip()
    except OSError:
        app.logger.error("Proxy token file could not be read.")
        return ""


@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.post("/api/chat")
def chat():
    expected = get_proxy_token()
    supplied = request.headers.get("Authorization", "")

    if not expected or not hmac.compare_digest(
        supplied, f"Bearer {expected}"
    ):
        return jsonify({"error": "Unauthorized"}), 401

    try:
        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            return jsonify({"error": "Invalid JSON request"}), 400

        if body.get("model") != "gemma3:1b":
            return jsonify({"error": "Model not allowed"}), 400

        messages = body.get("messages")
        if not isinstance(messages, list) or not messages:
            return jsonify({"error": "Messages are required"}), 400

        body["stream"] = False

        payload = json.dumps(body).encode("utf-8")

        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=120) as response:
            response_data = response.read()

            return app.response_class(
                response=response_data,
                status=response.status,
                content_type="application/json",
            )

    except urllib.error.HTTPError as exc:
        app.logger.warning("Ollama returned HTTP %s.", exc.code)
        return jsonify({"error": "Ollama request failed"}), 502

    except urllib.error.URLError:
        app.logger.exception("Local Ollama is unavailable.")
        return jsonify({"error": "Local Ollama is unavailable"}), 502

    except Exception:
        app.logger.exception("Proxy request failed.")
        return jsonify({"error": "Proxy request failed"}), 500


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False,
    )
