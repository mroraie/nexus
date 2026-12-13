"""HTTP API for the Nexus character-extraction service."""

from __future__ import annotations

import logging
import os
from typing import Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .config import PROJECT_ROOT
from .errors import (
    ConfigError,
    ExtractionError,
    InputError,
    NexusError,
    ValidationError as ModelOutputError,
)
from .pipeline import extract_from_text

load_dotenv(PROJECT_ROOT / ".env")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Nexus API",
    version="0.4.0",
    description="OpenAI-compatible character and trait extraction service.",
)

_cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:4000,http://127.0.0.1:4000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ExtractRequest(BaseModel):
    """Request body for character extraction."""

    text: str = Field(..., min_length=1, description="UTF-8 text to analyze.")


TraitCategory = Literal[
    "personality",
    "appearance",
    "age",
    "gender",
    "occupation",
    "ability",
    "relationship",
    "other",
]


class Trait(BaseModel):
    """An evidence-backed characteristic of a character."""

    category: TraitCategory
    value: str
    evidence: str


class Character(BaseModel):
    """A character returned by the extraction service."""

    name: str
    role: Literal["main", "secondary"]
    description: str
    aliases: list[str]
    traits: list[Trait]


class ExtractResponse(BaseModel):
    """Response body for character extraction."""

    characters: list[Character]


@app.get("/api/health")
def health() -> dict[str, str]:
    """Return a lightweight readiness check for the frontend."""
    return {"status": "ok"}


@app.post("/api/extract", response_model=ExtractResponse)
def extract(payload: ExtractRequest) -> ExtractResponse:
    """Extract main and secondary characters from the supplied text."""
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text must not be empty.")

    try:
        characters = extract_from_text(text)
    except InputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (ExtractionError, ModelOutputError) as exc:
        logger.warning("Character extraction failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ConfigError as exc:
        logger.error("Extraction service is misconfigured: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="The extraction service is not configured correctly.",
        ) from exc
    except NexusError as exc:
        logger.error("Character extraction failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="The extraction service failed.",
        ) from exc

    return ExtractResponse(characters=characters)


def main() -> None:
    """Run the API server using environment-based host and port settings."""
    host = os.getenv("API_HOST", "127.0.0.1").strip() or "127.0.0.1"
    raw_port = os.getenv("API_PORT", "8000").strip() or "8000"
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise SystemExit("API_PORT must be an integer.") from exc

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
