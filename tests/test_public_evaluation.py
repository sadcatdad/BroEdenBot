import asyncio
import json
import re
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cogs.message_context import MessageContext
from tests.community_fixtures import evaluation_rows
from utils.public_evaluation import EVIDENCE_SCHEMA, parse_evidence


class EvidenceTests(unittest.TestCase):
    def test_schema_serializes_through_pinned_sdk(self):
        from google.genai import _common, models, types

        params = types._GenerateContentParameters(
            model="gemini-3.1-flash-lite", contents="Schema check",
            config=types.GenerateContentConfig(response_schema=EVIDENCE_SCHEMA),
        )
        wire = models._GenerateContentParameters_to_mldev(SimpleNamespace(vertexai=False), params)
        schema = _common.convert_to_dict(wire)["generationConfig"]["responseSchema"]
        self.assertIn("observations", schema["properties"])

    def test_only_target_ids_and_fixed_categories_are_retained(self):
        result = parse_evidence(json.dumps({
            "summary": "Unverified claim",
            "observations": [{
                "category": "support", "explanation": "Private moderation text",
                "evidenceMessageIds": ["mine", "someone-else", "invented"],
            }],
        }), {"mine"})
        self.assertEqual(result, {"support": {"mine"}})
        for reply in ['{"observations":[', '{"summary":"summary only"}',
                      '{"observations":[{"category":"concern","evidenceMessageIds":["mine"]}]}']:
            with self.assertRaises(ValueError):
                parse_evidence(reply, {"mine"})


class EvaluationPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_history_posts_a_safe_rubric_in_selected_channel(self):
        cog = MessageContext(SimpleNamespace())
        rows = evaluation_rows(1043)
        start = datetime(2026, 11, 1, 12).astimezone()
        for index, row in enumerate(rows):
            row["timestamp"] = (start + timedelta(hours=index * 2 / 3)).isoformat()
            row["content"] = "Private chat marker and <@123456789012345678>"
            row["channel_name"] = "names stay out of the report"
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=1), guild_id=42, channel_id=99,
            followup=SimpleNamespace(send=AsyncMock()),
        )
        destination = SimpleNamespace(send=AsyncMock(return_value=SimpleNamespace(
            jump_url="https://discord.com/channels/42/22/33")), mention="<#22>")
        cog._posting_destination = AsyncMock(return_value=destination)
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            ids = re.findall(r"(?m)^TARGET messageId=([^\n]+)", kwargs["prompt"])
            return SimpleNamespace(ok=True, blocked_by_budget=False, text=json.dumps({
                "summary": "Unverified allegation",
                "observations": [{
                    "category": "support", "explanation": "Private moderation text",
                    "evidenceMessageIds": ids[:3] + [ids[-1]],
                }],
            }))

        with patch("cogs.message_context.generate_ai_response", side_effect=generate):
            await cog._send_contribution_report(
                interaction, rows, nearby={}, title="Community Evaluation: Example",
                after="2026-11-01", before="2026-12-01", total_matching=1043,
                post_to=destination,
            )
        destination.send.assert_awaited_once()
        payload = destination.send.await_args.kwargs
        rendered = str([embed.to_dict() for embed in payload["embeds"]])
        self.assertIn("1,043 messages reviewed", rendered)
        self.assertIn("76/100", rendered)
        self.assertIn("Helpful guidance and encouragement", rendered)
        for private in ("Unverified allegation", "Private chat marker", "Private moderation text",
                        "names stay out of the report", "<@123456789012345678>"):
            self.assertNotIn(private, rendered)
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])
        self.assertGreater(len(calls), 1)
        self.assertTrue(all(call["requested_tier"] == "fast" and call["sensitive_content"] for call in calls))

    async def test_first_model_failure_stops_remaining_requests_and_stays_private(self):
        cog = MessageContext(SimpleNamespace())
        rows = evaluation_rows(250)
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=1), guild_id=42, channel_id=99,
            followup=SimpleNamespace(send=AsyncMock()),
        )
        destination = SimpleNamespace(send=AsyncMock())
        failure = SimpleNamespace(ok=False, blocked_by_budget=False, model_used="unavailable",
                                  error="Check AI_MODEL_FAST.", failure_kind="model_not_found")
        with patch("cogs.message_context.generate_ai_response", new=AsyncMock(return_value=failure)) as generate:
            await cog._send_contribution_report(
                interaction, rows, nearby={}, title="Community Evaluation: Example",
                after="2026-11-01", before="2026-12-01", total_matching=250, post_to=destination,
            )
        generate.assert_awaited_once()
        destination.send.assert_not_awaited()
        self.assertIn("AI_MODEL_FAST", interaction.followup.send.await_args.args[0])
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])

    async def test_partial_batches_report_actual_coverage_and_reuse_successful_batches(self):
        cog = MessageContext(SimpleNamespace())
        rows = evaluation_rows(12)
        interaction = SimpleNamespace(user=SimpleNamespace(id=1), guild_id=42, channel_id=99)
        active = peak = 0
        attempts = []

        async def generate(**kwargs):
            nonlocal active, peak
            prompt = kwargs["prompt"]
            attempts.append(prompt)
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0)
            active -= 1
            if "Evidence batch 2/" in prompt and attempts.count(prompt) == 1:
                raise RuntimeError("temporary error")
            return SimpleNamespace(ok=True, blocked_by_budget=False, text='{"observations":[]}')

        with patch("cogs.message_context.MAX_GEMINI_ROWS_PER_CHUNK", 2), \
             patch("cogs.message_context.generate_ai_response", side_effect=generate):
            _, reviewed, failed = await cog._classify_contributions(rows, interaction, {})
            self.assertEqual(failed, 1)
            self.assertEqual(reviewed, {row["message_id"] for row in rows} - {"1002", "1003"})
            await cog._classify_contributions(rows, interaction, {})
        self.assertEqual(len(attempts), 7)
        self.assertEqual(peak, 3)

    async def test_whole_review_budget_precheck_stops_provider_calls(self):
        cog = MessageContext(SimpleNamespace())
        rows = evaluation_rows()
        interaction = SimpleNamespace(user=SimpleNamespace(id=1), guild_id=42, channel_id=99)
        with patch("cogs.message_context.can_run_ai_request", new=AsyncMock(return_value=(False, "daily", 0, 0, 0))), \
             patch("cogs.message_context.generate_ai_response", new_callable=AsyncMock) as generate:
            with self.assertRaisesRegex(RuntimeError, "budget"):
                await cog._classify_contributions(rows, interaction, {})
        generate.assert_not_awaited()
