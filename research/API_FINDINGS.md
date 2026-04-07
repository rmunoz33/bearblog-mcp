# Bear Blog API Findings

## Authentication
Bear Blog uses Django session-based authentication with CSRF tokens.

### Login Flow
1. GET `/accounts/login/` to get initial CSRF token
2. POST `/accounts/login/` with:
   - `csrfmiddlewaretoken`
   - `login` (email)
   - `password`
3. Store session cookies (`sessionid`, `csrftoken`)

## Endpoints Discovered

### List Posts
- **URL**: `/{subdomain}/dashboard/posts/`
- **Method**: GET
- **Auth**: Session cookie required
- **Returns**: HTML with list of all posts including:
  - Post ID (in URL)
  - Title
  - Published date
  - Published status

### Get Post
- **URL**: `/{subdomain}/dashboard/posts/{post_id}/`
- **Method**: GET
- **Auth**: Session cookie required
- **Returns**: HTML form with:
  - `header_content` (contenteditable div with post attributes — see Header Content below)
  - `body_content` (markdown content in textarea)
  - `publish` status (hidden input)
  - `<details>` "Attributes" block (static reference/example, NOT actual post data)

### Update Post
- **URL**: `/{subdomain}/dashboard/posts/{post_id}/`
- **Method**: POST
- **Auth**: Session cookie + CSRF token required
- **Form Data**:
  - `csrfmiddlewaretoken`
  - `header_content` (multiline text with post attributes — see Header Content below)
  - `body_content` (markdown)
  - `publish` ("true" or "false")

### Create Post
- **URL**: `/{subdomain}/dashboard/posts/new/`
- **Method**: POST
- **Auth**: Session cookie + CSRF token required
- **Form Data**:
  - `csrfmiddlewaretoken`
  - `header_content` (post attributes — see Header Content below)
  - `body_content` (markdown)
  - `publish` ("true" or "false")
- **Returns**: Redirects to post edit page on success

### Delete Post
- **URL**: `/{subdomain}/dashboard/posts/{post_id}/delete/`
- **Method**: POST
- **Auth**: Session cookie + CSRF token required
- **Form Data**:
  - `csrfmiddlewaretoken`
- **Returns**: Redirects to posts list on success

### List Pages
- **URL**: `/{subdomain}/dashboard/pages/`
- **Method**: GET
- **Auth**: Session cookie required
- **Returns**: HTML with list of all pages (same format as posts)
- **Note**: Pages are stored as posts internally

### Create Page
- **URL**: `/{subdomain}/dashboard/posts/new/?is_page=True`
- **Method**: POST
- **Auth**: Session cookie + CSRF token required
- **Form Data**: Same as create post
- **Returns**: Redirects to page edit page on success

### Blog Settings
- **URL**: `/{subdomain}/dashboard/settings/`
- **Method**: GET/POST
- **Auth**: Session cookie + CSRF token required
- **Form Data** (POST):
  - `csrfmiddlewaretoken`
  - `subdomain` - Blog subdomain
  - `lang` - Language code (e.g., "en", "es", "fr")

### Advanced Settings
- **URL**: `/{subdomain}/dashboard/settings/advanced/`
- **Method**: GET/POST
- **Auth**: Session cookie + CSRF token required
- **Form Data** (POST):
  - `csrfmiddlewaretoken`
  - `analytics_active` - Checkbox ("on" if checked)
  - `date_format` - Custom date format string
  - `fathom_site_id` - Fathom Analytics site ID
  - `blog_path` - Path prefix for blog posts (default: "blog")
  - `rss_alias` - Custom RSS feed path
  - `meta_tag` - Custom meta tag to inject
  - `robots_txt` - robots.txt content (textarea)

### Email List Management (Premium Feature)
- **URL**: `/{subdomain}/dashboard/email-list/`
- **Availability**: Requires Bear Blog Pro subscription ($5/month or $49/year)
- **Note**: Free tier redirects to upgrade page
- **Features** (when available):
  - Email subscriber capture
  - Newsletter management
  - Subscriber list management

### Home Page Content
- **URL**: `/{subdomain}/dashboard/`
- **Method**: GET/POST
- **Auth**: Session cookie + CSRF token required
- **Form Data** (POST):
  - `csrfmiddlewaretoken`
  - `header_content` - Newline-separated key-value pairs:
    - `title`: Blog title (required)
    - `favicon`: Emoji or URL (optional)
    - `meta_description`: SEO meta description (optional)
    - `meta_image`: Social sharing image URL (optional)
  - `body_content` - Home page markdown content (textarea)
- **Notes**:
  - header_content is a contenteditable div, not a textarea
  - Bear Blog formats it with `<b>` tags on first line and `<br>` between lines
  - HTML entities are double-encoded in header fields
  - Body content has single-encoded entities

### Navigation Management
- **URL**: `/{subdomain}/dashboard/nav/`
- **Method**: GET/POST
- **Auth**: Session cookie + CSRF token required
- **Form Data** (POST):
  - `csrfmiddlewaretoken`
  - `nav` - Navigation content in markdown format
- **Format**: Markdown link syntax: `[Link Text](url)`
- **Examples**:
  - Internal links: `[Home](/) [Blog](/blog/) [About](/about/)`
  - External links: `[Twitter](https://twitter.com/username)`
  - Mixed: `[Home](/) [Blog](/blog/) [GitHub](https://github.com/username)`
- **Note**: HTML entities in navigation content are single-encoded

### Theme/Style Management
- **URL**: `/{subdomain}/dashboard/styles/`
- **Method**: GET/POST
- **Auth**: Session cookie + CSRF token required
- **Form Data** (POST - Update Custom CSS):
  - `csrfmiddlewaretoken`
  - `custom_styles` - Custom CSS content (textarea)
  - `codemirror_enabled` - Enable CodeMirror editor (checkbox, "on" if checked)
- **Form Data** (POST - Apply Theme):
  - `csrfmiddlewaretoken`
  - `stylesheet` - Theme name (e.g., "default", "writer", "sakura")
  - **WARNING**: Applying a theme overwrites custom CSS!
- **Available Themes**: 30 pre-built themes including:
  - default, plain-html, writer, bahunya, sakura, sakura-vader, water
  - archie, Bloc, retro, 8bit, bento, breeze, claritas, delightful
  - docs, grid, hilda, low-vision-reader, msdos, newspaper, os
  - spilt-tea, starter, terminal, tex, the-bold-type, thoughts
  - typewriter, vetro
- **Notes**:
  - Theme names extracted from hidden inputs with name="stylesheet"
  - Custom CSS preserved separately from applied theme
  - CodeMirror provides enhanced code editing experience
  - HTML entities in custom CSS are single-encoded

### Other Endpoints (Not yet explored)

**Potential Future Work:**

1. **Custom Domain Settings** (Premium)
   - **URL**: `/{subdomain}/dashboard/custom-domain/`
   - **Description**: Configure custom domain settings
   - **Requires**: Bear Blog Pro subscription
   - **Implementation Priority**: Low (premium feature)

4. **Header and Footer Directives** (Premium for JS)
   - **URL**: `/{subdomain}/dashboard/directives/`
   - **Description**: Add custom HTML/CSS/JavaScript to head and footer
   - **Requires**: Bear Blog Pro for JavaScript injection
   - **Implementation Priority**: Low (premium feature)

5. **Blog Export/Backup**
   - **URL**: Unknown (may not exist as dedicated endpoint)
   - **Description**: Export all blog data for backup or migration
   - **Implementation Priority**: Low

## Data Format

### Header Content
Plain text format with CRLF (`\r\n`) line endings. All fields except `title` and `link` are optional:
```
title: Post Title
link: post-slug
alias: 2012/01/02/cool-post.html
canonical_url: https://example.com/post
published_date: 2025-06-12 19:41
is_page: false
meta_description: A description for SEO and social sharing.
meta_image: https://example.com/image.jpeg
lang: en
tags: topic1, topic2, topic3
make_discoverable: true
```

**Read/write behavior:**
- Most attributes are readable from the `header_content` div (rendered with `<b>key:</b> value` format)
- `is_page` and `make_discoverable` are **write-only** — Bear Blog accepts them when saving but does not render them back in the header HTML
- `tags` are sorted alphabetically by Bear Blog regardless of input order
- The `<details>` "Attributes" block on the edit page is a static reference/example showing sample values (e.g., "I like Bears"), NOT the actual post data

### Body Content
Markdown format with support for:
- Standard markdown
- HTML tags (audio, video, etc.)
- Images

## MCP Server Implementation Status

### ✅ Implemented Tools

**Post Management:**
1. `bear_list_posts` - List all posts
2. `bear_get_post` - Get a specific post by ID
3. `bear_create_post` - Create a new post
4. `bear_update_post` - Update an existing post
5. `bear_delete_post` - Delete a post
6. `bear_publish_post` - Publish/unpublish a post

**Page Management:**
1. `bear_list_pages` - List all pages
2. `bear_get_page` - Get a specific page by ID
3. `bear_create_page` - Create a new page
4. `bear_update_page` - Update an existing page
5. `bear_delete_page` - Delete a page
6. `bear_publish_page` - Publish/unpublish a page

**Blog Settings:**
1. `bear_get_blog_settings` - Get current blog settings
2. `bear_update_blog_settings` - Update blog settings

**Home Page Content:**
1. `bear_get_home_page` - Get blog title, favicon, meta image, and home page content
2. `bear_update_home_page` - Update blog title, favicon, meta image, and home page content

**Navigation Management:**
1. `bear_get_navigation` - Get navigation menu links
2. `bear_update_navigation` - Update navigation menu links

**Theme and Style Management:**
1. `bear_list_themes` - List all available pre-built themes
2. `bear_get_styles` - Get current custom CSS
3. `bear_update_styles` - Update custom CSS
4. `bear_apply_theme` - Apply a pre-built theme (overwrites custom CSS)

### ✅ Implemented Resources
1. `bear://posts` - List of all posts
2. `bear://post/{id}` - Specific post content
3. `bear://pages` - List of all pages
4. `bear://page/{id}` - Specific page content

### Implementation Notes

**Authentication:**
- Session-based authentication with CSRF tokens
- Credentials loaded from `.env` file
- Session maintained across requests
- Important: Use double quotes in `.env` for passwords with special characters

**HTML Parsing:**
- Bear Blog doesn't provide a JSON API
- All data extracted from HTML responses using regex
- Titles extracted from link text (first line only for multiline content)
- Dates extracted from `<time datetime="">` elements
- Published status determined by absence of "(not published)" text
- HTML entities in post/page content are single-encoded, requiring single `html.unescape()`
- HTML entities in home page header fields are double-encoded, requiring double `html.unescape()`

**Line Endings for Metadata:**
- **CRITICAL**: Bear Blog's contenteditable divs require CRLF (`\r\n`) line endings
- Using LF only (`\n`) causes metadata fields to run together on one line
- Applies to: post header_content, page header_content, home page header_content
- When writing: Use `\r\n` to separate fields (e.g., `f"title: {title}\r\nlink: {slug}"`)
- Bear Blog converts `\r\n` to `<br>` tags in the HTML

**Post/Page Attributes:**
- All attributes are set via the `header_content` field as `key: value` lines
- Readable attributes (round-trip): title, link, alias, canonical_url, published_date, meta_description, meta_image, lang, tags
- Write-only attributes: `is_page`, `make_discoverable` — Bear Blog accepts them but does not render them back in the header HTML
- Tags are sorted alphabetically by Bear Blog regardless of input order
- The `_build_header_content()` helper constructs the header string, only including non-empty/non-None attributes
- When updating, current values are read first and preserved for readable attributes; write-only attributes are only included when explicitly provided

**Pages vs Posts:**
- Pages use the same backend endpoints as posts
- Pages listed at `/{subdomain}/dashboard/pages/`
- Pages created with `?is_page=True` parameter
- All CRUD operations identical to posts
- Both use contenteditable div with CRLF line endings for metadata

**Home Page Content:**
- Home page uses editable div for header content (not textarea)
- Header content format: CRLF-separated key-value pairs (title, favicon, meta_description, meta_image)
- Bear Blog converts `\r\n` to `<br>` tags and wraps first line's key in `<b>` tags
- Only the title field gets `<b>` tags on first load, other fields are plain text
- HTML entities are double-encoded in title/favicon/meta fields in the HTML response
- Must use double unescape for header fields: `html.unescape(html.unescape(text))`
- Body content is regular textarea with markdown and needs single unescape
- When reading: Parse both `<b>key:</b> value` and plain `key: value` formats
- When writing: Send plain text with `\r\n` line endings, Bear Blog handles formatting
