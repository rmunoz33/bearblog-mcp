#!/bin/bash

# Load environment variables
source .env

# Create a cookies file
COOKIES_FILE="bear_cookies.txt"

# URL encode the password
PASSWORD_ENCODED=$(printf %s "$BEAR_BLOG_PASSWORD" | jq -sRr @uri)

echo "=== Step 1: Getting login page to obtain CSRF token ==="
curl -s -c "$COOKIES_FILE" \
  "https://bearblog.dev/accounts/login/" \
  -o /dev/null

# Extract CSRF token from cookies
CSRF_TOKEN=$(grep csrftoken "$COOKIES_FILE" | awk '{print $7}')
echo "CSRF Token: $CSRF_TOKEN"

echo ""
echo "=== Step 2: Logging in ==="
curl -s -b "$COOKIES_FILE" -c "$COOKIES_FILE" \
  -X POST "https://bearblog.dev/accounts/login/" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -H "Referer: https://bearblog.dev/accounts/login/" \
  --data-urlencode "csrfmiddlewaretoken=$CSRF_TOKEN" \
  --data-urlencode "login=$BEAR_BLOG_EMAIL" \
  --data-urlencode "password=$BEAR_BLOG_PASSWORD" \
  -L -o login_response.html

# Check if login was successful
if grep -q "errorlist" login_response.html; then
  echo "❌ Login failed! Check credentials."
  grep "errorlist" login_response.html | sed 's/<[^>]*>//g'
  exit 1
else
  echo "✓ Login successful!"
fi

echo ""
echo "=== Step 3: Accessing dashboard ==="
CSRF_TOKEN=$(grep csrftoken "$COOKIES_FILE" | awk '{print $7}')
curl -s -b "$COOKIES_FILE" \
  "https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/" \
  -H "Referer: https://bearblog.dev/" \
  -o dashboard.html

echo "Dashboard saved to dashboard.html"

echo ""
echo "=== Step 4: Getting posts list ==="
curl -s -b "$COOKIES_FILE" \
  "https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/posts/" \
  -H "Referer: https://bearblog.dev/$BEAR_BLOG_SUBDOMAIN/dashboard/" \
  -o posts.html

echo "Posts list saved to posts.html"

# Check if we got actual content
if [ -s posts.html ]; then
  echo "✓ Successfully retrieved posts!"
  echo ""
  echo "First few lines of posts.html:"
  head -20 posts.html
else
  echo "❌ Posts page is empty"
fi
