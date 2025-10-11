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
  - `header_content` (contains title, slug, published_date)
  - `body_content` (markdown content)
  - `publish` status

### Update Post
- **URL**: `/{subdomain}/dashboard/posts/{post_id}/`
- **Method**: POST
- **Auth**: Session cookie + CSRF token required
- **Form Data**:
  - `csrfmiddlewaretoken`
  - `header_content` (multiline text with title, link, published_date)
  - `body_content` (markdown)
  - `publish` ("true" or "false")

### Other Endpoints (Not tested yet)
- `/{subdomain}/dashboard/posts/new/` - Create new post
- `/{subdomain}/dashboard/posts/{post_id}/delete/` - Delete post
- `/{subdomain}/dashboard/pages/` - Manage pages
- `/{subdomain}/dashboard/` - Home page content
- `/{subdomain}/dashboard/settings/` - Blog settings

## Data Format

### Header Content
Plain text format:
```
title: Post Title
link: post-slug
published_date: 2025-06-12 19:41
```

### Body Content
Markdown format with support for:
- Standard markdown
- HTML tags (audio, video, etc.)
- Images

## MCP Server Design

### Tools to Implement
1. `bear_list_posts` - List all posts
2. `bear_get_post` - Get a specific post by ID
3. `bear_update_post` - Update an existing post
4. `bear_create_post` - Create a new post
5. `bear_delete_post` - Delete a post
6. `bear_publish_post` - Publish/unpublish a post

### Resources to Implement
1. `bear://posts` - List of all posts
2. `bear://post/{id}` - Specific post content

### State Management
- Maintain authenticated session
- Auto-refresh CSRF tokens
- Handle session expiry
