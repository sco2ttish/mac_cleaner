import json
import unittest
from pathlib import Path
from unittest.mock import patch

import llm
from providers import Provider
from scan import ScanItem

HOME = Path.home()


def _openai_provider():
    return Provider(
        name="openai",
        api_type="openai",
        base_url="https://api.openai.com/v1",
        auth="bearer_key",
        model="gpt-4o-mini",
        api_key="k",
    )


class LLMTest(unittest.TestCase):
    def test_no_provider_returns_empty(self):
        items = [ScanItem(path=str(HOME / ".npm"), bytes=1, kind="cache")]
        self.assertEqual(llm.enrich(items, None), {})

    def test_openai_shape_parses(self):
        item = ScanItem(path=str(HOME / ".npm"), bytes=1, kind="cache")
        content = json.dumps(
            {"results": [{"path": item.path, "tier": "safe", "reason": "npm cache", "confidence": 0.9}]}
        )
        with patch("llm._post_json", return_value={"choices": [{"message": {"content": content}}]}):
            result = llm.enrich([item], _openai_provider())
        self.assertIn(item.path, result)
        self.assertEqual(result[item.path]["tier"], "safe")
        self.assertEqual(result[item.path]["reason"], "npm cache")

    def test_anthropic_shape_parses(self):
        item = ScanItem(path=str(HOME / ".nuget"), bytes=1, kind="cache")
        content = json.dumps(
            {"results": [{"path": item.path, "tier": "review", "reason": "pkg cache", "confidence": 0.7}]}
        )
        prov = Provider(
            name="anthropic",
            api_type="anthropic",
            base_url="https://api.anthropic.com/v1",
            auth="anthropic_key",
            model="claude-haiku-5-5",
            api_key="k",
        )
        with patch("llm._post_json", return_value={"content": [{"type": "text", "text": content}]}):
            result = llm.enrich([item], prov)
        self.assertIn(item.path, result)
        self.assertEqual(result[item.path]["tier"], "review")

    def test_gigachat_fetches_token_then_parses(self):
        item = ScanItem(path=str(HOME / ".cache"), bytes=1, kind="cache")
        content = json.dumps(
            {"results": [{"path": item.path, "tier": "safe", "reason": "cache", "confidence": 0.8}]}
        )
        prov = Provider(
            name="gigachat",
            api_type="openai",
            base_url="https://api.giga.chat/v1",
            auth="oauth_cc",
            model="GigaChat",
            client_id="cid",
            client_secret="cs",
            ssl_verify=False,
        )
        with patch("llm._post_form", return_value={"access_token": "tok", "expires_in": 1800}) as mock_form, \
             patch("llm._post_json", return_value={"choices": [{"message": {"content": content}}]}) as mock_json:
            result = llm.enrich([item], prov)
        mock_form.assert_called_once()
        mock_json.assert_called_once()
        self.assertEqual(result[item.path]["tier"], "safe")

    def test_keep_never_promoted(self):
        keep = ScanItem(path=str(HOME / ".claude" / "config"), bytes=1, kind="bigfile")
        review = ScanItem(path=str(HOME / ".nvm"), bytes=1, kind="appdata")
        content = json.dumps(
            {
                "results": [
                    {"path": keep.path, "tier": "safe", "reason": "wrong", "confidence": 0.99},
                    {"path": review.path, "tier": "safe", "reason": "ok", "confidence": 0.9},
                ]
            }
        )
        with patch("llm._post_json", return_value={"choices": [{"message": {"content": content}}]}):
            result = llm.enrich([keep, review], _openai_provider())
        self.assertNotIn(keep.path, result)
        self.assertIn(review.path, result)

    def test_prompt_includes_dir_contents(self):
        item = ScanItem(
            path="/x/.npm",
            bytes=1,
            kind="cache",
            details=[("_cacache", 5_000_000_000), ("_npx", 1_600_000_000)],
        )
        prompt = llm._build_prompt([item])
        self.assertIn("_cacache", prompt)
        self.assertIn("_npx", prompt)


if __name__ == "__main__":
    unittest.main()
