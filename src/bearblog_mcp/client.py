"""Bear Blog API client using Playwright for browser-based authentication and requests."""

import asyncio
import glob
import html
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from dotenv import load_dotenv
from playwright.async_api import Browser, BrowserContext, Page, async_playwright

load_dotenv(override=True)

# Default path for persisting browser session state
DEFAULT_STATE_PATH = Path.home() / ".bearblog-session.json"

# Default path for the Chromium user data directory (persistent profile)
DEFAULT_CHROME_PROFILE = Path.home() / ".bearblog-chrome-profile"

# Default CDP port for the Chromium subprocess
_CDP_PORT = 9222


def _find_playwright_chromium() -> str:
    """Find the Chromium binary installed by Playwright.

    Returns:
        Path to Chromium executable

    Raises:
        FileNotFoundError: If Playwright's Chromium is not installed
    """
    system = platform.system()

    if system == "Darwin":
        cache_dir = Path.home() / "Library" / "Caches" / "ms-playwright"
        pattern = str(
            cache_dir / "chromium-*" / "chrome-mac-*"
            / "Google Chrome for Testing.app" / "Contents" / "MacOS"
            / "Google Chrome for Testing"
        )
    elif system == "Linux":
        cache_dir = Path.home() / ".cache" / "ms-playwright"
        pattern = str(cache_dir / "chromium-*" / "chrome-linux" / "chrome")
    elif system == "Windows":
        cache_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
        pattern = str(cache_dir / "chromium-*" / "chrome-win" / "chrome.exe")
    else:
        raise FileNotFoundError(f"Unsupported platform: {system}")

    matches = sorted(glob.glob(pattern))
    if matches:
        return matches[-1]

    raise FileNotFoundError(
        "Playwright's Chromium is not installed. Run: playwright install chromium"
    )


def _start_window_hider():
    """Continuously hide the 'Google Chrome for Testing' window on macOS.

    Runs in a background thread for the first few seconds after launch to
    ensure the window stays hidden even as pages load and Cloudflare
    challenges resolve.
    """
    if platform.system() != "Darwin":
        return

    import threading
    import time

    def _hide_loop():
        script = (
            'tell application "System Events"\n'
            '  if exists process "Google Chrome for Testing" then\n'
            '    set visible of process "Google Chrome for Testing" to false\n'
            '  end if\n'
            'end tell'
        )
        for _ in range(20):
            subprocess.run(["osascript", "-e", script], capture_output=True)
            time.sleep(0.5)

    thread = threading.Thread(target=_hide_loop, daemon=True)
    thread.start()


class BearBlogClient:
    """Client for interacting with Bear Blog's web interface via Playwright."""

    def __init__(
        self,
        email: Optional[str] = None,
        password: Optional[str] = None,
        subdomain: Optional[str] = None,
        base_url: Optional[str] = None,
        state_path: Optional[str] = None,
    ):
        """Initialize the Bear Blog client.

        Args:
            email: Bear Blog account email (defaults to BEAR_BLOG_EMAIL env var)
            password: Bear Blog account password (defaults to BEAR_BLOG_PASSWORD env var)
            subdomain: Blog subdomain (defaults to BEAR_BLOG_SUBDOMAIN env var)
            base_url: Base URL for Bear Blog (defaults to BEAR_BLOG_BASE_URL env var)
            state_path: Path for session state file (defaults to BEAR_BLOG_STATE_PATH env var)
        """
        self.email = email or os.getenv("BEAR_BLOG_EMAIL")
        self.password = password or os.getenv("BEAR_BLOG_PASSWORD")
        self.subdomain = subdomain or os.getenv("BEAR_BLOG_SUBDOMAIN")
        self.base_url = base_url or os.getenv("BEAR_BLOG_BASE_URL", "https://bearblog.dev")
        self.state_path = Path(
            state_path or os.getenv("BEAR_BLOG_STATE_PATH", str(DEFAULT_STATE_PATH))
        )

        if not all([self.email, self.password, self.subdomain]):
            raise ValueError(
                "Email, password, and subdomain must be provided or set in environment variables"
            )

        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._chrome_proc: Optional[subprocess.Popen] = None
        self._authenticated = False

    async def _ensure_browser(self):
        """Launch Chromium as a subprocess and connect Playwright via CDP.

        Chromium is launched as a regular process (not by Playwright) so that
        Cloudflare cannot detect automation markers. Playwright connects to
        it over the Chrome DevTools Protocol.
        """
        if self._browser is not None:
            return

        chromium_path = _find_playwright_chromium()
        profile_dir = str(DEFAULT_CHROME_PROFILE)

        self._chrome_proc = subprocess.Popen(
            [
                chromium_path,
                f"--remote-debugging-port={_CDP_PORT}",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Start hiding the Chromium window in the background
        _start_window_hider()

        # Wait for Chromium to start and open the debugging port
        await asyncio.sleep(2)

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.connect_over_cdp(
            f"http://localhost:{_CDP_PORT}"
        )

        self._context = self._browser.contexts[0]
        self._page = await self._context.new_page()

    async def _wait_for_cloudflare(self):
        """Wait for a Cloudflare challenge to resolve if one is present."""
        title = await self._page.title()
        if "just a moment" not in title.lower():
            return

        print("Waiting for Cloudflare verification...", file=sys.stderr)
        try:
            await self._page.wait_for_function(
                "() => !document.title.toLowerCase().includes('just a moment')",
                timeout=30000,
            )
        except Exception:
            raise RuntimeError(
                "Cloudflare challenge did not resolve. Please try again later."
            )

    async def _save_state(self):
        """Save browser session state to disk."""
        if self._context is not None:
            state = await self._context.storage_state()
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(state))

    async def _get_page_html(self, url: str) -> str:
        """Navigate to a URL and return the page HTML.

        Args:
            url: Full URL to navigate to

        Returns:
            Page HTML content
        """
        await self._ensure_browser()
        await self._page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self._wait_for_cloudflare()
        return await self._page.content()

    async def _submit_form(self, url: str, data: dict) -> dict:
        """Submit a form via JavaScript fetch and return the result.

        Args:
            url: The form action URL
            data: Form data dictionary

        Returns:
            Dictionary with 'status', 'url' (final URL after redirects), and 'html'
        """
        await self._ensure_browser()

        # Navigate to the page first to ensure we're on the right origin
        current_url = self._page.url
        if not current_url.startswith(self.base_url):
            await self._page.goto(url, wait_until="domcontentloaded")
            await self._wait_for_cloudflare()

        result = await self._page.evaluate(
            """async ([url, data]) => {
                const formData = new URLSearchParams();
                for (const [key, value] of Object.entries(data)) {
                    formData.append(key, value);
                }
                const resp = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/x-www-form-urlencoded',
                    },
                    body: formData.toString(),
                });
                const text = await resp.text();
                return { status: resp.status, url: resp.url, html: text };
            }""",
            [url, data],
        )
        return result

    async def _get_csrf_token(self) -> str:
        """Extract CSRF token from the current page cookies."""
        await self._ensure_browser()
        cookies = await self._context.cookies()
        for cookie in cookies:
            if cookie["name"] == "csrftoken":
                return cookie["value"]
        return ""

    async def authenticate(self) -> bool:
        """Authenticate with Bear Blog and establish session.

        Returns:
            True if authentication successful, False otherwise
        """
        await self._ensure_browser()

        login_url = urljoin(self.base_url, "/accounts/login/")

        # Navigate to login page
        await self._page.goto(login_url, wait_until="domcontentloaded", timeout=60000)
        await self._wait_for_cloudflare()

        # Check if we're already logged in (redirected away from login)
        if "/accounts/login" not in self._page.url:
            self._authenticated = True
            await self._save_state()
            return True

        # Fill and submit the login form
        await self._page.fill('input[name="login"]', self.email)
        await self._page.fill('input[name="password"]', self.password)
        await self._page.click('button[type="submit"], input[type="submit"]')
        await self._page.wait_for_load_state("domcontentloaded")

        # Check for login errors
        page_html = await self._page.content()
        has_error = '<ul class="errorlist">' in page_html
        self._authenticated = not has_error

        if self._authenticated:
            await self._save_state()

        return self._authenticated

    async def _ensure_authenticated(self):
        """Ensure the client is authenticated, authenticate if not."""
        if not self._authenticated:
            if not await self.authenticate():
                raise RuntimeError("Failed to authenticate with Bear Blog")

    async def list_posts(self) -> list[dict]:
        """List all blog posts.

        Returns:
            List of post dictionaries with id, title, date, and published status
        """
        await self._ensure_authenticated()

        posts_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/")
        response_html = await self._get_page_html(posts_url)

        # Parse post list from HTML
        posts = []
        post_pattern = r'<a href="/[^/]+/dashboard/posts/([^/]+)/">\s*([^<]+)</a>'
        date_pattern = r'<time datetime="([^"]+)">'
        unpublished_pattern = r'<small>\(not published\)</small>'

        post_matches = list(re.finditer(post_pattern, response_html, re.DOTALL))
        date_matches = list(re.finditer(date_pattern, response_html))

        for i, post_match in enumerate(post_matches):
            post_id = post_match.group(1)
            title_raw = post_match.group(2).strip()
            title = title_raw.split('\n')[0].strip()

            if not post_id or post_id in ['new', '']:
                continue

            post_start = post_match.start()
            date = None
            for date_match in reversed(date_matches):
                if date_match.start() < post_start:
                    date = date_match.group(1)
                    break

            next_200_chars = response_html[post_match.end():post_match.end() + 200]
            published = unpublished_pattern not in next_200_chars

            posts.append({
                "id": post_id,
                "title": title,
                "date": date or "",
                "published": published
            })

        return posts

    async def get_post(self, post_id: str) -> dict:
        """Get a specific post by ID.

        Args:
            post_id: The post ID

        Returns:
            Dictionary with title, slug, published_date, content, and published status
        """
        await self._ensure_authenticated()

        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        response_html = await self._get_page_html(post_url)

        # Extract header content (title, slug, published_date)
        header_match = re.search(
            r'<div[^>]*id="header_content"[^>]*>(.*?)</div>', response_html, re.DOTALL
        )
        if not header_match:
            raise ValueError("Could not find header content in post")

        header_html = header_match.group(1)

        # Parse header fields (unescape HTML entities)
        title_match = re.search(r"<b>title:</b>\s*([^<\n]+)", header_html)
        slug_match = re.search(r"<b>link:</b>\s*([^<\n]+)", header_html)
        date_match = re.search(r'<span id="published-date">([^<]+)</span>', header_html)

        # Extract body content (unescape HTML entities)
        body_match = re.search(
            r'<textarea[^>]*name="body_content"[^>]*>(.*?)</textarea>', response_html, re.DOTALL
        )
        if not body_match:
            raise ValueError("Could not find body content in post")

        # Extract publish status
        publish_match = re.search(r'name="publish"[^>]*value="([^"]+)"', response_html)

        return {
            "id": post_id,
            "title": html.unescape(title_match.group(1).strip()) if title_match else "",
            "slug": slug_match.group(1).strip() if slug_match else "",
            "published_date": date_match.group(1).strip() if date_match else "",
            "content": html.unescape(body_match.group(1).strip()),
            "published": publish_match.group(1) == "true" if publish_match else False,
        }

    async def update_post(
        self,
        post_id: str,
        title: Optional[str] = None,
        slug: Optional[str] = None,
        content: Optional[str] = None,
        published_date: Optional[str] = None,
        publish: Optional[bool] = None,
    ) -> bool:
        """Update an existing post.

        Args:
            post_id: The post ID
            title: New title (optional)
            slug: New slug (optional)
            content: New content (optional)
            published_date: New published date (optional)
            publish: Whether to publish the post (optional)

        Returns:
            True if update successful
        """
        await self._ensure_authenticated()

        # Get current post data
        current = await self.get_post(post_id)

        # Use provided values or fall back to current
        title = title if title is not None else current["title"]
        slug = slug if slug is not None else current["slug"]
        content = content if content is not None else current["content"]
        published_date = (
            published_date if published_date is not None else current["published_date"]
        )
        publish = publish if publish is not None else current["published"]

        # Build header content
        header_content = f"title: {title}\r\nlink: {slug}\r\npublished_date: {published_date}"

        # Submit update
        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        csrf_token = await self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = await self._submit_form(post_url, data)
        return result["status"] == 200

    async def create_post(
        self, title: str, content: str, slug: Optional[str] = None, publish: bool = False
    ) -> Optional[str]:
        """Create a new post.

        Args:
            title: Post title
            content: Post content (markdown)
            slug: URL slug (optional, will be auto-generated if not provided)
            publish: Whether to publish immediately (default: False)

        Returns:
            Post ID if successful, None otherwise
        """
        await self._ensure_authenticated()

        new_post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/new/")

        # Navigate to the new post page first to get CSRF token
        await self._get_page_html(new_post_url)
        csrf_token = await self._get_csrf_token()

        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = f"title: {title}\r\nlink: {slug}"

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = await self._submit_form(new_post_url, data)

        # Extract post ID from the final URL after redirect
        if result["status"] == 200:
            match = re.search(r"/posts/([^/]+)/", result.get("url", ""))
            if match:
                return match.group(1)

        return None

    async def delete_post(self, post_id: str) -> bool:
        """Delete a post.

        Args:
            post_id: The post ID

        Returns:
            True if deletion successful
        """
        await self._ensure_authenticated()

        delete_url = urljoin(
            self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/delete/"
        )

        # Navigate to delete page first for CSRF token
        await self._get_page_html(delete_url)
        csrf_token = await self._get_csrf_token()

        result = await self._submit_form(
            delete_url,
            {"csrfmiddlewaretoken": csrf_token},
        )

        # Successful deletion redirects to the posts list (status 200 after redirect)
        return result["status"] == 200

    # Page management methods

    async def list_pages(self) -> list[dict]:
        """List all pages.

        Returns:
            List of page dictionaries with id, title, date, and published status
        """
        await self._ensure_authenticated()

        pages_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/pages/")
        response_html = await self._get_page_html(pages_url)

        pages = []
        post_pattern = r'<a href="/[^/]+/dashboard/posts/([^/]+)/">\s*([^<]+)</a>'
        date_pattern = r'<time datetime="([^"]+)">'
        unpublished_pattern = r'<small>\(not published\)</small>'

        post_matches = list(re.finditer(post_pattern, response_html, re.DOTALL))
        date_matches = list(re.finditer(date_pattern, response_html))

        for i, post_match in enumerate(post_matches):
            post_id = post_match.group(1)
            title_raw = post_match.group(2).strip()
            title = title_raw.split('\n')[0].strip()

            if not post_id or post_id in ['new', '']:
                continue

            post_start = post_match.start()
            date = None
            for date_match in reversed(date_matches):
                if date_match.start() < post_start:
                    date = date_match.group(1)
                    break

            next_200_chars = response_html[post_match.end():post_match.end() + 200]
            published = unpublished_pattern not in next_200_chars

            pages.append({
                "id": post_id,
                "title": title,
                "date": date or "",
                "published": published
            })

        return pages

    async def get_page(self, page_id: str) -> dict:
        """Get a specific page by ID.

        Args:
            page_id: The page ID

        Returns:
            Dictionary with title, slug, published_date, content, and published status
        """
        return await self.get_post(page_id)

    async def create_page(
        self, title: str, content: str, slug: Optional[str] = None, publish: bool = False
    ) -> Optional[str]:
        """Create a new page.

        Args:
            title: Page title
            content: Page content (markdown)
            slug: URL slug (optional, will be auto-generated if not provided)
            publish: Whether to publish immediately (default: False)

        Returns:
            Page ID if successful, None otherwise
        """
        await self._ensure_authenticated()

        new_page_url = urljoin(
            self.base_url, f"/{self.subdomain}/dashboard/posts/new/?is_page=True"
        )

        # Navigate to the new page URL first to get CSRF token
        await self._get_page_html(new_page_url)
        csrf_token = await self._get_csrf_token()

        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = f"title: {title}\r\nlink: {slug}"

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = await self._submit_form(new_page_url, data)

        # Extract page ID from the final URL after redirect
        if result["status"] == 200:
            match = re.search(r"/posts/([^/]+)/", result.get("url", ""))
            if match:
                return match.group(1)

        return None

    async def update_page(
        self,
        page_id: str,
        title: Optional[str] = None,
        slug: Optional[str] = None,
        content: Optional[str] = None,
        published_date: Optional[str] = None,
        publish: Optional[bool] = None,
    ) -> bool:
        """Update an existing page.

        Args:
            page_id: The page ID
            title: New title (optional)
            slug: New slug (optional)
            content: New content (optional)
            published_date: New published date (optional)
            publish: Whether to publish the page (optional)

        Returns:
            True if update successful
        """
        return await self.update_post(
            post_id=page_id,
            title=title,
            slug=slug,
            content=content,
            published_date=published_date,
            publish=publish,
        )

    async def delete_page(self, page_id: str) -> bool:
        """Delete a page.

        Args:
            page_id: The page ID

        Returns:
            True if deletion successful
        """
        return await self.delete_post(page_id)

    # Blog settings management

    async def get_blog_settings(self) -> dict:
        """Get blog settings.

        Returns:
            Dictionary containing blog settings
        """
        await self._ensure_authenticated()

        # Get basic settings
        settings_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/")
        response_html = await self._get_page_html(settings_url)

        settings = {}

        subdomain_match = re.search(r'name="subdomain"\s+value="([^"]+)"', response_html)
        if subdomain_match:
            settings['subdomain'] = subdomain_match.group(1)

        lang_match = re.search(r'name="lang"[^>]+value="([^"]+)"', response_html)
        if lang_match:
            settings['lang'] = lang_match.group(1)

        # Get advanced settings
        advanced_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/advanced/")
        response_html = await self._get_page_html(advanced_url)

        analytics_match = re.search(r'name="analytics_active"[^>]+(checked)', response_html)
        settings['analytics_active'] = bool(analytics_match)

        date_format_match = re.search(
            r'name="date_format"[^>]+value="([^"]*)"', response_html
        )
        settings['date_format'] = date_format_match.group(1) if date_format_match else ""

        fathom_match = re.search(r'name="fathom_site_id"[^>]+value="([^"]*)"', response_html)
        settings['fathom_site_id'] = fathom_match.group(1) if fathom_match else ""

        blog_path_match = re.search(r'name="blog_path"\s+value="([^"]+)"', response_html)
        settings['blog_path'] = blog_path_match.group(1) if blog_path_match else ""

        rss_alias_match = re.search(r'name="rss_alias"[^>]+value="([^"]*)"', response_html)
        settings['rss_alias'] = rss_alias_match.group(1) if rss_alias_match else ""

        meta_tag_match = re.search(r'name="meta_tag"[^>]+value="([^"]*)"', response_html)
        settings['meta_tag'] = meta_tag_match.group(1) if meta_tag_match else ""

        robots_match = re.search(
            r'<textarea name="robots_txt"[^>]*>(.*?)</textarea>', response_html, re.DOTALL
        )
        settings['robots_txt'] = robots_match.group(1).strip() if robots_match else ""

        return settings

    async def update_blog_settings(
        self,
        subdomain: Optional[str] = None,
        lang: Optional[str] = None,
        analytics_active: Optional[bool] = None,
        date_format: Optional[str] = None,
        fathom_site_id: Optional[str] = None,
        blog_path: Optional[str] = None,
        rss_alias: Optional[str] = None,
        meta_tag: Optional[str] = None,
        robots_txt: Optional[str] = None,
    ) -> bool:
        """Update blog settings.

        Args:
            subdomain: Blog subdomain (optional)
            lang: Language code (optional)
            analytics_active: Enable/disable analytics (optional)
            date_format: Custom date format (optional)
            fathom_site_id: Fathom analytics site ID (optional)
            blog_path: Path prefix for blog posts (optional)
            rss_alias: Custom RSS feed path (optional)
            meta_tag: Custom meta tag (optional)
            robots_txt: robots.txt content (optional)

        Returns:
            True if update successful
        """
        await self._ensure_authenticated()

        current = await self.get_blog_settings()

        # Update basic settings
        if subdomain is not None or lang is not None:
            settings_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/")
            csrf_token = await self._get_csrf_token()

            data = {
                "csrfmiddlewaretoken": csrf_token,
                "subdomain": subdomain if subdomain is not None else current['subdomain'],
                "lang": lang if lang is not None else current['lang'],
            }

            result = await self._submit_form(settings_url, data)
            if result["status"] != 200:
                return False

        # Update advanced settings
        advanced_fields = {
            'analytics_active': analytics_active,
            'date_format': date_format,
            'fathom_site_id': fathom_site_id,
            'blog_path': blog_path,
            'rss_alias': rss_alias,
            'meta_tag': meta_tag,
            'robots_txt': robots_txt,
        }

        if any(v is not None for v in advanced_fields.values()):
            advanced_url = urljoin(
                self.base_url, f"/{self.subdomain}/dashboard/settings/advanced/"
            )
            csrf_token = await self._get_csrf_token()

            data = {
                "csrfmiddlewaretoken": csrf_token,
                "blog_path": blog_path if blog_path is not None else current['blog_path'],
                "rss_alias": rss_alias if rss_alias is not None else current['rss_alias'],
                "date_format": date_format if date_format is not None else current['date_format'],
                "fathom_site_id": (
                    fathom_site_id if fathom_site_id is not None else current['fathom_site_id']
                ),
                "meta_tag": meta_tag if meta_tag is not None else current['meta_tag'],
                "robots_txt": robots_txt if robots_txt is not None else current['robots_txt'],
            }

            if analytics_active is not None:
                if analytics_active:
                    data["analytics_active"] = "on"
            elif current['analytics_active']:
                data["analytics_active"] = "on"

            result = await self._submit_form(advanced_url, data)
            if result["status"] != 200:
                return False

        return True

    # Home page content management

    async def get_home_page(self) -> dict:
        """Get home page content.

        Returns:
            Dictionary containing title, favicon, meta_image, meta_description, content
        """
        await self._ensure_authenticated()

        home_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/")
        response_html = await self._get_page_html(home_url)

        header_match = re.search(
            r'<div[^>]*id="header_content"[^>]*>(.*?)</div>', response_html, re.DOTALL
        )

        home_page = {}

        if header_match:
            header_html = header_match.group(1)

            title_match = re.search(
                r'<b>title:</b>\s*([^<]+?)(?:<br>|</div>|\n)', header_html, re.IGNORECASE
            )
            if title_match:
                title_text = title_match.group(1).strip()
                home_page['title'] = html.unescape(html.unescape(title_text))
            else:
                home_page['title'] = ""

            favicon_match = re.search(
                r'(?:<b>)?favicon:(?:</b>)?\s*([^<\n]+)', header_html, re.IGNORECASE
            )
            if favicon_match:
                favicon_text = favicon_match.group(1).strip()
                home_page['favicon'] = html.unescape(html.unescape(favicon_text))
            else:
                home_page['favicon'] = ""

            meta_image_match = re.search(
                r'(?:<b>)?meta_image:(?:</b>)?\s*([^<\n]+)', header_html, re.IGNORECASE
            )
            if meta_image_match:
                meta_image_text = meta_image_match.group(1).strip()
                home_page['meta_image'] = html.unescape(html.unescape(meta_image_text))
            else:
                home_page['meta_image'] = ""

            meta_desc_match = re.search(
                r'(?:<b>)?meta_description:(?:</b>)?\s*([^<\n]+)', header_html, re.IGNORECASE
            )
            if meta_desc_match:
                meta_desc_text = meta_desc_match.group(1).strip()
                meta_desc_text = re.sub(r'\s*___\s*$', '', meta_desc_text)
                home_page['meta_description'] = html.unescape(html.unescape(meta_desc_text))
            else:
                home_page['meta_description'] = ""

        body_match = re.search(
            r'<textarea[^>]*name="body_content"[^>]*>(.*?)</textarea>', response_html, re.DOTALL
        )
        if body_match:
            home_page['content'] = html.unescape(body_match.group(1).strip())
        else:
            home_page['content'] = ""

        return home_page

    async def update_home_page(
        self,
        title: Optional[str] = None,
        favicon: Optional[str] = None,
        meta_description: Optional[str] = None,
        meta_image: Optional[str] = None,
        content: Optional[str] = None,
    ) -> bool:
        """Update home page content.

        Args:
            title: Blog title (optional)
            favicon: Favicon emoji or URL (optional)
            meta_description: Meta description for SEO (optional)
            meta_image: Meta image URL for social sharing (optional)
            content: Home page body content in markdown (optional)

        Returns:
            True if update successful
        """
        await self._ensure_authenticated()

        current = await self.get_home_page()

        header_lines = []
        header_lines.append(f"title: {title if title is not None else current['title']}")

        favicon_val = favicon if favicon is not None else current['favicon']
        if favicon_val:
            header_lines.append(f"favicon: {favicon_val}")

        meta_desc_val = (
            meta_description if meta_description is not None else current['meta_description']
        )
        if meta_desc_val:
            header_lines.append(f"meta_description: {meta_desc_val}")

        meta_image_val = meta_image if meta_image is not None else current['meta_image']
        if meta_image_val:
            header_lines.append(f"meta_image: {meta_image_val}")

        header_content = "\r\n".join(header_lines)

        home_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/")
        csrf_token = await self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content if content is not None else current['content'],
        }

        result = await self._submit_form(home_url, data)
        return result["status"] == 200

    async def get_navigation(self) -> str:
        """Get navigation links.

        Returns:
            Navigation content as markdown-formatted string
        """
        await self._ensure_authenticated()

        nav_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/nav/")
        response_html = await self._get_page_html(nav_url)

        nav_match = re.search(
            r'<textarea[^>]*name="nav"[^>]*>(.*?)</textarea>', response_html, re.DOTALL
        )

        if nav_match:
            return html.unescape(nav_match.group(1).strip())

        return ""

    async def update_navigation(self, nav_content: str) -> bool:
        """Update navigation links.

        Args:
            nav_content: Navigation content in markdown format

        Returns:
            True if update successful
        """
        await self._ensure_authenticated()

        nav_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/nav/")
        csrf_token = await self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "nav": nav_content,
        }

        result = await self._submit_form(nav_url, data)
        return result["status"] == 200

    async def get_styles(self) -> str:
        """Get custom CSS styles.

        Returns:
            Custom CSS content as string
        """
        await self._ensure_authenticated()

        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        response_html = await self._get_page_html(styles_url)

        styles_match = re.search(
            r'<textarea[^>]*name="custom_styles"[^>]*>(.*?)</textarea>',
            response_html,
            re.DOTALL,
        )

        if styles_match:
            return html.unescape(styles_match.group(1).strip())

        return ""

    async def update_styles(self, css_content: str) -> bool:
        """Update custom CSS styles.

        Args:
            css_content: Custom CSS content

        Returns:
            True if update successful
        """
        await self._ensure_authenticated()

        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        csrf_token = await self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "custom_styles": css_content,
            "codemirror_enabled": "on",
        }

        result = await self._submit_form(styles_url, data)
        return result["status"] == 200

    async def apply_theme(self, theme_name: str) -> bool:
        """Apply a pre-built theme.

        WARNING: This will overwrite your current custom CSS!

        Args:
            theme_name: Theme name (e.g., 'default', 'writer', 'sakura', 'water')

        Returns:
            True if theme applied successfully
        """
        await self._ensure_authenticated()

        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        csrf_token = await self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "stylesheet": theme_name,
        }

        result = await self._submit_form(styles_url, data)
        return result["status"] == 200

    async def list_themes(self) -> list[str]:
        """Get list of available themes.

        Returns:
            List of theme names
        """
        await self._ensure_authenticated()

        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        response_html = await self._get_page_html(styles_url)

        theme_matches = re.findall(
            r'<input type="hidden" name="stylesheet" value="([^"]+)">', response_html
        )

        themes = sorted(set(theme_matches))
        return themes

    async def close(self):
        """Close the browser and clean up resources."""
        if self._browser is not None:
            await self._save_state()
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        if self._chrome_proc is not None:
            self._chrome_proc.terminate()
            self._chrome_proc.wait()
            self._chrome_proc = None
