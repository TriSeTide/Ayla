import argparse
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from ayla_cli.community import register


class Recorder:
    def request(self, method, path, **options):
        return method, path, options


class CommunityContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = argparse.ArgumentParser()
        register(cls.parser.add_subparsers(required=True))

    def invoke(self, *arguments):
        ns = self.parser.parse_args(arguments)
        return ns.run(ns, Recorder())

    def test_account_privacy_and_avatar(self):
        self.assertEqual(
            self.invoke("profile", "edit", "--no-show-content", "--avatar-id", "m1"),
            (
                "PATCH",
                "/me/profile/",
                {"json": {"show_content": False, "avatar": "/api/v1/media/m1/content"}},
            ),
        )
        self.assertEqual(
            self.invoke("profile", "edit", "--clear-avatar")[2],
            {"json": {"avatar": ""}},
        )

    def test_social_page_and_group_roles(self):
        self.assertEqual(
            self.invoke(
                "group",
                "members",
                "12",
                "--query",
                "人",
                "--exclude-self",
                "--limit",
                "5",
                "--cursor",
                "a+/=",
            ),
            (
                "GET",
                "/chat/conversations/12/members/",
                {
                    "params": {
                        "q": "人",
                        "exclude_self": "1",
                        "pagination": "cursor",
                        "cursor": "a+/=",
                        "limit": 5,
                    }
                },
            ),
        )
        self.assertEqual(
            self.invoke("group", "role", "12", "u1", "admin"),
            (
                "PATCH",
                "/chat/conversations/12/members/u1/role/",
                {"json": {"role": "admin"}},
            ),
        )
        self.assertEqual(
            self.invoke("subgroup", "edit", "12", "5", "--no-muted")[2],
            {"json": {"muted": False}},
        )

    def test_post_scope_and_media_updates(self):
        self.assertEqual(
            self.invoke("post", "edit", "33", "--title", "title")[2],
            {"json": {"title": "title"}},
        )
        self.assertEqual(
            self.invoke("post", "edit", "33", "--media", "--allowed-groups")[2],
            {"json": {"images": [], "allowed_group_ids": []}},
        )
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "post.md"
            filename.write_text("正文\n保留换行", encoding="utf-8")
            self.assertEqual(
                self.invoke(
                    "post",
                    "create",
                    "--title",
                    "新帖",
                    "--body-file",
                    str(filename),
                    "--group",
                    "2",
                    "--visibility",
                    "friends",
                    "--allowed-groups",
                    "2",
                    "4",
                    "--media",
                    "m1",
                    "m2",
                ),
                (
                    "POST",
                    "/posts/",
                    {
                        "json": {
                            "title": "新帖",
                            "body": "正文\n保留换行",
                            "group": "2",
                            "visibility": "friends",
                            "images": ["m1", "m2"],
                            "allowed_group_ids": ["2", "4"],
                        }
                    },
                ),
            )
        self.assertEqual(
            self.invoke("post", "comment", "33", "--reply-to", "2", "--media", "m1")[2],
            {"json": {"reply_to": 2, "images": ["m1"]}},
        )

    def test_favorites_games_and_search(self):
        self.assertEqual(
            self.invoke("game", "join", "5")[:2], ("POST", "/boardgame/rooms/5:join/")
        )
        self.assertEqual(
            self.invoke("game", "members", "5", "--cursor", "C")[2],
            {"params": {"limit": 20, "pagination": "cursor", "cursor": "C"}},
        )
        self.assertEqual(
            self.invoke("favorite", "status", "message", "1", "2")[2],
            {"json": {"target_type": "message", "target_ids": ["1", "2"]}},
        )
        self.assertEqual(
            self.invoke("search", "夏", "--type", "voice", "--type", "post")[2],
            {
                "params": {
                    "q": "夏",
                    "types": "voice,post",
                    "pagination": "cursor",
                    "limit": 10,
                }
            },
        )

    def test_group_creation_keeps_the_source_group_visible(self):
        self.assertEqual(
            self.invoke(
                "game", "create", "room", "--group", "4", "--visibility", "friends"
            )[2],
            {
                "json": {
                    "name": "room",
                    "group": "4",
                    "allowed_group_ids": ["4"],
                    "visibility": "friends",
                }
            },
        )
        self.assertEqual(
            self.invoke(
                "post", "create", "--title", "t", "--body", "b", "--allowed-groups", "9"
            )[2]["json"]["visibility"],
            "group",
        )

    def test_invalid_requests_do_not_reach_backend(self):
        for args in (
            ("group", "edit", "2"),
            ("profile", "show", ".."),
            ("search", "name", "--cursor", "c"),
            ("post", "edit", "5"),
        ):
            with (
                self.subTest(args=args),
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit),
            ):
                self.invoke(*args)


if __name__ == "__main__":
    unittest.main()
