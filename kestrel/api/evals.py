"""GET /evals: the latest committed `make eval` report for the console's Evals tab.

A static read of reports/eval.json (formatted by kestrel.evalreport, the same code that
writes reports/eval.md). It never calls a model and cannot start an eval run.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from kestrel import evalreport
from kestrel.auth import User, current_user

router = APIRouter()
EVALS_JS = Path(__file__).resolve().parents[1] / "ui" / "evals.js"


@router.get("/evals")
def evals(user: User = Depends(current_user)) -> dict:
    try:
        view = evalreport.dashboard()
    except FileNotFoundError:
        raise HTTPException(404, "No eval report committed yet: run `make eval` and commit reports/eval.json") from None
    except (json.JSONDecodeError, KeyError) as e:
        raise HTTPException(500, f"reports/eval.json is malformed ({type(e).__name__}); re-run `make eval`") from None
    from kestrel.llm import model_for, model_profile
    view["console_profile"] = {"profile": model_profile(), "supervisor": model_for("supervisor"),
                               "composer": model_for("composer")}
    return view


@router.get("/ui/evals.js", include_in_schema=False)
def evals_js() -> FileResponse:
    return FileResponse(EVALS_JS, media_type="text/javascript")
