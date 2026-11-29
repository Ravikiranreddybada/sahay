from sahay.agent.prompt_version import prompt_content_version
from sahay.config import Settings
from sahay.reliability.cache import SemanticCache


def test_m4_version_changes_when_prompt_changes(tmp_path):
    (tmp_path / 'prompt.md').write_text('first')
    before = prompt_content_version(tmp_path)
    (tmp_path / 'prompt.md').write_text('second')
    assert before != prompt_content_version(tmp_path)


def test_m4_version_stable_across_runs(tmp_path):
    (tmp_path / 'b.md').write_text('b')
    (tmp_path / 'a.md').write_text('a')
    version = prompt_content_version(tmp_path)
    assert len(version) == 12 and version == prompt_content_version(tmp_path)


def test_m4_version_in_cache_key():
    version = Settings().prompt_version
    assert version == prompt_content_version()
    assert version in SemanticCache._ns(None, 'policy_faq', version, 'kb')
