# Outreach Generator FastAPI Service

## Setup

```bash
pip install -r requirements.txt
```

## Run

```bash
uvicorn main:app --reload
```

## Endpoint

- `POST /generate-outreach`

Request body:

```json
{
  "company_url": "https://example.com",
  "niche": "B2B SaaS email copywriting"
}
```

Response body includes scraped homepage `title`, `description`, and an `email_draft`.
