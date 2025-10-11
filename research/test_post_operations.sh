#!/bin/bash

# Load environment variables
source .env

COOKIES_FILE="bear_cookies.txt"

# Test getting a specific post
POST_ID="CqRMIMTTakXsNWQBUksh"  # "On Scapegoating: How Christians Crucify Christ"

echo "=== Getting post: $POST_ID ==="
curl -s -b "$COOKIES_FILE" \
  "https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/posts/$POST_ID/" \
  -H "Referer: https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/posts/" \
  -o post_detail.html

if [ -s post_detail.html ]; then
  echo "✓ Successfully retrieved post!"
  echo ""
  # Extract title from the post
  grep -o '<title>[^<]*' post_detail.html | sed 's/<title>//' || echo "Could not extract title"
  echo ""

  # Look for the form fields (title, content, etc.)
  echo "Looking for form fields..."
  grep -E '(name="title"|name="content"|name="publish"|name="slug")' post_detail.html | head -10
else
  echo "❌ Failed to retrieve post"
fi
