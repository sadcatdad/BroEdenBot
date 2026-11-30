import unittest
from datetime import datetime, timedelta

from tests.community_fixtures import contribution_evidence, evaluation_rows
from utils.community_contribution import calculate_scorecard


class CommunityContributionTests(unittest.TestCase):
    def test_sustained_examples_across_categories_earn_full_credit(self):
        rows = evaluation_rows()
        score = calculate_scorecard({key: {'1000', '1007', '1014', '1021'} for key in contribution_evidence(rows)}, rows, total_matching=28)
        self.assertEqual(score.score, 100)
        self.assertEqual(score.confidence, 'High')
        self.assertTrue(all(item.rating == 4 for item in score.categories))

    def test_unverified_and_noninterpretable_references_do_not_increase_score(self):
        rows = evaluation_rows()
        rows[0]['content'] = 'https://example.com/image.gif'
        rows[7]['is_deleted'] = 1
        score = calculate_scorecard(
            {'support': {'invented', '1000', '1007'}}, rows, total_matching=28,
        )
        self.assertEqual(score.score, 70)
        self.assertEqual(score.bonus, 0)

    def test_duplicate_references_in_one_session_cannot_establish_recurring_support(self):
        rows = evaluation_rows()
        rows[1]['timestamp'] = (datetime.fromisoformat(rows[0]['timestamp']) + timedelta(minutes=2)).isoformat()
        score = calculate_scorecard({'support': {'1000', '1001'}}, rows, total_matching=28)
        category = next(item for item in score.categories if item.key == 'support')
        self.assertEqual(category.rating, 1)
        self.assertEqual(category.bonus, 1.5)

    def test_few_sessions_and_short_windows_have_honest_limits(self):
        rows = evaluation_rows(3)
        self.assertIsNone(calculate_scorecard({}, rows, total_matching=3).score)
        rows = evaluation_rows(7)
        evidence = {key: {row['message_id'] for row in rows} for key in contribution_evidence(rows)}
        score = calculate_scorecard(evidence, rows, total_matching=7)
        self.assertEqual(score.score, 89)
        self.assertEqual(score.ceiling, 89)

    def test_partial_and_sampled_coverage_change_confidence(self):
        rows = evaluation_rows()
        evidence = contribution_evidence(rows)
        capped = calculate_scorecard(evidence, rows, total_matching=5000)
        partial = calculate_scorecard(evidence, rows, total_matching=28, failed_chunks=1)
        self.assertEqual(capped.score, partial.score)
        self.assertEqual(capped.confidence, 'Medium')
        self.assertEqual(partial.confidence, 'Low')
