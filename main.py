from __future__ import annotations

from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, HttpUrl


app = FastAPI(title="Outreach Generator Service", version="1.0.0")


class OutreachRequest(BaseModel):
    company_url: HttpUrl
    niche: str


class OutreachResponse(BaseModel):
    company_url: HttpUrl
    niche: str
    title: str
    description: str
    email_draft: str


def _meta_content(soup: BeautifulSoup, attrs: dict[str, str]) -> str | None:
    tag = soup.find("meta", attrs=attrs)
    if not tag:
        return None
    content = tag.get("content")
    if not content:
        return None
    cleaned = content.strip()
    return cleaned or None


def _scrape_homepage(url: str) -> tuple[str, str]:
    try:
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0 (OutreachGeneratorBot)"},
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=400, detail="Unable to fetch company URL.") from exc

    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    description = (
        _meta_content(soup, {"name": "description"})
        or _meta_content(soup, {"property": "og:description"})
        or _meta_content(soup, {"name": "twitter:description"})
        or ""
    )

    if not title:
        title = urlparse(url).netloc
    if not description:
        description = "No public company description was found on the homepage."

    return title, description


def _build_email(niche: str, title: str, description: str, company_url: str) -> str:
    subject = f"Ideas to grow {title} with {niche}"
    return (
        f"Subject: {subject}\n\n"
        f"Hi {title} team,\n\n"
        f"I came across {company_url} and liked how you position yourselves: \"{description}\".\n"
        f"I specialize in {niche}, and I can help turn that positioning into outreach that drives qualified responses.\n\n"
        "If useful, I can share 2-3 practical outreach ideas tailored to your audience and goals.\n\n"
        "Would you be open to a quick 15-minute call next week?\n\n"
        "Best,\n"
        "[Your Name]"
    )


@app.post("/generate-outreach", response_model=OutreachResponse)
def generate_outreach(payload: OutreachRequest) -> OutreachResponse:
    niche = payload.niche.strip()
    if not niche:
        raise HTTPException(status_code=422, detail="Niche must not be empty.")

    title, description = _scrape_homepage(str(payload.company_url))
    email_draft = _build_email(niche=niche, title=title, description=description, company_url=str(payload.company_url))

    return OutreachResponse(
        company_url=payload.company_url,
        niche=niche,
        title=title,
        description=description,
        email_draft=email_draft,
    )

