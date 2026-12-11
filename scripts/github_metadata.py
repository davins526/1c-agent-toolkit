"""Configure ordinary repository metadata using the runner's scoped token."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

TOPICS = ['1c', '1c-enterprise', 'bsl', 'ai-agents', 'agent-skills', 'llm', 'mcp',
          'model-context-protocol', 'hermes-agent', 'claude-code', 'codex', 'opencode',
          'cursor', 'developer-tools', 'automation', 'software-development',
          'testing', 'devops', 'onescript', 'russian']
LABELS = ['bug', 'enhancement', 'new-skill', 'documentation', 'security', 'mcp',
          'compatibility', 'testing', 'good first issue', 'help wanted', 'needs review']


def main():
    repo = os.environ.get('GITHUB_REPOSITORY', 'davins526/1c-agent-toolkit')
    for label in LABELS:
        subprocess.run(['gh', 'label', 'create', label, '--repo', repo,
                        '--color', '0877BE', '--description', label, '--force'], check=True)
    with tempfile.TemporaryDirectory() as temp:
        payload = Path(temp) / 'topics.json'
        payload.write_text(json.dumps({'names': TOPICS}), encoding='utf-8')
        result = subprocess.run(['gh', 'api', '--method', 'PUT', f'repos/{repo}/topics', '--input', str(payload)])
        if result.returncode:
            print('::warning::Repository topics require owner administration permissions; labels configured.')


if __name__ == '__main__':
    main()
