from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("callback_model", HERE / "websockets_callback_model.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)
ROOT = Path.cwd()


class CallbackModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = model.load_package()
        cls.bundle = model.read_pinned(ROOT / ".cache/recorder/xv_replay_frames.json", model.FRAME_SHA)
        cls.texts = model.captured_texts(cls.bundle, 256)
        cls.options = model.source_options(model.read_pinned(ROOT / ".cache/recorder/xv_tops.py", model.SOURCE_SHA))

    async def test_real_callback_split_frames_count_order_flowcontrol_and_due_timer(self):
        result = await model.run(self.api, self.options, self.texts, 1)
        self.assertEqual([r["model_chunk_bytes"] for r in result["cases"]], list(model.CHUNK_SIZES))
        for record in result["cases"]:
            trial = record["trials"][0]
            self.assertEqual(trial["frames_received"], 256)
            self.assertTrue(trial["payload_order_exact"])
            self.assertEqual(trial["pause_reading_calls"], trial["resume_reading_calls"])
            self.assertGreater(trial["pause_reading_calls"], 0)
            self.assertGreater(trial["max_queued_frames_after_callback"], 16)
            self.assertLessEqual(trial["largest_callback_bytes"], record["model_chunk_bytes"])
            self.assertGreater(record["statistics_ms"]["due_timer_dispatch_ms"]["n"], 0)

    async def test_actual_receive_payload_loss_negative_fails_semantic_audit(self):
        original = self.api["ClientConnection"]

        class LostPayload(original):
            async def recv(self, *args, **kwargs):
                result = await super().recv(*args, **kwargs)
                return result + "changed"

        api = dict(self.api, ClientConnection=LostPayload)
        with self.assertRaisesRegex(AssertionError, "payload/order/count"):
            await model.case(api, self.options, self.texts, 16384, 1)

    def test_capture_hash_and_bounds_and_offline_readonly_guards(self):
        broken = json.loads(self.bundle)
        broken["venues"]["binance"]["frames"][0]["raw"] += " "
        with self.assertRaisesRegex(ValueError, "checksum"):
            model.captured_texts(json.dumps(broken).encode(), 1)
        model.deny_mutation("open", ("public", "r", os.O_RDONLY))
        for event, args in [("socket.connect", (None, ("127.0.0.1", 1))),
                            ("socket.bind", (None, ("127.0.0.1", 1))),
                            ("socket.getaddrinfo", ("example.com", 443)),
                            ("open", ("any", "wb", os.O_WRONLY)),
                            ("subprocess.Popen", ("any",))]:
            with self.assertRaises(RuntimeError, msg=event):
                model.deny_mutation(event, args)

    def test_only_two_literal_observed_source_variants_accepted_and_byte_edit_refused(self):
        for rel in model.PACKAGE_PINS:
            local = (self.api["package_root"] / rel).read_bytes()
            native = local.replace(b"\r\n", b"\n")
            local_result = model.source_variant(rel, local)
            native_result = model.source_variant(rel, native)
            self.assertIn("local_observed", local_result["observed_variants"])
            self.assertIn("native_observed", native_result["observed_variants"])
            for candidate in (local, native):
                with self.assertRaisesRegex(ValueError, "source differs"):
                    model.source_variant(rel, candidate + b" ")


if __name__ == "__main__":
    unittest.main()
