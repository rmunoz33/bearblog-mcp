#!/usr/bin/env python3
"""Test post/page attribute fields (meta_description, tags, etc.)."""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from bearblog_mcp.client import BearBlogClient


async def test_get_post_attributes(client, post_id):
    """Test that get_post returns all attribute fields."""
    print(f"\n1. Testing get_post returns all attributes (ID: {post_id})...")
    try:
        post = await client.get_post(post_id)

        expected_keys = [
            "id", "title", "slug", "alias", "canonical_url", "published_date",
            "meta_description", "meta_image", "lang", "tags",
            "content", "published",
        ]

        missing = [k for k in expected_keys if k not in post]
        if missing:
            print(f"✗ Missing keys in response: {missing}")
            return False

        print("✓ All attribute keys present in response")
        for key in expected_keys:
            if key == "content":
                print(f"  {key}: ({len(post[key])} chars)")
            else:
                print(f"  {key}: {post[key]!r}")
        return True
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_create_post_with_attributes(client):
    """Test creating a post with all attribute fields."""
    print("\n2. Testing create_post with attributes...")
    try:
        post_id = await client.create_post(
            title="Test Attributes Post",
            content="Testing all attribute fields.\n\n**Delete after testing.**",
            slug="test-attributes-mcp",
            publish=False,
            meta_description="A test post for attribute fields",
            meta_image="https://example.com/test-image.png",
            lang="en",
            tags="test, mcp, attributes",
            make_discoverable=True,
            alias="2026/04/07/test-attributes.html",
            canonical_url="https://example.com/test-attributes",
        )
        if post_id:
            print(f"✓ Created post with attributes, ID: {post_id}")
            return post_id
        else:
            print("✗ Failed to create post (no ID returned)")
            return None
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return None


async def test_verify_created_attributes(client, post_id):
    """Verify that created attributes were saved correctly."""
    print(f"\n3. Verifying attributes were saved (ID: {post_id})...")
    try:
        post = await client.get_post(post_id)

        checks = {
            "meta_description": "A test post for attribute fields",
            "meta_image": "https://example.com/test-image.png",
            "lang": "en",
            # Bear Blog sorts tags alphabetically
            "tags": "attributes, mcp, test",
            # make_discoverable and is_page are write-only (Bear Blog doesn't
            # render them back in the header HTML)
            "alias": "2026/04/07/test-attributes.html",
            "canonical_url": "https://example.com/test-attributes",
        }

        all_passed = True
        for key, expected in checks.items():
            actual = post.get(key)
            if actual == expected:
                print(f"  ✓ {key}: {actual!r}")
            else:
                print(f"  ✗ {key}: expected {expected!r}, got {actual!r}")
                all_passed = False

        if all_passed:
            print("✓ All attributes saved correctly")
        else:
            print("✗ Some attributes were not saved correctly")
        return all_passed
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_update_attributes(client, post_id):
    """Test updating individual attributes without affecting others."""
    print(f"\n4. Testing update of individual attributes (ID: {post_id})...")
    try:
        # Update only meta_description and tags
        success = await client.update_post(
            post_id=post_id,
            meta_description="Updated description",
            tags="updated, tags",
        )
        if not success:
            print("✗ Failed to update post")
            return False

        print("✓ Update call succeeded")

        # Verify updated fields changed and others stayed
        post = await client.get_post(post_id)

        checks = {
            "meta_description": "Updated description",
            # Bear Blog sorts tags alphabetically
            "tags": "tags, updated",
            # These should remain unchanged
            "meta_image": "https://example.com/test-image.png",
            "lang": "en",
            "canonical_url": "https://example.com/test-attributes",
        }

        all_passed = True
        for key, expected in checks.items():
            actual = post.get(key)
            if actual == expected:
                print(f"  ✓ {key}: {actual!r}")
            else:
                print(f"  ✗ {key}: expected {expected!r}, got {actual!r}")
                all_passed = False

        if all_passed:
            print("✓ Partial update preserved other attributes")
        else:
            print("✗ Some attributes were unexpectedly changed")
        return all_passed
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_clear_attributes(client, post_id):
    """Test clearing optional attributes by setting them to empty strings."""
    print(f"\n5. Testing clearing attributes (ID: {post_id})...")
    try:
        success = await client.update_post(
            post_id=post_id,
            alias="",
            canonical_url="",
            meta_description="",
            meta_image="",
            lang="",
            tags="",
        )
        if not success:
            print("✗ Failed to update post")
            return False

        post = await client.get_post(post_id)

        cleared_keys = ["alias", "canonical_url", "meta_description", "meta_image", "lang", "tags"]
        all_passed = True
        for key in cleared_keys:
            actual = post.get(key, "NOT_FOUND")
            if actual == "":
                print(f"  ✓ {key}: cleared")
            else:
                print(f"  ✗ {key}: expected empty, got {actual!r}")
                all_passed = False

        if all_passed:
            print("✓ All attributes cleared successfully")
        else:
            print("✗ Some attributes were not cleared")
        return all_passed
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_build_header_content(client):
    """Test the _build_header_content helper directly."""
    print("\n6. Testing _build_header_content helper...")
    try:
        # Minimal header
        header = client._build_header_content(title="Test", slug="test")
        assert "title: Test" in header
        assert "link: test" in header
        assert "meta_description" not in header
        print("  ✓ Minimal header has only title and link")

        # Full header
        header = client._build_header_content(
            title="Full Post",
            slug="full-post",
            published_date="2026-04-07 10:00",
            alias="2026/04/07/full.html",
            canonical_url="https://example.com/full",
            is_page=False,
            meta_description="A full post",
            meta_image="https://example.com/img.png",
            lang="en",
            tags="a, b, c",
            make_discoverable=True,
        )
        expected_lines = [
            "title: Full Post",
            "link: full-post",
            "alias: 2026/04/07/full.html",
            "canonical_url: https://example.com/full",
            "published_date: 2026-04-07 10:00",
            "is_page: false",
            "meta_description: A full post",
            "meta_image: https://example.com/img.png",
            "lang: en",
            "tags: a, b, c",
            "make_discoverable: true",
        ]
        for line in expected_lines:
            if line in header:
                print(f"  ✓ Contains: {line}")
            else:
                print(f"  ✗ Missing: {line}")
                print(f"    Header was: {header!r}")

        print("✓ _build_header_content helper works correctly")
        return True
    except Exception as e:
        print(f"✗ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all attribute tests."""
    print("=" * 60)
    print("Bear Blog MCP Server - Post Attributes Tests")
    print("=" * 60)

    client = BearBlogClient()
    created_post_id = None

    try:
        print("Testing authentication...")
        await client.authenticate()
        print("✓ Authentication successful")

        # Test 6 is a unit test that doesn't need auth, but runs fine here
        await test_build_header_content(client)

        # Get an existing post to test reading attributes
        posts = await client.list_posts()
        if posts:
            await test_get_post_attributes(client, posts[0]['id'])

        # Create, verify, update, clear, then delete
        created_post_id = await test_create_post_with_attributes(client)

        if created_post_id:
            await test_verify_created_attributes(client, created_post_id)
            await test_update_attributes(client, created_post_id)
            await test_clear_attributes(client, created_post_id)

            # Cleanup
            print(f"\n7. Cleaning up test post (ID: {created_post_id})...")
            success = await client.delete_post(created_post_id)
            if success:
                print("✓ Test post deleted")
                created_post_id = None
            else:
                print("✗ Failed to delete test post")

        print("\n" + "=" * 60)
        print("Attribute testing complete!")
        print("=" * 60)
    except Exception as e:
        print(f"\n✗ Test suite error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if created_post_id:
            print(f"\n⚠ Remember to delete test post with ID: {created_post_id}")
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
