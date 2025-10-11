"""Bear Blog API client for session-based authentication and requests."""

import os
import re
from typing import Optional
from urllib.parse import urljoin

import requests
from dotenv import load_dotenv

load_dotenv()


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
        )

        # Check if login was successful (no error messages in response)
        self._authenticated = "errorlist" not in response.text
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
        # Extract posts using regex (simple parsing)
        post_pattern = r'<a href="/[^/]+/dashboard/posts/([^/]+)/">\s*([^<]+)\s*</a>'
        date_pattern = r'<time datetime="([^"]+)">'
        unpublished_pattern = r'<small>\(not published\)</small>'

        lines = response.text.split("\n")
        current_post = {}

        for i, line in enumerate(lines):
            date_match = re.search(date_pattern, line)
            if date_match:
                current_post = {"date": date_match.group(1), "published": True}

            post_match = re.search(post_pattern, line)
            if post_match and current_post:
                current_post["id"] = post_match.group(1)
                current_post["title"] = post_match.group(2).strip()

                # Check if next few lines contain "(not published)"
                next_lines = "\n".join(lines[i : i + 5])
                if re.search(unpublished_pattern, next_lines):
                    current_post["published"] = False

                posts.append(current_post.copy())
                current_post = {}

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
