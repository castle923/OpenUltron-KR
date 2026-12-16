import os
import unittest
from unittest.mock import patch

import httpx

from ultron.server.ultron_brain import reply, reply_stream


def ask(text):
    return [{"role": "user", "content": text}]


@patch.dict(os.environ, ULTRON_KR_LOCAL="1")
class LocalTests(unittest.TestCase):
    @patch("ultron.server.korean.httpx.post")
    @patch("ultron.server.korean.subprocess.run")
    def test_gpu(self, run, post):
        run.return_value.stdout = "NVIDIA RTX 3070, 4200, 8192"
        result, pending = reply("test", ask("지금 GPU 메모리 얼마나 남았어?"))
        self.assertIn("4,200 MiB", result)
        self.assertFalse(pending)
        run.assert_called_once()
        post.assert_not_called()

    @patch("ultron.server.korean.subprocess.run", side_effect=FileNotFoundError)
    def test_missing_driver(self, run):
        self.assertIn("조회하지 못", reply("test", ask("VRAM 확인"))[0])

    @patch("ultron.server.korean.httpx.post")
    def test_local(self, post):
        post.return_value.json.return_value = {"message": {"content": "안녕하세요"}}
        self.assertEqual(list(reply_stream("test", ask("안녕"))), ["안녕하세요"])
        self.assertEqual(post.call_args.args[0], "http://127.0.0.1:11434/api/chat")
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["model"], "qwen3:8b")
        self.assertFalse(body["think"])
        self.assertNotIn("tools", body)

    @patch("ultron.server.korean.httpx.post", side_effect=httpx.ConnectError("offline"))
    def test_no_fallback(self, post):
        self.assertIn("연결에 실패", reply("test", ask("안녕"))[0])
        post.assert_called_once()

    @patch("ultron.server.korean.httpx.post")
    def test_empty(self, post):
        self.assertIn("입력", reply("test", [])[0])
        post.return_value.json.return_value = {"message": {"content": ""}}
        self.assertIn("유효한", reply("test", ask("안녕"))[0])
