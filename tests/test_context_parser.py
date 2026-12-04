#!/usr/bin/env python3
"""Unit tests for context_parser.py using synthetic Antigravity SQLite databases."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sidecars" / "context-monitor"))
import context_parser as cp  # noqa: E402


# --- Minimal protobuf encoders for building test fixtures --------------------


def pb_varint(fn: int, val: int) -> bytes:
    if val < 0:
        val += 1 << 64
    return cp.encode_varint((fn << 3) | 0) + cp.encode_varint(val)


def pb_bytes(fn: int, data: bytes) -> bytes:
    return cp.encode_varint((fn << 3) | 2) + cp.encode_varint(len(data)) + data


def pb_str(fn: int, text: str) -> bytes:
    return pb_bytes(fn, text.encode("utf-8"))


def make_db(path: Path, steps: list[tuple[int, int, int, bytes, bytes]], gens: list[tuple[int, bytes]]) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE steps (idx INTEGER PRIMARY KEY, step_type INTEGER, status INTEGER, metadata BLOB, step_payload BLOB)"
        )
        conn.execute("CREATE TABLE gen_metadata (idx INTEGER PRIMARY KEY, data BLOB)")
        conn.executemany("INSERT INTO steps VALUES (?, ?, ?, ?, ?)", steps)
        conn.executemany("INSERT INTO gen_metadata VALUES (?, ?)", gens)
        conn.commit()
    finally:
        conn.close()


def make_token_group(gtype: int, tokens: int, children: list[tuple[str, int]] | None = None) -> bytes:
    buf = pb_varint(2, gtype) + pb_varint(4, tokens)
    for name, tok in children or []:
        buf += pb_bytes(5, pb_str(1, name) + pb_varint(3, tok))
    return buf


def make_gen_metadata(
    model_slug: str,
    groups: list[bytes],
    request_budget: int = 256_000,
    active_checkpoint: int = -1,
    display_name: str = "",
    usage_uncached: int = 0,
    usage_cache_read: int = 0,
) -> bytes:
    breakdown = b"".join(pb_bytes(1, g) for g in groups)
    cwm = pb_bytes(3, breakdown) + pb_varint(4, request_budget)
    chat_start = pb_varint(2, active_checkpoint) + pb_bytes(10, cwm)
    chat = pb_bytes(9, chat_start)
    if usage_uncached or usage_cache_read:
        usage = pb_varint(2, usage_uncached) + pb_varint(5, usage_cache_read)
        chat += pb_bytes(4, usage)
    if display_name:
        chat += pb_str(21, display_name)
    planner = pb_str(28, model_slug)
    return pb_bytes(1, chat) + pb_bytes(3, planner)


class ContextParserTests(unittest.TestCase):
    def test_exact_breakdown_and_budget_health(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "11111111-1111-1111-1111-111111111111.db"

            # Steps: user input, planner response, generic view_file of a SKILL.md, artifact code action
            user_step = pb_varint(1, 14) + pb_varint(4, 3) + pb_bytes(19, pb_str(2, "Hello world"))
            agent_step = pb_varint(1, 15) + pb_varint(4, 3) + pb_bytes(20, pb_str(1, "Sure thing!"))

            # Generic step wrapping a view_file call to SKILL.md
            tc_args = json.dumps({"AbsolutePath": "/home/user/.gemini/skills/github/SKILL.md"})
            tc = pb_str(2, "view_file") + pb_str(3, tc_args)
            generic_md = pb_bytes(4, tc) + pb_varint(23, 1200)
            generic_step = pb_varint(1, 132) + pb_varint(4, 3) + pb_bytes(5, generic_md) + pb_bytes(140, pb_bytes(2, b""))

            # Artifact write via CODE_ACTION
            edit = pb_str(8, "file:///home/user/.gemini/jetski/brain/test/plan.md")
            ca_res = pb_bytes(1, edit)
            ca = pb_bytes(2, ca_res) + pb_varint(21, 1)
            ca_md = pb_bytes(9, pb_varint(3, 850))
            artifact_step = pb_varint(1, 5) + pb_varint(4, 3) + pb_bytes(5, ca_md) + pb_bytes(10, ca)

            groups_t1 = [
                make_token_group(cp.TOKEN_SYSTEM_PROMPT, 12_000, [("skills", 2_000), ("flows", 1_000)]),
                make_token_group(cp.TOKEN_TOOLS, 10_000),
                make_token_group(cp.TOKEN_CHAT_MESSAGES, 30_000, [("0: USER_INPUT", 10_000), ("1: PLANNER_RESPONSE", 20_000)]),
            ]
            groups_t2 = [
                make_token_group(cp.TOKEN_SYSTEM_PROMPT, 12_000, [("skills", 2_000), ("flows", 1_000)]),
                make_token_group(cp.TOKEN_TOOLS, 10_000),
                make_token_group(cp.TOKEN_RULES, 4_000),
                make_token_group(cp.TOKEN_MCP_TOOLS, 3_000),
                make_token_group(
                    cp.TOKEN_CHAT_MESSAGES,
                    171_000,
                    [
                        ("0: USER_INPUT", 21_000),
                        ("1: PLANNER_RESPONSE", 50_000),
                        ("2: VIEW_FILE", 100_000),
                    ],
                ),
            ]

            gen1 = make_gen_metadata("gemini-2.5-pro", groups_t1, request_budget=256_000)
            gen2 = make_gen_metadata("gemini-2.5-pro", groups_t2, request_budget=256_000)

            make_db(
                db,
                steps=[
                    (0, 14, 3, b"", user_step),
                    (1, 15, 3, b"", agent_step),
                    (2, 132, 3, generic_md, generic_step),
                    (3, 5, 3, ca_md, artifact_step),
                ],
                gens=[(0, gen1), (1, gen2)],
            )

            report = cp.build_report(db, db.stem)

            self.assertEqual(report["model"], "Gemini 2.5 Pro")
            self.assertEqual(report["limit_tokens"], 1_048_576)
            self.assertEqual(report["request_budget_tokens"], 256_000)
            self.assertEqual(report["used_tokens"], 200_000)
            self.assertEqual(report["health"]["level"], "caution")  # 200k / 256k = 78.1%
            self.assertEqual(len(report["history"]), 2)
            self.assertEqual(report["history"][0]["tokens"], 52_000)
            self.assertEqual(report["history"][1]["tokens"], 200_000)

            cats = {c["key"]: c["tokens"] for c in report["categories"]}
            self.assertEqual(cats["system_prompt"], 9_000)  # 12k - 2k skills - 1k flows
            self.assertEqual(cats["skills"], 2_000)
            self.assertEqual(cats["workflows"], 1_000)
            self.assertEqual(cats["system_tools"], 10_000)
            self.assertEqual(cats["rules"], 4_000)
            self.assertEqual(cats["mcp_tools"], 3_000)
            self.assertEqual(cats["user"], 21_000)
            self.assertEqual(cats["agent"], 50_000)
            self.assertEqual(cats["tool"], 100_000)

            self.assertEqual(len(report["skill_files"]), 1)
            self.assertTrue(report["skill_files"][0]["path"].endswith("SKILL.md"))
            self.assertEqual(len(report["artifact_files"]), 1)
            self.assertTrue(report["artifact_files"][0]["path"].endswith("plan.md"))

    def test_post_compaction_estimate_and_checkpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "22222222-2222-2222-2222-222222222222.db"

            old_user = pb_varint(1, 14) + pb_varint(4, 3) + pb_bytes(19, pb_str(2, "A" * 400))
            ck_payload = pb_varint(1, 1) + pb_str(4, "Summarized initial architecture") + pb_varint(11, 0) + pb_varint(12, 1)
            ck_step = pb_varint(1, 23) + pb_varint(4, 3) + pb_bytes(30, ck_payload)
            new_user = pb_varint(1, 14) + pb_varint(4, 3) + pb_bytes(19, pb_str(2, "B" * 80))

            gen = make_gen_metadata(
                "claude-sonnet-4-6",
                [make_token_group(cp.TOKEN_CHAT_MESSAGES, 50_000)],
                request_budget=250_000,
                active_checkpoint=0,
            )

            make_db(
                db,
                steps=[
                    (0, 14, 3, b"", old_user),
                    (1, 23, 3, b"", ck_step),
                    (2, 14, 3, b"", new_user),
                ],
                gens=[(0, gen)],
            )

            report = cp.build_report(db, db.stem)
            self.assertTrue(report["compacted"])
            self.assertEqual(report["heading"], "Estimated after compaction · updates next turn")
            self.assertEqual(report["limit_tokens"], 250_000)
            self.assertEqual(report["active_checkpoint"], 1)
            self.assertEqual(report["checkpoint_view"]["active_number"], 2)
            self.assertIn("Summarized initial architecture", report["checkpoint_view"]["active_text"])

    def test_model_catalog_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "33333333-3333-3333-3333-333333333333.db"
            gen = make_gen_metadata("custom-model-x1", [make_token_group(cp.TOKEN_CHAT_MESSAGES, 1_000)])
            make_db(db, steps=[], gens=[(0, gen)])

            catalog = {"custom-model-x1": {"maxTokens": 512_000, "displayName": "Custom Model X1"}}
            report = cp.build_report(db, db.stem, catalog=catalog)
            self.assertEqual(report["model"], "Custom Model X1")
            self.assertEqual(report["limit_tokens"], 512_000)

    def test_prompt_cache_hit_and_miss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "44444444-4444-4444-4444-444444444444.db"
            # Turn 1: cold cache miss (0 cache_read, 50k uncached)
            gen1 = make_gen_metadata(
                "gemini-2.5-pro",
                [make_token_group(cp.TOKEN_CHAT_MESSAGES, 50_000)],
                usage_uncached=50_000,
                usage_cache_read=0,
            )
            # Turn 2: warm cache hit (45k cache_read, 15k uncached => 75.0%)
            gen2 = make_gen_metadata(
                "gemini-2.5-pro",
                [make_token_group(cp.TOKEN_CHAT_MESSAGES, 60_000)],
                usage_uncached=15_000,
                usage_cache_read=45_000,
            )
            make_db(db, steps=[], gens=[(0, gen1), (1, gen2)])

            report = cp.build_report(db, db.stem)
            cache = report["cache"]
            self.assertEqual(cache["status"], "hit")
            self.assertTrue(cache["last_turn"]["hit"])
            self.assertEqual(cache["last_turn"]["cache_read"], 45_000)
            self.assertEqual(cache["last_turn"]["uncached_input"], 15_000)
            self.assertEqual(cache["last_turn"]["hit_pct"], 75.0)
            self.assertEqual(cache["session"]["hits"], 1)
            self.assertEqual(cache["session"]["misses"], 1)
            self.assertEqual(cache["session"]["hit_pct"], 40.9)  # 45k / 110k
            self.assertIn("Prompt cache: HIT", report["text"])


if __name__ == "__main__":
    unittest.main()
