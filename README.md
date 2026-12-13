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
- Modular backend that is ready for future phases.
- `frontend/` is reserved for a separate frontend and ignored by Git.

## Project Structure

```text
nexus/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── __init__.py
│   ├── characters.py    # JSON parsing, validation, normalization, de-duplication
│   ├── client.py        # OpenAI-compatible API calls and API error handling
│   ├── config.py        # .env loading and validation
│   ├── errors.py        # Project-specific exceptions
│   ├── files.py         # UTF-8 input/prompt reading and JSON output
│   └── pipeline.py      # Phase 1 orchestration
├── tests/
│   └── test_characters.py
├── frontend/            # Reserved, ignored by Git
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
OPENAI_MODEL=gpt-4o-mini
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
| `OPENAI_MODEL` | No | `gpt-4o-mini` | Model used for extraction. |
| `OPENAI_BASE_URL` | No | OpenAI default | Base URL for an OpenAI-compatible API. |
| `OPENAI_TIMEOUT` | No | `60` | Request timeout in seconds. |
| `OPENAI_MAX_RETRIES` | No | `2` | Retries for transient API errors. |
| `MAX_INPUT_CHARS` | No | `50000` | Maximum accepted input size. |

## Prompt

The model prompt is stored in `prompt.txt`. It uses the `{{TEXT}}` placeholder;
Nexus replaces it with the contents of `input.txt` at runtime. You can edit the
prompt without touching Python code. If the placeholder is missing, Nexus
appends the text at the end and logs a warning.

## Running Tests

Unit tests cover JSON parsing, validation, normalization, and de-duplication.
They do not call the API and need no key.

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

## Frontend

The `frontend/` directory is intentionally listed in `.gitignore`. Build the
frontend there without mixing it into the backend history. Because it is
ignored by the root repository, the frontend should have its own Git repository
if you want to version-control it separately.

## Extending for Future Phases

- Change model/provider behavior in `backend/client.py`.
- Adjust the output schema or matching rules in `backend/characters.py`.
- Add new pipeline steps in `backend/pipeline.py` (for example relationships,
  summaries, or chapter analysis).
- Add a web API or CLI commands around `backend/pipeline.py` without rewriting
  the extraction logic.

## License

MIT. See [LICENSE](LICENSE).
