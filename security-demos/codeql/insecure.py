"""Isolated CodeQL training app. Never import, deploy, or run this fixture."""

from flask import Flask, request

demo_app = Flask(__name__)


@demo_app.get("/training/evaluate")
def evaluate_user_expression() -> str:
    """DEMO ONLY: recognizable HTTP source flowing directly to a code-execution sink."""
    expression = request.args["expression"]
    return str(eval(expression))
