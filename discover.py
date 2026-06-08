import re
import logging
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)

CONTACT_PATH_PATTERNS = [
    r"contact[-\w]*$", r"about[-\w]*$", r"get.in.touch", r"reach.us",
    r"联系我们", r"联系", r"关于我们",
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

PHONE_REGEX = re.compile(
    r"(?:\+?\d{1,3}[\s\-.()]*)?"
    r"(?:\(?\d{2,4}\)?[\s\-.()]*)?"
    r"\d{3,4}[\s\-.()]*\d{3,4}[\s\-.()]*\d{3,4}",
)

INTERNATIONAL_PHONE = re.compile(
    r"\+(?:9[976]\d|8[987530]\d|6[987]\d|5[90]\d|42\d|3[875]\d|"
    r"2[98654321]\d|9[8543210]|8[6421]|6[6543210]|5[87654321]|"
    r"4[987654310]|3[9643210]|2[70]|7|1)"
    r"(?:[\s.\-()]*\d){7,14}",
    re.VERBOSE,
)

WHATSAPP_LINK = re.compile(r"wa\.me/(\+?\d+)", re.IGNORECASE)

SKIP_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".doc", ".docx", ".xls", ".xlsx"}


def _is_valid_url(url):
    if not url:
        return False
    parsed = urlparse(url)
    ext = os_path_splitext(parsed.path)
    return ext not in SKIP_EXTENSIONS


def os_path_splitext(path):
    import os
    _, ext = os.path.splitext(path)
    return ext.lower()


class LeadDiscoverer:
    def __init__(self, api_key=None, cse_id=None):
        self.api_key = api_key or config.GOOGLE_API_KEY
        self.cse_id = cse_id or config.GOOGLE_CSE_ID
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENTS[0],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
        })

    def _rotate_ua(self):
        import random
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)

    def search(self, query, num=10):
        url = "https://www.googleapis.com/customsearch/v1"
        params = {
            "key": self.api_key,
            "cx": self.cse_id,
            "q": query,
            "num": min(num, 10),
        }
        try:
            resp = requests.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            items = data.get("items", [])
            logger.info(f"  Search '{query}': {len(items)} results (total: {data.get('searchInformation', {}).get('totalResults', '?')})")
            return [{"title": it.get("title"), "link": it.get("link"), "snippet": it.get("snippet")} for it in items]
        except requests.exceptions.RequestException as e:
            logger.error(f"  Google API error for '{query}': {e}")
            return []

    def _fetch_page(self, url, timeout=10):
        self._rotate_ua()
        try:
            resp = self.session.get(url, timeout=timeout, allow_redirects=True)
            resp.raise_for_status()
            ct = resp.headers.get("Content-Type", "")
            if "text/html" not in ct:
                return None
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
        except Exception as e:
            logger.debug(f"  Fetch failed: {url} — {e}")
            return None

    def _find_contact_links(self, soup, base_url):
        links = set()
        for a in soup.find_all("a", href=True):
            href = a["href"].lower().strip()
            text = a.get_text(strip=True).lower()
            combined = f"{href} {text}"

            for pattern in CONTACT_PATH_PATTERNS:
                if re.search(pattern, combined, re.IGNORECASE):
                    full = urljoin(base_url, a["href"])
                    if _is_valid_url(full):
                        links.add(full)
                    break
        return list(links)

    def extract_phone_numbers(self, text):
        if not text:
            return []
        phones = set()
        for m in INTERNATIONAL_PHONE.finditer(text):
            phones.add(m.group(0))
        if not phones:
            for m in PHONE_REGEX.finditer(text):
                raw = m.group(0)
                digits = re.sub(r"\D", "", raw)
                if 7 <= len(digits) <= 15:
                    phones.add(raw)
        for m in WHATSAPP_LINK.finditer(text):
            phones.add(m.group(1))
        return list(phones)

    def normalize_phone(self, phone):
        digits = re.sub(r"\D", "", phone)
        if 7 <= len(digits) <= 15:
            return digits
        return None

    def _extract_company_name(self, soup, url):
        og = soup.find("meta", property="og:site_name")
        if og and og.get("content"):
            return og["content"].strip()
        title = soup.find("title")
        if title:
            t = title.get_text(strip=True)
            for sep in [" | ", " - ", " — ", " :: "]:
                if sep in t:
                    return t.split(sep)[0].strip()
            if len(t) < 80:
                return t
        parsed = urlparse(url)
        domain = parsed.netloc.replace("www.", "")
        return domain.split(".")[0].capitalize()

    def scrape_contacts(self, url):
        html = self._fetch_page(url)
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")

        # Remove script / style noise
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()

        company_name = self._extract_company_name(soup, url)
        text = soup.get_text()
        phones = self.extract_phone_numbers(text)

        # Try contact pages
        contact_links = self._find_contact_links(soup, url)
        for cl in contact_links[:3]:
            ch = self._fetch_page(cl)
            if ch:
                cs = BeautifulSoup(ch, "html.parser")
                for tag in cs(["script", "style", "nav", "footer"]):
                    tag.decompose()
                phones.extend(self.extract_phone_numbers(cs.get_text()))

        normalized = []
        seen = set()
        for p in phones:
            np = self.normalize_phone(p)
            if np and np not in seen:
                seen.add(np)
                normalized.append(np)

        results = []
        for np in normalized:
            results.append({
                "phone_number": np,
                "company_name": company_name,
                "source_url": url,
            })
        return results

    def discover(self, queries, max_results_per_query=10):
        all_leads = []
        for query in queries:
            logger.info(f"Discovering: '{query}'")
            results = self.search(query, num=max_results_per_query)
            new_count = 0
            for result in results:
                link = result.get("link", "")
                if not link:
                    continue
                logger.debug(f"  Scraping: {link}")
                leads = self.scrape_contacts(link)
                for lead in leads:
                    all_leads.append((
                        lead["phone_number"],
                        lead["company_name"],
                        lead["source_url"],
                        None,  # industry
                    ))
                new_count += len(leads)
            logger.info(f"  Found {new_count} phone numbers from {len(results)} URLs")
        return all_leads
