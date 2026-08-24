from __future__ import annotations

import http.client
import ipaddress
import socket
from urllib.parse import urlparse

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


def _ensure_public_http_url(url: str) -> None:
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        raise HTTPException(status_code=422, detail="Company URL must include a valid hostname.")

    if host.lower() == "localhost":
        raise HTTPException(status_code=422, detail="Localhost URLs are not allowed.")

    try:
        host_ip = ipaddress.ip_address(host)
        if not host_ip.is_global:
            raise HTTPException(status_code=422, detail="Non-public IP addresses are not allowed.")
    except ValueError:
        pass

    try:
        resolved = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise HTTPException(status_code=422, detail="Unable to resolve company hostname.") from exc

    for _, _, _, _, sockaddr in resolved:
        candidate = sockaddr[0]
        candidate_ip = ipaddress.ip_address(candidate)
        if not candidate_ip.is_global:
            raise HTTPException(status_code=422, detail="Resolved hostname must map to a public IP address.")


def _scrape_homepage(url: str) -> tuple[str, str]:
    _ensure_public_http_url(url)
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        raise HTTPException(status_code=422, detail="Company URL must include a valid hostname.")

    scheme = parsed.scheme.lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    connection_cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection

    connection: http.client.HTTPConnection | http.client.HTTPSConnection | None = None
    try:
        connection = connection_cls(host, port=port, timeout=10)
        connection.request("GET", "/", headers={"User-Agent": "Mozilla/5.0 (OutreachGeneratorBot)"})
        response = connection.getresponse()
        if response.status >= 400:
            raise HTTPException(status_code=400, detail="Unable to fetch company URL.")
        body = response.read().decode("utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=400, detail="Unable to fetch company URL.") from exc
    finally:
        if connection is not None:
            connection.close()

    soup = BeautifulSoup(body, "html.parser")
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
