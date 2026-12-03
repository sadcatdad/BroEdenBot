import os
import unittest

from tests.community_fixtures import evaluation_rows, contribution_evidence
from utils.community_contribution import calculate_scorecard

os.environ.setdefault("DISCORD_TOKEN", "test-token")

from utils.context_render import (
    build_public_user_evaluation_embed,
    build_community_score_embed,
    fit_public_evaluation_embeds,
    parse_ai_json_response,
)


class ParseAiJsonResponseTests(unittest.TestCase):
    def test_parses_clean_json(self):
        parsed = parse_ai_json_response('{"summary": "done", "activityOverview": ["x"]}')
        self.assertEqual(parsed["summary"], "done")
        self.assertEqual(parsed["activityOverview"], ["x"])

    def test_strips_code_fences(self):
        parsed = parse_ai_json_response('```json\n{"summary": "fenced"}\n```')
        self.assertEqual(parsed["summary"], "fenced")

    def test_tolerates_trailing_prose(self):
        parsed = parse_ai_json_response('{"summary": "done"}\n\nNote: staff review advised.')
        self.assertEqual(parsed["summary"], "done")

    def test_salvages_truncation_inside_first_string(self):
        # Model hit its output limit mid-summary: recover the partial value
        # instead of failing and dumping raw JSON.
        parsed = parse_ai_json_response(
            '{\n"summary": "astral was active. Their nickname changed from'
        )
        self.assertIn("summary", parsed)
        self.assertTrue(parsed["summary"].startswith("astral was active"))

    def test_salvages_truncation_mid_array_keeps_complete_fields(self):
        parsed = parse_ai_json_response(
            '{"summary":"text","activityOverview":["a","b"],"positiveContributions":["partial'
        )
        self.assertEqual(parsed["summary"], "text")
        self.assertEqual(parsed["activityOverview"], ["a", "b"])

    def test_salvages_truncation_after_dangling_key(self):
        parsed = parse_ai_json_response('{"summary":"text","activityOverview":')
        self.assertEqual(parsed["summary"], "text")
        self.assertNotIn("activityOverview", parsed)

    def test_salvages_outer_object_not_nested_fragment(self):
        # A truncated messageReferences array must not cause us to return a
        # single nested reference object as if it were the whole summary.
        parsed = parse_ai_json_response(
            '{"summary":"s","messageReferences":[{"label":"x","timestamp":"t"}'
        )
        self.assertEqual(parsed["summary"], "s")
        self.assertIn("messageReferences", parsed)

    def test_raises_on_non_json(self):
        with self.assertRaises(ValueError):
            parse_ai_json_response("totally not json at all")



class PublicUserEvaluationRenderTests(unittest.TestCase):
    def test_rubric_gets_its_own_embed_and_combined_discord_budget(self):
        rows = evaluation_rows()
        result = calculate_scorecard(contribution_evidence(rows), rows, total_matching=5000)
        metadata = {'title': 'Community Evaluation: Alice', 'timeframe_text': '90 days; 28 of 5000 messages sampled'}
        overview = build_public_user_evaluation_embed(result, metadata)
        self.assertIn("Strengths observed", {f.name for f in overview.fields})
        score = build_community_score_embed(result, metadata)
        embeds = fit_public_evaluation_embeds(overview, score)
        self.assertEqual(len(embeds), 2)
        self.assertIn('93/100', embeds[1].description)
        self.assertNotIn('93/100', embeds[0].description)
        self.assertLessEqual(sum(len(embed) for embed in embeds), 6000)
        fields = {f.name: f.value for f in embeds[1].fields}
        self.assertIn('Connection and conversation', fields)
        self.assertIn('70 baseline + 22.5 bonuses', fields['Calculation'])
        self.assertIn('Medium confidence', fields['Coverage'])

    def test_missing_rubric_displays_insufficient_evidence_not_zero(self):
        metadata = {'title': 'Community Evaluation: Alice', 'timeframe_text': 'Today'}
        score = build_community_score_embed(calculate_scorecard({}, [], total_matching=0), metadata)
        self.assertIn('Insufficient evidence', score.description)
        self.assertNotIn('0/100', str(score.to_dict()))


if __name__ == "__main__":
    unittest.main()
