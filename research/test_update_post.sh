#!/bin/bash

# Load environment variables
source .env

COOKIES_FILE="bear_cookies.txt"
POST_ID="CqRMIMTTakXsNWQBUksh"

echo "=== Testing POST update to: $POST_ID ==="

# Extract CSRF token from cookies
CSRF_TOKEN=$(grep csrftoken "$COOKIES_FILE" | awk '{print $7}')

# Test updating the post (adding a comment to the body)
curl -s -b "$COOKIES_FILE" -c "$COOKIES_FILE" \
  -X POST "https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/posts/$POST_ID/" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -H "Referer: https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/posts/$POST_ID/" \
  --data-urlencode "csrfmiddlewaretoken=$CSRF_TOKEN" \
  --data-urlencode "header_content=title: On Scapegoating: How Christians Crucify Christ
link: on-scapegoating-how-christians-crucify-christ
published_date: 2025-06-12 19:41" \
  --data-urlencode "body_content=Where to begin?

<audio controls>
  <source src=\"https://archive.org/download/testmp3testfile/mpthreetest.mp3\" type=\"audio/mpeg\">
  Your browser does not support the audio element.
</audio>

<!-- Updated via API test -->" \
  --data-urlencode "publish=false" \
  -L -o update_response.html

if grep -q "On Scapegoating" update_response.html; then
  echo "✓ Post update appears successful!"

  # Check if our comment was added
  if grep -q "Updated via API test" update_response.html; then
    echo "✓ Successfully added our test comment!"
  else
    echo "⚠ Test comment might not have been added"
  fi
else
  echo "❌ Post update may have failed"
  head -50 update_response.html
fi
