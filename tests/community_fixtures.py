"""Representative archive rows and rubric output for community evaluations."""
from datetime import datetime, timedelta, timezone
from utils.community_contribution import CATEGORIES


def evaluation_rows(count=28):
    start = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)
    return [{
        'message_id': str(1000 + i), 'guild_id': '42', 'channel_id': '99',
        'channel_name': 'general', 'parent_channel_id': None,
        'author_id': '123', 'author_name': 'alice', 'author_display_name': 'Alice',
        'timestamp': (start + timedelta(days=i)).isoformat(),
        'content': 'I can help with that.', 'is_deleted': 0, 'is_bot': 0,
        'is_webhook': 0, 'source': 'live_discord',
        'jump_url': f'https://discord.com/channels/42/99/{1000+i}',
    } for i in range(count)]


def contribution_evidence(rows=None):
    rows = rows if rows is not None else evaluation_rows()
    return {key: {r['message_id'] for r in rows[index % 2 * 7::7][:3]}
            for index, (key, _, _) in enumerate(CATEGORIES)}
