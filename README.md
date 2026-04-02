[README.md](https://github.com/user-attachments/files/26449983/README.md)
# Dog Highlights AI

A runnable MVP app with:
- landing page
- upload dashboard
- real backend video duration + scene timestamp detection via FFmpeg
- optional OpenAI Responses API integration for captions/insights
- optional Supabase persistence

## Run locally

1. Create a virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Copy environment variables:

```bash
cp .env.example .env
```

3. Start the app:

```bash
uvicorn app:app --reload
```

4. Open:

```text
http://127.0.0.1:8000
```

## Notes

- Without `OPENAI_API_KEY` and `OPENAI_MODEL`, the app still works in mock-text mode.
- Without Supabase variables, the app still analyzes video but does not save results.
- FFmpeg and FFprobe must be installed locally.

## Suggested OpenAI setup

Set `OPENAI_MODEL` to a model available in your OpenAI project that supports the Responses API.

## Suggested Supabase setup

1. Create a new project.
2. Run `docs/setup.sql` in the SQL editor.
3. Add `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` to `.env`.
