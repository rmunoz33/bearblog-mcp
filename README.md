# Bear Blog MCP Server

A Model Context Protocol (MCP) server for interacting with [Bear Blog](https://bearblog.dev) programmatically. This allows AI assistants like Claude to manage your Bear Blog posts directly.

## Features

- **List Posts**: Get all your blog posts with metadata
- **Read Posts**: Retrieve full post content including title, slug, and markdown body
- **Update Posts**: Edit existing posts
- **Create Posts**: Write new blog posts
- **Publish/Unpublish**: Toggle post publication status

## Installation

```bash
# Using uv (recommended)
uv pip install -e .

# Or using pip
pip install -e .
```

## Configuration

Create a `.env` file in the project root:

```bash
BEAR_BLOG_EMAIL=your_email@example.com
BEAR_BLOG_PASSWORD='your_password'
BEAR_BLOG_SUBDOMAIN=your_subdomain
BEAR_BLOG_BASE_URL=https://bearblog.dev
```

**Note**: Use single quotes around the password if it contains special characters like `$`.

## Usage

### With Claude Code

Add to your Claude Code MCP settings:

```json
{
  "mcpServers": {
    "bearblog": {
      "command": "uv",
      "args": ["run", "fastmcp", "run", "/path/to/thinking-bear/src/bearblog_mcp/server.py"]
    }
  }
}
```

### Standalone

```bash
fastmcp run src/bearblog_mcp/server.py
```

## Available Tools

- `bear_list_posts` - List all blog posts
- `bear_get_post` - Get a specific post by ID
- `bear_update_post` - Update an existing post
- `bear_create_post` - Create a new post
- `bear_publish_post` - Toggle publish status

## Development

See `research/` directory for API exploration and testing scripts.

## License

MIT

## Credits

Built with [FastMCP](https://github.com/jlowin/fastmcp) - The fast, Pythonic way to build MCP servers.
