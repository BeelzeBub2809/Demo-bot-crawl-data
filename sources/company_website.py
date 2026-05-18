from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from sqlalchemy import select

from analysis.llm_analyzer import LlmAnalysisError, classify_links_with_llm
from config.constants import CRAWL_PATHS, TECH_SIGNATURES
from config.settings import settings
from database.connection import get_session
from database.models import BodMember, Company, CompanyWebsite
from email_tools.evidence import should_keep_public_email
from utils.pdf import extract_pdf_text


logger = logging.getLogger(__name__)

_BOD_PATTERNS = [
    re.compile(r"代表取締役(?:社長)?[^\S\r\n]*[　\s]+([^\s,，、＜<>《()（）〔〕【】\n]{2,20})", re.MULTILINE),
    re.compile(r"取締役会長[^\S\r\n]*[　\s]+([^\s,，、＜<>《()（）〔〕【】\n]{2,20})", re.MULTILINE),
    re.compile(r"取締役[^\S\r\n]*[　\s]+([^\s,，、＜<>《()（）〔〕【】\n]{2,20})", re.MULTILINE),
    re.compile(r"社長[^\S\r\n]*[　\s]+([^\s,，、＜<>《()（）〔〕【】\n]{2,20})", re.MULTILINE),
    re.compile(r"会長[^\S\r\n]*[　\s]+([^\s,，、＜<>《()（）〔〕【】\n]{2,20})", re.MULTILINE),
]

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:0\d{1,4}[\-\(]?\d{1,4}[\-\)]?\d{1,4}[\-]?\d{0,4})", re.MULTILINE)


def _detect_tech_stack(html: str) -> list[str]:
    html_lower = html.lower()
    found: list[str] = []
    for tech, signatures in TECH_SIGNATURES.items():
        if any(sig.lower() in html_lower for sig in signatures):
            found.append(tech)
    return found


def _normalize_internal_url(raw_url: str, base_url: str, base_domain: str) -> str | None:
    if not raw_url:
        return None
    raw_url = raw_url.strip()
    if raw_url.startswith(("javascript:", "mailto:", "tel:", "#", "data:")):
        return None
    full_url = urljoin(base_url, raw_url.split("#")[0])
    parsed = urlparse(full_url)
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.netloc.lower().replace("www.", "") != base_domain:
        return None
    return parsed._replace(query="", fragment="").geturl()


def _is_pdf_url(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def _fetch_sitemap_candidates(base_origin: str, base_domain: str) -> list[dict[str, str]]:
    sitemap_urls = [urljoin(base_origin, "sitemap.xml"), urljoin(base_origin, "sitemap_index.xml")]
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for sitemap_url in sitemap_urls:
        try:
            response = requests.get(sitemap_url, timeout=min(settings.crawl_timeout, 15))
            if response.status_code >= 400:
                continue
            root = ET.fromstring(response.content)
            for elem in root.iter():
                if not elem.tag.endswith("loc") or not elem.text:
                    continue
                normalized = _normalize_internal_url(elem.text.strip(), base_origin, base_domain)
                if not normalized or normalized in seen:
                    continue
                seen.add(normalized)
                candidates.append({"url": normalized, "text": "sitemap"})
                if len(candidates) >= settings.max_sitemap_urls:
                    return candidates
        except Exception as exc:
            logger.info("Sitemap discovery skipped for %s: %s", sitemap_url, exc)
    return candidates


def _download_pdf_page_result(pdf_url: str, base_domain: str) -> dict | None:
    try:
        response = requests.get(pdf_url, timeout=settings.crawl_timeout, stream=True)
        response.raise_for_status()
        content = response.raw.read(settings.max_pdf_bytes + 1, decode_content=True)
        if len(content) > settings.max_pdf_bytes:
            return {
                "url": pdf_url,
                "crawl_status": "failed",
                "error_message": "PDF too large",
                "extracted_text": "",
                "raw_html": "",
                "tech_stack": [],
                "has_english_page": False,
                "emails": [],
                "phones": [],
                "bod_members": [],
            }
        text = extract_pdf_text(content)
        emails = [email for email in extract_public_emails(text, None) if should_keep_public_email(email)]
        return {
            "url": pdf_url,
            "crawl_status": "crawled",
            "error_message": None,
            "extracted_text": text[:200000],
            "raw_html": "",
            "tech_stack": [],
            "has_english_page": False,
            "emails": emails,
            "phones": extract_phone_numbers(text),
            "bod_members": extract_bod_from_text(text),
        }
    except Exception as exc:
        logger.warning("Failed to extract PDF %s: %s", pdf_url, exc)
        return None


def _extract_link_candidates_from_items(items: list[dict[str, str]], base_url: str) -> list[dict[str, str]]:
    base_domain = urlparse(base_url).netloc.lower().replace("www.", "")
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        href = item.get("href", "")
        normalized = _normalize_internal_url(href, base_url, base_domain)
        if not normalized or normalized in seen:
            continue
        text = item.get("text") or item.get("title") or item.get("aria") or ""
        text = re.sub(r"\s+", " ", text).strip()
        seen.add(normalized)
        candidates.append({"url": normalized, "text": text[:120]})
    return candidates


def _extract_link_candidates(html: str, base_url: str) -> list[dict[str, str]]:
    pattern = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
    items = []
    for match in pattern.finditer(html):
        items.append({
            "href": match.group(1) or "",
            "text": re.sub(r"<[^>]+>", " ", match.group(2) or ""),
            "title": "",
            "aria": "",
        })
    return _extract_link_candidates_from_items(items, base_url)


def _keyword_selected_pages(base_url: str, candidates: list[dict[str, str]]) -> list[str]:
    """Fallback that only ranks URLs that were actually found on the homepage."""
    keywords = (
        "contact", "inquiry", "toiawase", "お問い合わせ", "問合", "連絡",
        "company", "corporate", "about", "profile", "outline", "overview", "会社", "企業", "会社概要", "企業情報",
        "executive", "officer", "director", "board", "management", "役員", "取締役", "代表", "社長",
        "ir", "investor", "株主", "投資家",
        "recruit", "career", "採用",
    )
    scored: list[tuple[int, str]] = []
    for item in candidates:
        url = item["url"]
        haystack = f"{url} {item.get('text', '')}".lower()
        score = sum(1 for keyword in keywords if keyword.lower() in haystack)
        if score:
            scored.append((score, url))
    scored.sort(key=lambda row: row[0], reverse=True)
    ranked = [url for _, url in scored]
    return list(dict.fromkeys([base_url, *ranked]))[: settings.max_pages_per_site]


def _choose_hub_pages(candidates: list[dict[str, str]], limit: int = 5) -> list[str]:
    """Pick real homepage links that are likely navigation hubs for second-level discovery."""
    hub_keywords = (
        "company", "corporate", "about", "profile", "overview", "outline",
        "会社", "企業", "会社概要", "企業情報", "ir", "investor", "投資家",
        "contact", "inquiry", "お問い合わせ", "サポート", "support",
        "global", "jp", "jpn", "english", "ニュース", "news",
    )
    scored: list[tuple[int, str]] = []
    for item in candidates:
        url = item["url"]
        haystack = f"{url} {item.get('text', '')}".lower()
        score = sum(1 for keyword in hub_keywords if keyword.lower() in haystack)
        if score:
            scored.append((score, url))
    scored.sort(key=lambda row: row[0], reverse=True)
    return list(dict.fromkeys([url for _, url in scored]))[:limit]


def _choose_pages(base_url: str, candidates: list[dict[str, str]]) -> list[str]:
    if not candidates:
        return [base_url]
    try:
        classified = classify_links_with_llm(base_url, candidates)
        logger.info("LLM link classification reasoning: %s", classified.get("reasoning", ""))
        candidate_urls = {item["url"] for item in candidates}
        selected = []
        for key in ("contact_pages", "bod_pages", "profile_pages"):
            for url in classified.get(key, []):
                if url in candidate_urls:
                    selected.append(url)
        selected = list(dict.fromkeys([base_url, *selected]))
        if len(selected) > 1:
            return selected[: settings.max_pages_per_site]
        logger.info("LLM did not select useful links; using keyword ranking from homepage hrefs only")
    except LlmAnalysisError as exc:
        logger.warning("LLM link classification failed; using keyword ranking from homepage hrefs only: %s", exc)
    except Exception as exc:
        logger.warning("Unexpected link classification failure; using keyword ranking from homepage hrefs only: %s", exc)
    selected = _keyword_selected_pages(base_url, candidates)
    return selected if selected else [base_url]


def extract_bod_from_text(text: str) -> list[dict]:
    results: list[dict] = []
    seen: set[str] = set()
    for pattern in _BOD_PATTERNS:
        for match in pattern.finditer(text):
            name = re.sub(r"[　\s]+", " ", match.group(1).strip())
            title_match = re.match(r"(代表取締役(?:社長)?|取締役会長|取締役|社長|会長)", match.group(0))
            title = title_match.group(0) if title_match else "役員"
            if name and name not in seen:
                seen.add(name)
                results.append({"full_name": name, "title": title})

    # Additional heuristic for lines that contain role + nearby Japanese full name
    for line in text.splitlines():
        clean_line = re.sub(r"\s+", " ", line).strip()
        if not clean_line:
            continue
        if any(token in clean_line for token in ("役員", "取締役", "社長", "会長", "代表")):
            name_matches = re.findall(r"[一-龯]{1,4}[ 　]?[一-龯]{1,4}", clean_line)
            title_match = re.search(r"(代表取締役(?:社長)?|取締役会長|取締役|社長|会長)", clean_line)
            if title_match:
                title = title_match.group(1)
                for name in name_matches:
                    name = re.sub(r"[　\s]+", " ", name).strip()
                    if len(name.replace(" ", "")) >= 3 and name not in seen:
                        seen.add(name)
                        results.append({"full_name": name, "title": title})
    return results


def extract_public_emails(text: str, domain: str | None = None) -> list[str]:
    emails = []
    seen: set[str] = set()
    for raw_email in _EMAIL_RE.findall(text):
        email = raw_email.lower().rstrip(".")
        local, _, d = email.partition("@")
        if not d:
            continue
        if domain and d not in {domain, f"www.{domain}"}:
            continue
        if email not in seen:
            seen.add(email)
            emails.append(email)
    return emails


def extract_phone_numbers(text: str) -> list[str]:
    phones = [p for p in _PHONE_RE.findall(text) if len(re.sub(r"\D", "", p)) >= 10]
    return list(dict.fromkeys(phones))


def _check_english_page(links: list[str]) -> bool:
    indicators = ("/en", "/english", "/eng", "/global", "lang=en")
    return any(any(ind in link.lower() for ind in indicators) for link in links)


def _wait_for_render(page, timeout_ms: int) -> None:
    """Wait for SPAs to replace initial loading shells with useful content."""
    try:
        page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    except Exception:
        pass
    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 15000))
    except Exception:
        pass
    for selector in (
        "[role='status']",
        ".loading",
        ".loader",
        ".spinner",
        ".animate-spin",
    ):
        try:
            page.locator(selector).first.wait_for(state="hidden", timeout=5000)
        except Exception:
            pass
    try:
        page.wait_for_function(
            """
            () => {
              const bodyText = document.body ? document.body.innerText.trim() : '';
              const loading = document.querySelector('[role="status"], .loading, .loader, .spinner, .animate-spin');
              const links = document.querySelectorAll('a[href]').length;
              return bodyText.length > 100 || links > 3 || !loading;
            }
            """,
            timeout=min(timeout_ms, 15000),
        )
    except Exception:
        pass
    try:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(700)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(500)
    except Exception:
        pass


def crawl_website(url: str, max_pages: int | None = None) -> dict:
    max_pages = max_pages or settings.max_pages_per_site
    timeout = settings.crawl_timeout
    delay = settings.crawl_delay
    normalized_input = url if "://" in url else f"https://{url}"
    parsed = urlparse(normalized_input)
    base_url = parsed._replace(query="", fragment="").geturl()
    base_origin = f"{parsed.scheme}://{parsed.netloc}/"
    base_domain = parsed.netloc.lower().replace("www.", "")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "url": url,
            "crawl_status": "failed",
            "error_message": "Playwright not installed",
            "extracted_text": "",
            "raw_html": "",
            "tech_stack": [],
            "has_english_page": False,
            "emails": [],
            "phones": [],
            "bod_members": [],
            "selected_pages": [],
        }

    all_text = ""
    all_html = ""
    all_links: list[str] = []
    all_candidates: list[dict[str, str]] = []
    tech_stack: list[str] = []
    found_emails: list[str] = []
    found_phones: list[str] = []
    found_bod: list[dict] = []
    selected_pages: list[str] = []
    page_results: list[dict] = []

    with sync_playwright() as pw:
        browser = None
        try:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()

            page.goto(base_url, timeout=timeout * 1000, wait_until="domcontentloaded")
            _wait_for_render(page, timeout * 1000)
            homepage_html = page.content()
            homepage_text = page.inner_text("body") if page.query_selector("body") else ""
            anchor_items = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(a => ({href: a.href || a.getAttribute('href') || '', text: a.innerText || '', title: a.title || '', aria: a.getAttribute('aria-label') || ''}))",
            )
            candidates = _extract_link_candidates_from_items(anchor_items, base_url)
            if not candidates:
                candidates = _extract_link_candidates(homepage_html, base_url)
            sitemap_candidates = _fetch_sitemap_candidates(base_origin, base_domain)
            if sitemap_candidates:
                logger.info("Found %d sitemap link candidates", len(sitemap_candidates))
                candidates.extend(sitemap_candidates)
            logger.info("Found %d internal homepage links", len(candidates))
            for candidate in candidates[:30]:
                logger.info("Homepage link candidate: %s | %s", candidate["url"], candidate.get("text", ""))

            all_candidates = list(candidates)
            hub_pages = _choose_hub_pages(candidates, limit=min(5, max_pages))
            logger.info("Selected %d real homepage hub links for second-level discovery", len(hub_pages))
            for hub_url in hub_pages:
                logger.info("Discovery hub page: %s", hub_url)

            # Crawl hub pages only to discover more real hrefs and extract useful data from them.
            for hub_url in hub_pages:
                try:
                    page.goto(hub_url, timeout=timeout * 1000, wait_until="domcontentloaded")
                    _wait_for_render(page, timeout * 1000)
                    hub_html = page.content()
                    hub_text = page.inner_text("body") if page.query_selector("body") else ""
                    hub_anchor_items = page.eval_on_selector_all(
                        "a[href]",
                        "els => els.map(a => ({href: a.href || a.getAttribute('href') || '', text: a.innerText || '', title: a.title || '', aria: a.getAttribute('aria-label') || ''}))",
                    )
                    hub_candidates = _extract_link_candidates_from_items(hub_anchor_items, hub_url)
                    logger.info("Found %d internal links on hub %s", len(hub_candidates), hub_url)
                    for candidate in hub_candidates[:20]:
                        logger.info("Hub link candidate: %s | %s", candidate["url"], candidate.get("text", ""))
                    all_candidates.extend(hub_candidates)

                    hub_links = [item["url"] for item in hub_candidates]
                    all_links.extend(hub_links)
                    hub_emails = [email for email in extract_public_emails(hub_text, None) if should_keep_public_email(email)]
                    hub_phones = extract_phone_numbers(hub_text)
                    hub_bod = extract_bod_from_text(hub_text)
                    hub_tech = _detect_tech_stack(hub_html)
                    found_emails.extend(hub_emails)
                    found_phones.extend(hub_phones)
                    for bod in hub_bod:
                        if bod["full_name"] not in {b["full_name"] for b in found_bod}:
                            found_bod.append(bod)
                    tech_stack.extend(hub_tech)
                    page_results.append({
                        "url": hub_url,
                        "crawl_status": "crawled",
                        "error_message": None,
                        "extracted_text": hub_text[:200000],
                        "raw_html": hub_html[:500000],
                        "tech_stack": hub_tech,
                        "has_english_page": _check_english_page(hub_links),
                        "emails": hub_emails,
                        "phones": hub_phones,
                        "bod_members": hub_bod,
                    })
                except Exception as exc:
                    logger.warning("Failed discovery crawl for hub %s: %s", hub_url, exc)
                time.sleep(delay)

            # Deduplicate candidates by URL before asking LLM to select final target pages.
            deduped_candidates = list({item["url"]: item for item in all_candidates}.values())
            logger.info("Total unique real discovered links for LLM selection: %d", len(deduped_candidates))
            pdf_urls = [item["url"] for item in deduped_candidates if _is_pdf_url(item["url"])]
            pdf_urls = list(dict.fromkeys(pdf_urls))[: settings.max_pdfs_per_site]
            selected_pages = [url for url in _choose_pages(base_url, deduped_candidates) if not _is_pdf_url(url)][:max_pages]

            logger.info("Selected %d pages for crawl", len(selected_pages))
            for selected_url in selected_pages:
                logger.info("Selected crawl page: %s", selected_url)
            for page_url in selected_pages:
                try:
                    page.goto(page_url, timeout=timeout * 1000, wait_until="domcontentloaded")
                    _wait_for_render(page, timeout * 1000)
                    html = page.content()
                    text = page.inner_text("body") if page.query_selector("body") else ""
                    all_text += f"\n--- {page_url} ---\n{text}\n"
                    all_html += html[:50000]
                    page_anchor_items = page.eval_on_selector_all(
                        "a[href]",
                        "els => els.map(a => ({href: a.href || a.getAttribute('href') || '', text: a.innerText || '', title: a.title || '', aria: a.getAttribute('aria-label') || ''}))",
                    )
                    page_candidates = _extract_link_candidates_from_items(page_anchor_items, page_url)
                    links = [item["url"] for item in page_candidates]
                    all_links.extend(links)
                    page_emails = [email for email in extract_public_emails(text, None) if should_keep_public_email(email)]
                    page_phones = extract_phone_numbers(text)
                    page_bod = extract_bod_from_text(text)
                    page_tech = _detect_tech_stack(html)
                    found_emails.extend(page_emails)
                    found_phones.extend(page_phones)
                    for bod in page_bod:
                        if bod["full_name"] not in {b["full_name"] for b in found_bod}:
                            found_bod.append(bod)
                    tech_stack.extend(page_tech)
                    page_results.append({
                        "url": page_url,
                        "crawl_status": "crawled",
                        "error_message": None,
                        "extracted_text": text[:200000],
                        "raw_html": html[:500000],
                        "tech_stack": page_tech,
                        "has_english_page": _check_english_page(links),
                        "emails": page_emails,
                        "phones": page_phones,
                        "bod_members": page_bod,
                    })
                    logger.info("Crawled %s", page_url)
                except Exception as exc:
                    logger.warning("Failed to crawl %s: %s", page_url, exc)
                    page_results.append({
                        "url": page_url,
                        "crawl_status": "failed",
                        "error_message": str(exc),
                        "extracted_text": "",
                        "raw_html": "",
                        "tech_stack": [],
                        "has_english_page": False,
                        "emails": [],
                        "phones": [],
                        "bod_members": [],
                    })
                time.sleep(delay)

            for pdf_url in pdf_urls:
                pdf_result = _download_pdf_page_result(pdf_url, base_domain)
                if not pdf_result:
                    continue
                found_emails.extend(pdf_result.get("emails", []))
                found_phones.extend(pdf_result.get("phones", []))
                for bod in pdf_result.get("bod_members", []):
                    if bod["full_name"] not in {b["full_name"] for b in found_bod}:
                        found_bod.append(bod)
                page_results.append(pdf_result)
                time.sleep(delay)
        except Exception as exc:
            logger.error("Browser launch or homepage crawl failed: %s", exc)
            return {
                "url": url,
                "crawl_status": "failed",
                "error_message": str(exc),
                "extracted_text": all_text[:200000],
                "raw_html": all_html[:500000],
                "tech_stack": list(dict.fromkeys(tech_stack)),
                "has_english_page": False,
                "emails": list(dict.fromkeys(found_emails)),
                "phones": list(dict.fromkeys(found_phones)),
                "bod_members": found_bod,
                "selected_pages": selected_pages,
                "pages": page_results,
            }
        finally:
            if browser:
                browser.close()

    return {
        "url": url,
        "crawl_status": "crawled",
        "error_message": None,
        "extracted_text": all_text[:200000],
        "raw_html": all_html[:500000],
        "tech_stack": list(dict.fromkeys(tech_stack)),
        "has_english_page": _check_english_page(all_links),
        "emails": list(dict.fromkeys(found_emails)),
        "phones": list(dict.fromkeys(found_phones)),
        "bod_members": found_bod,
        "selected_pages": selected_pages,
        "pages": page_results,
    }


def find_company_website(company_name: str) -> str | None:
    logger.info("Website search not yet implemented for %s, relying on DB data", company_name)
    return None


def crawl_and_save(company_id: int) -> dict | None:
    with get_session() as session:
        company = session.get(Company, company_id)
        if not company:
            logger.warning("Company %s not found", company_id)
            return None
        url = company.website_url
        if not url:
            existing_ws = session.execute(
                select(CompanyWebsite).where(CompanyWebsite.company_id == company_id)
            ).scalar_one_or_none()
            if existing_ws:
                url = existing_ws.url
        if not url:
            logger.info("No website URL for company %s", company_id)
            return None

    result = crawl_website(url)

    with get_session() as session:
        company = session.get(Company, company_id)
        if not company:
            return result
        now = datetime.now(timezone.utc).isoformat()

        pages = result.get("pages") or []
        if not pages:
            pages = [{
                "url": url,
                "crawl_status": result["crawl_status"],
                "extracted_text": result.get("extracted_text", ""),
                "raw_html": result.get("raw_html", ""),
                "tech_stack": result.get("tech_stack", []),
                "has_english_page": result.get("has_english_page"),
                "error_message": result.get("error_message"),
            }]
        deduped_pages = []
        seen_page_urls = set()
        for page_data in pages:
            page_url = page_data.get("url") or url
            if page_url in seen_page_urls:
                continue
            seen_page_urls.add(page_url)
            deduped_pages.append(page_data)
        pages = deduped_pages

        for page_data in pages:
            page_url = page_data.get("url") or url
            existing_page = session.execute(
                select(CompanyWebsite).where(
                    CompanyWebsite.company_id == company_id,
                    CompanyWebsite.url == page_url,
                )
            ).scalar_one_or_none()
            if existing_page:
                row = existing_page
            else:
                row = CompanyWebsite(company_id=company_id, url=page_url)
                session.add(row)
            row.crawl_status = page_data.get("crawl_status") or result["crawl_status"]
            row.extracted_text = page_data.get("extracted_text", "")
            row.raw_html = page_data.get("raw_html", "")
            row.tech_stack = ",".join(page_data.get("tech_stack", []))
            row.has_english_page = 1 if page_data.get("has_english_page") else 0
            row.error_message = page_data.get("error_message")
            row.crawled_at = now

        if result.get("phones"):
            company.phone = result["phones"][0]

        for bod_data in result.get("bod_members", []):
            existing_bod = session.execute(
                select(BodMember).where(
                    BodMember.company_id == company_id,
                    BodMember.full_name == bod_data["full_name"],
                )
            ).scalar_one_or_none()
            if not existing_bod:
                session.add(
                    BodMember(
                        company_id=company_id,
                        full_name=bod_data["full_name"],
                        title=bod_data.get("title"),
                        source="website",
                        last_updated=now,
                    )
                )

        if result.get("emails") and company.website_url:
            from email_tools.finder import save_found_emails

            save_found_emails(session, company_id, company.website_url, result["emails"])

    return result


def crawl_batch(limit: int = 100) -> list[dict]:
    with get_session() as session:
        rows = session.execute(
            select(Company.id, Company.website_url).where(Company.website_url.isnot(None)).limit(limit)
        ).all()
    results: list[dict] = []
    for company_id, website_url in rows:
        if not website_url:
            continue
        logger.info("Crawling company %s: %s", company_id, website_url)
        result = crawl_and_save(company_id)
        if result:
            results.append(result)
    return results
