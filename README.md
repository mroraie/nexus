# Nexus

[![CI](https://github.com/mroraie/nexus/actions/workflows/ci.yml/badge.svg)](https://github.com/mroraie/nexus/actions/workflows/ci.yml)

A lightweight AI-powered character extractor built with Python and the OpenAI API.

**Phase 1** reads a UTF-8 text file, asks an OpenAI model to identify every main and secondary character, validates and de-duplicates the result, and saves it as JSON.

## Features

- Reads UTF-8 input from `input.txt`.
- Loads the API key from `.env`.
- Extracts both main and secondary characters.
- De-duplicates characters by name and alias, including Persian/Arabic letter variants.
- Avoids inventing characters: the prompt strictly limits results to the source text.
- Supports Persian, English, and mixed-language texts.
- Requests and validates JSON, tolerating Markdown code fences if a provider adds them.
- Saves the final result to `output.json`.
- Keeps the model prompt in a separate `prompt.txt` file.
- Handles API, file, configuration, and JSON validation errors with friendly messages.
- Exposes character extraction through a small FastAPI service.
- Includes a local frontend on port 4000 that proxies to the backend and stays out of Git.
- Modular backend that is ready for future phases.

## Project Structure

```text
nexus/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── __init__.py
│   ├── api.py           # FastAPI endpoints and HTTP error mapping
│   ├── characters.py    # JSON parsing, validation, normalization, de-duplication
│   ├── client.py        # OpenAI-compatible API calls and API error handling
│   ├── config.py        # .env loading and validation
│   ├── errors.py        # Project-specific exceptions
│   ├── files.py         # UTF-8 input/prompt reading and JSON output
│   └── pipeline.py      # Reusable extraction service and CLI orchestration
├── tests/
│   ├── test_api.py
│   └── test_characters.py
├── frontend/            # Local UI on port 4000 (ignored by Git)
├── .env.example
├── .gitignore
├── input.txt            # Sample input text
├── main.py              # CLI entry point
├── prompt.txt           # Editable model prompt
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.10 or newer
- An OpenAI API key, or an API key for an OpenAI-compatible endpoint

## Installation

```bash
cd nexus
python3 -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows
pip install -r requirements.txt
cp .env.example .env
```

Then edit `.env` and add your key:

```dotenv
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-6-luna
```

## Usage

1. Put your text in `input.txt` (UTF-8). A sample English story is included.
2. Run:

```bash
python main.py
```

The result is written to `output.json`.

### Custom files

```bash
python main.py --input story.txt --prompt prompt.txt --output result.json
```

### Verbose logs

```bash
python main.py --verbose
```

### CLI options

```text
python main.py --help
```

## HTTP API

Start the API server:

```bash
python -m backend.api
```

It listens on `API_HOST:API_PORT` (default `127.0.0.1:8000`) and exposes:

- `GET /api/health` → `{"status": "ok"}`
- `POST /api/extract` with `{"text": "..."}` → `{"characters": [...]}`

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/extract \
  -H "Content-Type: application/json" \
  -d '{"text": "Elara met Finn at the old tower."}'
```

Interactive API documentation is available at
<http://127.0.0.1:8000/docs>.

## Output Format

`output.json` contains a single `characters` array. Each character has a
canonical name, a role (`main` or `secondary`), a description, and aliases.

```json
{
  "characters": [
    {
      "name": "Elara",
      "role": "main",
      "description": "The young heroine who travels to the watchtower.",
      "aliases": ["Ellie"]
    },
    {
      "name": "Finn",
      "role": "secondary",
      "description": "Elara's younger brother, who keeps her secret.",
      "aliases": []
    }
  ]
}
```

## Configuration

All settings come from `.env` (environment variables take precedence).

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `OPENAI_API_KEY` | Yes | - | API key for OpenAI or a compatible service. |
| `OPENAI_MODEL` | No | `gpt-6-luna` | Model used for extraction (GPT-6 Luna). |
| `PROVIDER` | No | `openai` | Provider label for the OpenAI-compatible endpoint. |
| `OPENAI_BASE_URL` | No | OpenAI default | Base URL for an OpenAI-compatible API. |
| `OPENAI_TIMEOUT` | No | `60` | Request timeout in seconds. |
| `OPENAI_MAX_RETRIES` | No | `2` | Retries for transient API errors. |
| `MAX_INPUT_CHARS` | No | `50000` | Maximum accepted input size. |
| `API_HOST` | No | `127.0.0.1` | HTTP API bind address. |
| `API_PORT` | No | `8000` | HTTP API port. |
| `CORS_ORIGINS` | No | `http://localhost:4000,http://127.0.0.1:4000` | Allowed browser origins for direct API access. |

## Prompt

The model prompt is stored in `prompt.txt`. It uses the `{{TEXT}}` placeholder;
Nexus replaces it with the contents of `input.txt` at runtime. You can edit the
prompt without touching Python code. If the placeholder is missing, Nexus
appends the text at the end and logs a warning.

## Running Tests

Unit tests cover JSON parsing, validation, normalization, de-duplication, and
the HTTP API. They do not call the external API and need no key.

```bash
python -m unittest discover -s tests -v
```

## Continuous Integration

The GitHub Actions workflow in [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
runs the unit tests on Python 3.10 through 3.14 for every push to `main`, every
pull request, and manual dispatches. It also compiles the Python sources and
checks that the CLI starts correctly.

## Error Handling

- Missing or invalid `.env` settings produce a clear message and exit code `1`.
- Missing, empty, or non-UTF-8 input files are reported clearly.
- Authentication, quota/rate-limit, timeout, connection, and HTTP errors are
  converted into short user-friendly messages.
- Model output must be valid JSON with a `characters` array; Markdown fences and
  surrounding prose are tolerated, and invalid character entries are skipped
  with warnings.
- Duplicate characters are merged using normalized names and aliases.
- The HTTP API maps invalid input to `400`, model/extraction failures to `502`,
  and configuration failures to `500` without exposing credentials.

## Frontend

A small local UI lives in `frontend/`, which is intentionally listed in
`.gitignore` and is not part of this repository. It runs on port **4000** and
proxies every `/api/*` request to the backend, so no extraction logic or
credentials reach the browser.

Start the backend in one terminal:

```bash
source .venv/bin/activate
python -m backend.api
```

Start the frontend in another:

```bash
source .venv/bin/activate
python frontend/server.py
```

Open <http://localhost:4000>.

Frontend settings are read from `frontend/.env` (`FRONTEND_HOST`,
`FRONTEND_PORT`, and `API_BASE_URL`). Because the folder is ignored, version it
in a separate Git repository if needed.

## Extending for Future Phases

- Change model/provider behavior in `backend/client.py`.
- Adjust the output schema or matching rules in `backend/characters.py`.
- Add new pipeline steps in `backend/pipeline.py` (for example relationships,
  summaries, or chapter analysis).
- Extend the HTTP API in `backend/api.py` without duplicating extraction logic.

## License

MIT. See [LICENSE](LICENSE).
