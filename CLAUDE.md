# Claude Code Guidelines

This project was developed with assistance from Claude Code. This document provides guidelines for how Claude should interact with this codebase.

## Git Commit Guidelines

**IMPORTANT**: Do NOT include Claude Code credits in git commits or pull requests.

### ❌ Do Not Include:
- "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
- "Co-Authored-By: Claude <noreply@anthropic.com>"
- Any other Claude/AI attribution in commit messages
- AI-generated disclaimers in PR descriptions

### ✅ Do Include:
- Clear, descriptive commit messages focused on the "why" not the "what"
- Follow conventional commit format when appropriate (feat:, fix:, docs:, etc.)
- Keep commits concise (1-2 sentences)
- Reference issue numbers when relevant

### Example Good Commit:
```
feat: add support for draft post creation

Allows users to create posts without immediately publishing them,
making it easier to work on content iteratively.
```

## Code Style

- Follow PEP 8 for Python code
- Use type hints for function parameters and return values
- Keep functions focused and single-purpose
- Add docstrings to all public functions and classes
- Use descriptive variable names

## Documentation

- Keep README.md up to date with new features
- Document breaking changes clearly
- Include usage examples for new tools/features
- Update API_FINDINGS.md when discovering new endpoints

## Testing

- Test changes locally before committing
- Verify MCP server starts without errors
- Test cookie-based authentication after changes to client.py (requires BEAR_BLOG_SESSION_ID and BEAR_BLOG_CSRF_TOKEN)
- Validate HTML parsing logic with actual Bear Blog responses

## Pull Requests

- Keep PRs focused on a single feature or fix
- Write clear PR descriptions explaining the change
- Link to related issues
- Do NOT include AI/Claude attribution

---

*Note: This file itself should not be included in git commits unless specifically requested by the maintainer.*
