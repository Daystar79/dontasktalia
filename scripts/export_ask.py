"""Refresh the approved-only Ask Talia input for the offline site build."""
import json
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERY = """
SELECT question, answer, name, substr(approved_at, 1, 10) AS date
FROM questions
WHERE status = 'answered' AND approved_at IS NOT NULL AND approved_by IS NOT NULL
ORDER BY approved_at DESC, id DESC
"""


def main():
    output = subprocess.check_output(
        ['npx', 'wrangler@4', 'd1', 'execute', 'dontasktalia-ask', '--remote', '--json',
         '--command', QUERY],
        cwd=ROOT,
        text=True,
    )
    result, = json.loads(output)
    if result['success'] is not True:
        raise RuntimeError('D1 did not return an approved export.')
    pairs = []
    for row in result['results']:
        pairs.append({
            'question': row['question'],
            'answer': row['answer'],
            'name': row['name'],
            'date': date.fromisoformat(row['date']).isoformat(),
        })
    destination = ROOT / 'content/ask-pairs.json'
    destination.write_text(json.dumps(pairs, ensure_ascii=False, indent=2) + '\n')
    print(f'Exported {len(pairs)} approved pairs.')


if __name__ == '__main__':
    main()
