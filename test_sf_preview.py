"""Offline coverage of the Shorts Factory preview gate (no real messages)."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import daily_video as video
import pipeline


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(video, "BUILD", self.root))
        self.enterContext(patch.object(video, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, {"GITHUB_REPOSITORY": "example/test",
                                                 "PUBLISH_DATE": "2026-12-31"}))
        self.records = {}
        self.enterContext(patch.object(video, "init_log"))
        self.enterContext(patch.object(video, "read_log", self.read))
        self.enterContext(patch.object(video, "write_log", self.write))
        self.send = self.enterContext(patch.object(video, "discord"))
        preview = self.root / "shorts-factory" / "preview.mp4"
        preview.parent.mkdir()
        preview.write_bytes(b"example")
        self.review = dict(day="2026-12-31", slot="1700", run="100", title="sample",
                           comment="question", publish_at="2026-12-31T17:00:00+09:00",
                           preview_sha256=video.file_hash(preview))
        (self.root / "daily-video").mkdir()

    def read(self, key, *, directory):
        return self.records.get((directory, key), (None, None))

    def write(self, key, data, sha=None, *, directory):
        self.assertEqual(sha, self.read(key, directory=directory)[1])
        self.records[directory, key] = data, data["state"]
        return data["state"]

    def notify(self, **changes):
        self.review.update(changes)
        (self.root / "daily-video" / "review.json").write_text(json.dumps(self.review))
        video.notify("sf")

    def test_new_run_and_different_slot(self):
        self.notify()
        self.notify(run="200")
        self.send.assert_called_once()
        self.notify(slot="1900")
        self.assertEqual(self.send.call_count, 2)
        self.assertTrue(video.sf_preview_status("2027-01-01", "1700")[0])

    def test_queued_job_rechecks_before_render(self):
        with patch.dict(os.environ, {"EPISODE_SLOT": "1700"}), patch.object(video, "output") as out:
            video.check_preview("sf")
            out.assert_called_with(ready=1)
            self.notify()
            video.check_preview("sf")
            out.assert_called_with(ready=0)

    def test_lost_response_blocks_retry(self):
        self.send.side_effect = RuntimeError("transport error")
        with self.assertRaises(RuntimeError):
            self.notify()
        self.notify(run="201")
        self.send.assert_called_once()

    def test_rejected_can_retry(self):
        self.send.side_effect = [pipeline.DiscordRejected("rejected"), None]
        with self.assertRaises(pipeline.DiscordRejected):
            self.notify()
        self.notify(run="202")
        self.notify(run="203")
        self.assertEqual(self.send.call_count, 2)

    def test_conflicting_claim_does_not_send(self):
        with patch.object(video, "write_log", side_effect=RuntimeError("claim conflict")):
            with self.assertRaises(RuntimeError):
                self.notify()
        self.send.assert_not_called()

    def test_partial_and_complete_plans(self):
        for slot in ("1700", "1900", "2000", "2100"):
            draft = self.root / "shorts_factory" / "episodes" / "2026-12-31" / slot
            draft.mkdir(parents=True)
            (draft / "episode.json").touch()
        self.notify()
        self.write("2026-12-31-1900", {"state": "scheduled"}, directory="shorts-factory-log")
        self.write("2026-12-31-2000", {"state": "sending"}, directory=video.SF_PREVIEW_LOG)
        with patch.object(video, "output") as out:
            video.find_previews("sf")
            out.assert_called_once_with(day="2026-12-31", slots='["2100"]', ready=1)
            self.notify(slot="2100")
            video.find_previews("sf")
            out.assert_called_with(day="2026-12-31", slots="[]", ready=0)

    def test_ambiguous_then_rejected_stays_uncertain(self):
        import requests
        rejected = Mock(ok=False, status_code=403)
        with patch.dict(os.environ, {"DISCORD_CHANNEL_ID": "", "DISCORD_BOT_TOKEN": ""}), \
                patch("pipeline.sleep"), patch("requests.post") as post:
            post.side_effect = [requests.Timeout(), rejected]
            with self.assertRaises(RuntimeError) as exc:
                pipeline.discord("example")
            self.assertNotIsInstance(exc.exception, pipeline.DiscordRejected)
            post.side_effect = [rejected]
            with self.assertRaises(pipeline.DiscordRejected):
                pipeline.discord("example")
