"""Bear Blog API client for session-based authentication and requests."""

import os
import re
from typing import Optional
from urllib.parse import urljoin

import requests
from dotenv import load_dotenv

load_dotenv(override=True)


class BearBlogClient:
    """Client for interacting with Bear Blog's web interface."""

    def __init__(
        self,
        email: Optional[str] = None,
        password: Optional[str] = None,
        subdomain: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        """Initialize the Bear Blog client.

        Args:
            email: Bear Blog account email (defaults to BEAR_BLOG_EMAIL env var)
            password: Bear Blog account password (defaults to BEAR_BLOG_PASSWORD env var)
            subdomain: Blog subdomain (defaults to BEAR_BLOG_SUBDOMAIN env var)
            base_url: Base URL for Bear Blog (defaults to BEAR_BLOG_BASE_URL env var)
        """
        self.email = email or os.getenv("BEAR_BLOG_EMAIL")
        self.password = password or os.getenv("BEAR_BLOG_PASSWORD")
        self.subdomain = subdomain or os.getenv("BEAR_BLOG_SUBDOMAIN")
        self.base_url = base_url or os.getenv("BEAR_BLOG_BASE_URL", "https://bearblog.dev")

        if not all([self.email, self.password, self.subdomain]):
            raise ValueError(
                "Email, password, and subdomain must be provided or set in environment variables"
            )

        self.session = requests.Session()
        self._authenticated = False

    def _get_csrf_token(self) -> str:
        """Extract CSRF token from session cookies."""
        return self.session.cookies.get("csrftoken", "")

    def authenticate(self) -> bool:
        """Authenticate with Bear Blog and establish session.

        Returns:
            True if authentication successful, False otherwise
        """
        # Get login page to initialize CSRF token
        login_url = urljoin(self.base_url, "/accounts/login/")
        self.session.get(login_url)

        # Attempt login
        csrf_token = self._get_csrf_token()
        login_data = {
            "csrfmiddlewaretoken": csrf_token,
            "login": self.email,
            "password": self.password,
        }

        response = self.session.post(
            login_url,
            data=login_data,
            headers={"Referer": login_url},
            allow_redirects=True,
        )

        # Check if login was successful by looking for actual error messages
        # Note: "errorlist" appears in CSS, so we need to check for actual error elements
        has_error = '<ul class="errorlist">' in response.text
        self._authenticated = not has_error and response.status_code == 200
        return self._authenticated

    def _ensure_authenticated(self):
        """Ensure the client is authenticated, authenticate if not."""
        if not self._authenticated:
            if not self.authenticate():
                raise RuntimeError("Failed to authenticate with Bear Blog")

    def list_posts(self) -> list[dict]:
        """List all blog posts.

        Returns:
            List of post dictionaries with id, title, date, and published status
        """
        self._ensure_authenticated()

        posts_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/")
        response = self.session.get(posts_url)
        response.raise_for_status()

        # Parse post list from HTML
        posts = []
        # Extract posts using regex that handles multiline content
        # Pattern: link tag followed by title (possibly on next line)
        post_pattern = r'<a href="/[^/]+/dashboard/posts/([^/]+)/">\s*([^<]+)</a>'
        date_pattern = r'<time datetime="([^"]+)">'
        unpublished_pattern = r'<small>\(not published\)</small>'

        # Find all matches with re.DOTALL to handle newlines
        post_matches = list(re.finditer(post_pattern, response.text, re.DOTALL))
        date_matches = list(re.finditer(date_pattern, response.text))

        # Build posts list
        for i, post_match in enumerate(post_matches):
            post_id = post_match.group(1)
            # Extract title (first line only, in case there's extra content)
            title_raw = post_match.group(2).strip()
            title = title_raw.split('\n')[0].strip()

            # Skip navigation links (like "Posts", "new")
            if not post_id or post_id in ['new', '']:
                continue

            # Find the nearest date before this post
            post_start = post_match.start()
            date = None
            for date_match in reversed(date_matches):
                if date_match.start() < post_start:
                    date = date_match.group(1)
                    break

            # Check if post is published
            # Look for "(not published)" after the post link
            next_200_chars = response.text[post_match.end():post_match.end() + 200]
            published = unpublished_pattern not in next_200_chars

            posts.append({
                "id": post_id,
                "title": title,
                "date": date or "",
                "published": published
            })

        return posts

    def get_post(self, post_id: str) -> dict:
        """Get a specific post by ID.

        Args:
            post_id: The post ID

        Returns:
            Dictionary with title, slug, published_date, content, and published status
        """
        self._ensure_authenticated()

        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        response = self.session.get(post_url)
        response.raise_for_status()

        html = response.text

        # Extract header content (title, slug, published_date)
        header_match = re.search(
            r'<div[^>]*id="header_content"[^>]*>(.*?)</div>', html, re.DOTALL
        )
        if not header_match:
            raise ValueError("Could not find header content in post")

        header_html = header_match.group(1)

        # Parse header fields
        title_match = re.search(r"<b>title:</b>\s*([^<\n]+)", header_html)
        slug_match = re.search(r"<b>link:</b>\s*([^<\n]+)", header_html)
        date_match = re.search(r'<span id="published-date">([^<]+)</span>', header_html)

        # Extract body content
        body_match = re.search(
            r'<textarea[^>]*name="body_content"[^>]*>(.*?)</textarea>', html, re.DOTALL
        )
        if not body_match:
            raise ValueError("Could not find body content in post")

        # Extract publish status
        publish_match = re.search(r'name="publish"[^>]*value="([^"]+)"', html)

        return {
            "id": post_id,
            "title": title_match.group(1).strip() if title_match else "",
            "slug": slug_match.group(1).strip() if slug_match else "",
            "published_date": date_match.group(1).strip() if date_match else "",
            "content": body_match.group(1).strip(),
            "published": publish_match.group(1) == "true" if publish_match else False,
        }

    def update_post(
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
        self._ensure_authenticated()

        # Get current post data
        current = self.get_post(post_id)

        # Use provided values or fall back to current
        title = title if title is not None else current["title"]
        slug = slug if slug is not None else current["slug"]
        content = content if content is not None else current["content"]
        published_date = (
            published_date if published_date is not None else current["published_date"]
        )
        publish = publish if publish is not None else current["published"]

        # Build header content
        header_content = f"title: {title}\nlink: {slug}\npublished_date: {published_date}"

        # Submit update
        post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/")
        csrf_token = self._get_csrf_token()

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        response = self.session.post(
            post_url,
            data=data,
            headers={"Referer": post_url},
        )

        return response.status_code == 200

    def create_post(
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
        self._ensure_authenticated()

        new_post_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/new/")
        csrf_token = self._get_csrf_token()

        # If no slug provided, generate from title
        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = f"title: {title}\nlink: {slug}"

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        response = self.session.post(
            new_post_url,
            data=data,
            headers={"Referer": new_post_url},
            allow_redirects=False,
        )

        # Extract post ID from redirect location
        if response.status_code in (301, 302):
            location = response.headers.get("Location", "")
            match = re.search(r"/posts/([^/]+)/", location)
            if match:
                return match.group(1)

        return None

    def delete_post(self, post_id: str) -> bool:
        """Delete a post.

        Args:
            post_id: The post ID

        Returns:
            True if deletion successful
        """
        self._ensure_authenticated()

        delete_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/{post_id}/delete/")
        csrf_token = self._get_csrf_token()

        # POST to delete endpoint
        response = self.session.post(
            delete_url,
            data={"csrfmiddlewaretoken": csrf_token},
            headers={"Referer": delete_url},
            allow_redirects=False,
        )

        # Successful deletion should redirect
        return response.status_code in (301, 302, 303)

    # Page management methods
    # Pages use the same endpoints as posts but accessed via /dashboard/pages/

    def list_pages(self) -> list[dict]:
        """List all pages.

        Returns:
            List of page dictionaries with id, title, date, and published status
        """
        self._ensure_authenticated()

        pages_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/pages/")
        response = self.session.get(pages_url)
        response.raise_for_status()

        # Use same parsing logic as posts
        pages = []
        post_pattern = r'<a href="/[^/]+/dashboard/posts/([^/]+)/">\s*([^<]+)</a>'
        date_pattern = r'<time datetime="([^"]+)">'
        unpublished_pattern = r'<small>\(not published\)</small>'

        post_matches = list(re.finditer(post_pattern, response.text, re.DOTALL))
        date_matches = list(re.finditer(date_pattern, response.text))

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

            next_200_chars = response.text[post_match.end():post_match.end() + 200]
            published = unpublished_pattern not in next_200_chars

            pages.append({
                "id": post_id,
                "title": title,
                "date": date or "",
                "published": published
            })

        return pages

    def get_page(self, page_id: str) -> dict:
        """Get a specific page by ID.

        Args:
            page_id: The page ID

        Returns:
            Dictionary with title, slug, published_date, content, and published status
        """
        # Pages use the same endpoint structure as posts
        return self.get_post(page_id)

    def create_page(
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
        self._ensure_authenticated()

        # Pages are created via the posts endpoint with is_page=True
        new_page_url = urljoin(self.base_url, f"/{self.subdomain}/dashboard/posts/new/?is_page=True")
        csrf_token = self._get_csrf_token()

        if not slug:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

        header_content = f"title: {title}\nlink: {slug}"

        data = {
            "csrfmiddlewaretoken": csrf_token,
            "header_content": header_content,
            "body_content": content,
            "publish": "true" if publish else "false",
        }

        response = self.session.post(
            new_page_url,
            data=data,
            headers={"Referer": new_page_url},
            allow_redirects=False,
        )

        if response.status_code in (301, 302):
            location = response.headers.get("Location", "")
            match = re.search(r"/posts/([^/]+)/", location)
            if match:
                return match.group(1)

        return None

    def update_page(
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
        # Pages use the same update endpoint as posts
        return self.update_post(
            post_id=page_id,
            title=title,
            slug=slug,
            content=content,
            published_date=published_date,
            publish=publish,
        )

    def delete_page(self, page_id: str) -> bool:
        """Delete a page.

        Args:
            page_id: The page ID

        Returns:
            True if deletion successful
        """
        # Pages use the same delete endpoint as posts
        return self.delete_post(page_id)
