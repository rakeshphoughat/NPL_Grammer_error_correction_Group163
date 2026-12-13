"""Flask entry point for the Grammar Review application."""
from flask import Flask, jsonify, render_template, request

from engine import analyze_text

MAX_TEXT = 5000
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024


@app.get("/")
def index():
    return render_template("index.html", max_text=MAX_TEXT)


@app.errorhandler(413)
def payload_too_large(_error):
    return jsonify(error="Request body is too large."), 413


@app.post("/correct")
def correct():
    if not request.is_json:
        return jsonify(error="Use application/json for this endpoint."), 415
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
        return jsonify(error="Send a JSON object with a text string."), 400
    text = payload["text"]
    if not text.strip():
        return jsonify(error="Enter at least one sentence."), 400
    if len(text) > MAX_TEXT:
        return jsonify(error=f"Text must contain at most {MAX_TEXT:,} characters."), 400
    return jsonify(analyze_text(text))
