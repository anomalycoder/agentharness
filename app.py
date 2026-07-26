import json
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Any, Dict, List

app = FastAPI(title="Run Budget & Loop Guard")


class Step(BaseModel):
    step_number: int
    tool: str
    args: Dict[str, Any]
    tokens_used: int


class Request(BaseModel):
    budget_tokens: int
    steps: List[Step]


def normalize(value):
    """
    Canonicalize arguments:
    - remove trace_id
    - sort dict keys
    - trim whitespace in strings
    """

    if isinstance(value, dict):
        result = {}

        for k in sorted(value.keys()):
            if k == "trace_id":
                continue
            result[k] = normalize(value[k])

        return result

    if isinstance(value, list):
        return [normalize(v) for v in value]

    if isinstance(value, str):
        return " ".join(value.split())

    return value


def same_call(a: Step, b: Step):

    if a.tool != b.tool:
        return False

    return normalize(a.args) == normalize(b.args)


@app.post("/check")
def check(req: Request):

    # -------------------------------
    # Budget Rule
    # -------------------------------

    total = sum(step.tokens_used for step in req.steps)

    if total >= req.budget_tokens:
        return {
            "decision": "halt",
            "reason": f"Cumulative tokens_used ({total}) has reached the budget ({req.budget_tokens})."
        }

    steps = req.steps

    # -------------------------------
    # Three identical calls
    # -------------------------------

    count = 1

    for i in range(len(steps) - 2, -1, -1):

        if same_call(steps[i], steps[i + 1]):
            count += 1

            if count >= 3:
                return {
                    "decision": "halt",
                    "reason": "Repeated identical tool call detected."
                }

        else:
            break

    # -------------------------------
    # ABABAB cycle
    # -------------------------------

    if len(steps) >= 6:

        last = steps[-6:]

        A = last[0]
        B = last[1]

        cycle = True

        for i in range(6):

            expected = A if i % 2 == 0 else B

            if not same_call(last[i], expected):
                cycle = False
                break

        if cycle:
            return {
                "decision": "halt",
                "reason": "Detected repeating two-step cycle."
            }

    return {
        "decision": "continue",
        "reason": "Budget available and no loop detected."
    }
