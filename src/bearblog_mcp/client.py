"""Bear Blog API client using requests with manual session cookies."""

import html
import os
import re
from typing import Optional
from urllib.parse import urljoin

import requests
from dotenv import load_dotenv

load_dotenv(override=True)

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class BearBlogClient:
    """Client for interacting with Bear Blog's web interface via requests.

    Requires manual session cookies obtained from a browser login.
    Set BEAR_BLOG_SESSION_ID and BEAR_BLOG_CSRF_TOKEN environment variables
    (or pass them to the constructor).
    """

    def __init__(
        self,
        subdomain: Optional[str] = None,
        base_url: Optional[str] = None,
        session_id: Optional[str] = None,
        csrf_token: Optional[str] = None,
    ):
        """Initialize the Bear Blog client.

        Args:
            subdomain: Blog subdomain (defaults to BEAR_BLOG_SUBDOMAIN env var)
            base_url: Base URL for Bear Blog (defaults to BEAR_BLOG_BASE_URL env var)
            session_id: Django session ID cookie (defaults to BEAR_BLOG_SESSION_ID env var)
            csrf_token: Django CSRF token cookie (defaults to BEAR_BLOG_CSRF_TOKEN env var)
        """
        self.subdomain = subdomain or os.getenv("BEAR_BLOG_SUBDOMAIN")
        self.base_url = base_url or os.getenv("BEAR_BLOG_BASE_URL", "https://bearblog.dev")
        self._session_id = session_id or os.getenv("BEAR_BLOG_SESSION_ID")
        self._csrf_token = csrf_token or os.getenv("BEAR_BLOG_CSRF_TOKEN")

        if not self.subdomain:
            raise ValueError(
                "Subdomain must be provided or set via BEAR_BLOG_SUBDOMAIN env var"
            )
        if not self._session_id or not self._csrf_token:
            raise ValueError(
                "Session cookies required. Log into bearblog.dev in your browser, "
                "then copy sessionid and csrftoken from DevTools > Application > Cookies. "
                "Set them as BEAR_BLOG_SESSION_ID and BEAR_BLOG_CSRF_TOKEN env vars."
            )

        self._session = requests.Session()
        self._session.cookies.set("sessionid", self._session_id, domain="bearblog.dev")
        self._session.cookies.set("csrftoken", self._csrf_token, domain="bearblog.dev")
        self._session.headers.update({
            "User-Agent": _USER_AGENT,
            "Referer": self.base_url,
        })

    async def authenticate(self) -> bool:
        """Verify that the session cookies are valid.

        Returns:
            True if the session is valid
        """
        url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/")
        resp = self._session.get(url, allow_redirects=False)

        if resp.status_code == 200 and "dashboard" in resp.text.lower():
            return True

        if resp.status_code == 302:
            raise RuntimeError(
                "Session cookies are expired or invalid. "
                "Log into bearblog.dev in your browser and update "
                "BEAR_BLOG_SESSION_ID and BEAR_BLOG_CSRF_TOKEN."
            )

        raise RuntimeError(f"Unexpected response: {resp.status_code}")

    def _get_page_html(self, url: str) -> str:
        """Fetch a page and return its HTML.

        Args:
            url: Full URL to fetch

        Returns:
            Page HTML content
        """
        resp = self._session.get(url)
        resp.raise_for_status()
        return resp.text

    def _submit_form(self, url: str, data: dict) -> dict:
        """Submit a form via POST and return the result.

        Args:
            url: The form action URL
            data: Form data dictionary

        Returns:
            Dictionary with 'status', 'url' (final URL after redirects), and 'html'
        """
        resp = self._session.post(url, data=data)
        return {"status": resp.status_code, "url": str(resp.url), "html": resp.text}

    def _get_csrf_token(self) -> str:
        """Return the CSRF token from the session cookies."""
        return self._csrf_token

    # Post management

    async def list_posts(self) -> list[dict]:
        """List all blog posts.

        Returns:
            List of post dictionaries with id, title, date, and published status
        """
        posts_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/")
        response_html = self._get_page_html(posts_url)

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

    def _parse_header_attr(self, header_html: str, key: str) -> str:
        """Parse a single attribute from header_content HTML.

        Handles both bold and non-bold label formats.

        Args:
            header_html: The inner HTML of the header_content div
            key: The attribute key to parse (e.g., 'title', 'meta_description')

        Returns:
            The attribute value, or empty string if not found
        """
        match = re.search(
            rf'(?:<b>)?{re.escape(key)}:(?:</b>)?\s*([^<\n]+)', header_html, re.IGNORECASE
        )
        if match:
            return html.unescape(match.group(1).strip())
        return ""

    def _build_header_content(
        self,
        title: str,
        slug: str,
        published_date: str = "",
        alias: str = "",
        canonical_url: str = "",
        is_page: Optional[bool] = None,
        meta_description: str = "",
        meta_image: str = "",
        lang: str = "",
        tags: str = "",
        make_discoverable: Optional[bool] = None,
    ) -> str:
        """Build the header_content string from post attributes.

        Args:
            title: Post title
            slug: URL slug
            published_date: Publication date
            alias: URL alias
            canonical_url: Canonical URL
            is_page: Whether this is a page (not a post)
            meta_description: Meta description for SEO
            meta_image: Meta image URL for social sharing
            lang: Language code
            tags: Comma-separated tags
            make_discoverable: Whether to make the post discoverable

        Returns:
            Formatted header_content string with CRLF line endings
        """
        lines = [f"title: {title}", f"link: {slug}"]

        if alias:
            lines.append(f"alias: {alias}")
        if canonical_url:
            lines.append(f"canonical_url: {canonical_url}")
        if published_date:
            lines.append(f"published_date: {published_date}")
        if is_page is not None:
            lines.append(f"is_page: {'true' if is_page else 'false'}")
        if meta_description:
            lines.append(f"meta_description: {meta_description}")
        if meta_image:
            lines.append(f"meta_image: {meta_image}")
        if lang:
            lines.append(f"lang: {lang}")
        if tags:
            lines.append(f"tags: {tags}")
        if make_discoverable is not None:
            lines.append(f"make_discoverable: {'true' if make_discoverable else 'false'}")

        return "\r\n".join(lines)

    async def get_post(self, post_id: str) -> dict:
        """Get a specific post by ID.

        Args:
            post_id: The post ID

        Returns:
            Dictionary with all post attributes including title, slug, content, and metadata.
            Note: is_page and make_discoverable are write-only attributes — Bear Blog
            accepts them when saving but does not render them back in the header HTML.
        """
        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        response_html = self._get_page_html(post_url)

        header_match = re.search(
            r'<div[^>]*id="header_content"[^>]*>(.*?)</div>', response_html, re.DOTALL
        )
        if not header_match:
            raise ValueError("Could not find header content in post")

        header_html = header_match.group(1)

        # Parse published_date with its special span wrapper first, fall back to generic
        date_match = re.search(r'<span id="published-date">([^<]+)</span>', header_html)
        published_date = date_match.group(1).strip() if date_match else self._parse_header_attr(
            header_html, "published_date"
        )

        body_match = re.search(
            r'<textarea[^>]*name="body_content"[^>]*>(.*?)</textarea>', response_html, re.DOTALL
        )
        if not body_match:
            raise ValueError("Could not find body content in post")

        publish_match = re.search(r'name="publish"[^>]*value="([^"]+)"', response_html)

        return {
            "id": post_id,
            "title": self._parse_header_attr(header_html, "title"),
            "slug": self._parse_header_attr(header_html, "link"),
            "alias": self._parse_header_attr(header_html, "alias"),
            "canonical_url": self._parse_header_attr(header_html, "canonical_url"),
            "published_date": published_date,
            "meta_description": self._parse_header_attr(header_html, "meta_description"),
            "meta_image": self._parse_header_attr(header_html, "meta_image"),
            "lang": self._parse_header_attr(header_html, "lang"),
            "tags": self._parse_header_attr(header_html, "tags"),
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
        alias: Optional[str] = None,
        canonical_url: Optional[str] = None,
        is_page: Optional[bool] = None,
        meta_description: Optional[str] = None,
        meta_image: Optional[str] = None,
        lang: Optional[str] = None,
        tags: Optional[str] = None,
        make_discoverable: Optional[bool] = None,
    ) -> bool:
        """Update an existing post.

        Args:
            post_id: The post ID
            title: New title (optional)
            slug: New slug (optional)
            content: New content (optional)
            published_date: New published date (optional)
            publish: Whether to publish the post (optional)
            alias: URL alias (optional)
            canonical_url: Canonical URL (optional)
            is_page: Whether this is a page (optional)
            meta_description: Meta description for SEO (optional)
            meta_image: Meta image URL for social sharing (optional)
            lang: Language code (optional)
            tags: Comma-separated tags (optional)
            make_discoverable: Whether to make discoverable (optional)

        Returns:
            True if update successful
        """
        current = await self.get_post(post_id)

        title = title if title is not None else current["title"]
        slug = slug if slug is not None else current["slug"]
        content = content if content is not None else current["content"]
        published_date = (
            published_date if published_date is not None else current["published_date"]
        )
        publish = publish if publish is not None else current["published"]
        alias = alias if alias is not None else current["alias"]
        canonical_url = (
            canonical_url if canonical_url is not None else current["canonical_url"]
        )
        # is_page and make_discoverable are write-only: Bear Blog doesn't render
        # them back in the header HTML, so we can only pass them through if
        # explicitly provided by the caller
        meta_description = (
            meta_description if meta_description is not None else current["meta_description"]
        )
        meta_image = meta_image if meta_image is not None else current["meta_image"]
        lang = lang if lang is not None else current["lang"]
        tags = tags if tags is not None else current["tags"]

        header_content = self._build_header_content(
            title=title,
            slug=slug,
            published_date=published_date,
            alias=alias,
            canonical_url=canonical_url,
            is_page=is_page,
            meta_description=meta_description,
            meta_image=meta_image,
            lang=lang,
            tags=tags,
            make_discoverable=make_discoverable,
        )

        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = self._submit_form(post_url, data)
        return result["status"] == 200

    async def create_post(
        self,
        title: str,
        content: str,
        slug: Optional[str] = None,
        publish: bool = False,
        alias: Optional[str] = None,
        canonical_url: Optional[str] = None,
        meta_description: Optional[str] = None,
        meta_image: Optional[str] = None,
        lang: Optional[str] = None,
        tags: Optional[str] = None,
        make_discoverable: Optional[bool] = None,
    ) -> Optional[str]:
        """Create a new post.

        Args:
            title: Post title
            content: Post content (markdown)
            slug: URL slug (optional, will be auto-generated if not provided)
            publish: Whether to publish immediately (default: False)
            alias: URL alias (optional)
            canonical_url: Canonical URL (optional)
            meta_description: Meta description for SEO (optional)
            meta_image: Meta image URL for social sharing (optional)
            lang: Language code (optional)
            tags: Comma-separated tags (optional)
            make_discoverable: Whether to make discoverable (optional)

        Returns:
            Post ID if successful, None otherwise
        """
        new_post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/new/")
        csrf_token = self._get_csrf_token()

        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = self._build_header_content(
            title=title,
            slug=slug,
            alias=alias or "",
            canonical_url=canonical_url or "",
            meta_description=meta_description or "",
            meta_image=meta_image or "",
            lang=lang or "",
            tags=tags or "",
            make_discoverable=make_discoverable,
        )

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = self._submit_form(new_post_url, data)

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
        delete_url = urljoin(
            self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/delete/"
        )
        csrf_token = self._get_csrf_token()

        result = self._submit_form(
            delete_url,
            {"csrfmiddlewaretoken": csrf_token},
        )

        return result["status"] == 200

    # Page management methods

    async def list_pages(self) -> list[dict]:
        """List all pages.

        Returns:
            List of page dictionaries with id, title, date, and published status
        """
        pages_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/pages/")
        response_html = self._get_page_html(pages_url)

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
        self,
        title: str,
        content: str,
        slug: Optional[str] = None,
        publish: bool = False,
        alias: Optional[str] = None,
        canonical_url: Optional[str] = None,
        meta_description: Optional[str] = None,
        meta_image: Optional[str] = None,
        lang: Optional[str] = None,
        tags: Optional[str] = None,
        make_discoverable: Optional[bool] = None,
    ) -> Optional[str]:
        """Create a new page.

        Args:
            title: Page title
            content: Page content (markdown)
            slug: URL slug (optional, will be auto-generated if not provided)
            publish: Whether to publish immediately (default: False)
            alias: URL alias (optional)
            canonical_url: Canonical URL (optional)
            meta_description: Meta description for SEO (optional)
            meta_image: Meta image URL for social sharing (optional)
            lang: Language code (optional)
            tags: Comma-separated tags (optional)
            make_discoverable: Whether to make discoverable (optional)

        Returns:
            Page ID if successful, None otherwise
        """
        new_page_url = urljoin(
            self.base_url, f"/{self.subdomain}/dashboard/posts/new/?is_page=True"
        )
        csrf_token = self._get_csrf_token()

        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = self._build_header_content(
            title=title,
            slug=slug,
            is_page=True,
            alias=alias or "",
            canonical_url=canonical_url or "",
            meta_description=meta_description or "",
            meta_image=meta_image or "",
            lang=lang or "",
            tags=tags or "",
            make_discoverable=make_discoverable,
        )

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        result = self._submit_form(new_page_url, data)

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
        alias: Optional[str] = None,
        canonical_url: Optional[str] = None,
        meta_description: Optional[str] = None,
        meta_image: Optional[str] = None,
        lang: Optional[str] = None,
        tags: Optional[str] = None,
        make_discoverable: Optional[bool] = None,
    ) -> bool:
        """Update an existing page.

        Args:
            page_id: The page ID
            title: New title (optional)
            slug: New slug (optional)
            content: New content (optional)
            published_date: New published date (optional)
            publish: Whether to publish the page (optional)
            alias: URL alias (optional)
            canonical_url: Canonical URL (optional)
            meta_description: Meta description for SEO (optional)
            meta_image: Meta image URL for social sharing (optional)
            lang: Language code (optional)
            tags: Comma-separated tags (optional)
            make_discoverable: Whether to make discoverable (optional)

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
            alias=alias,
            canonical_url=canonical_url,
            meta_description=meta_description,
            meta_image=meta_image,
            lang=lang,
            tags=tags,
            make_discoverable=make_discoverable,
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
        settings_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/")
        response_html = self._get_page_html(settings_url)

        settings = {}

        subdomain_match = re.search(r'name="subdomain"\s+value="([^"]+)"', response_html)
        if subdomain_match:
            settings['subdomain'] = subdomain_match.group(1)

        lang_match = re.search(r'name="lang"[^>]+value="([^"]+)"', response_html)
        if lang_match:
            settings['lang'] = lang_match.group(1)

        advanced_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/advanced/")
        response_html = self._get_page_html(advanced_url)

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
        current = await self.get_blog_settings()

        if subdomain is not None or lang is not None:
            settings_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/settings/")
            csrf_token = self._get_csrf_token()

            data = {
                "csrfmiddlewaretoken": csrf_token,
                "subdomain": subdomain if subdomain is not None else current['subdomain'],
                "lang": lang if lang is not None else current['lang'],
            }

            result = self._submit_form(settings_url, data)
            if result["status"] != 200:
                return False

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
            csrf_token = self._get_csrf_token()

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

            result = self._submit_form(advanced_url, data)
            if result["status"] != 200:
                return False

        return True

    # Home page content management

    async def get_home_page(self) -> dict:
        """Get home page content.

        Returns:
            Dictionary containing title, favicon, meta_image, meta_description, content
        """
        home_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/")
        response_html = self._get_page_html(home_url)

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
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content if content is not None else current['content'],
        }

        result = self._submit_form(home_url, data)
        return result["status"] == 200

    async def get_navigation(self) -> str:
        """Get navigation links.

        Returns:
            Navigation content as markdown-formatted string
        """
        nav_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/nav/")
        response_html = self._get_page_html(nav_url)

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
        nav_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/nav/")
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "nav": nav_content,
        }

        result = self._submit_form(nav_url, data)
        return result["status"] == 200

    async def get_styles(self) -> str:
        """Get custom CSS styles.

        Returns:
            Custom CSS content as string
        """
        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        response_html = self._get_page_html(styles_url)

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
        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "custom_styles": css_content,
            "codemirror_enabled": "on",
        }

        result = self._submit_form(styles_url, data)
        return result["status"] == 200

    async def apply_theme(self, theme_name: str) -> bool:
        """Apply a pre-built theme.

        WARNING: This will overwrite your current custom CSS!

        Args:
            theme_name: Theme name (e.g., 'default', 'writer', 'sakura', 'water')

        Returns:
            True if theme applied successfully
        """
        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "stylesheet": theme_name,
        }

        result = self._submit_form(styles_url, data)
        return result["status"] == 200

    async def list_themes(self) -> list[str]:
        """Get list of available themes.

        Returns:
            List of theme names
        """
        styles_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/styles/")
        response_html = self._get_page_html(styles_url)

        theme_matches = re.findall(
            r'<input type="hidden" name="stylesheet" value="([^"]+)">', response_html
        )

        themes = sorted(set(theme_matches))
        return themes

    async def close(self):
        """Close the session."""
        self._session.close()
