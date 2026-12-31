"""Unit tests for ModelCamp's upgraded catalog, training validation, export, and chat modules."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import modelcamp
import share_modelcamp
from docs import build_demo
from engine import export_gguf, local_chat, model_catalog, training


class TestModelCatalog(unittest.TestCase):
    def test_hf_repo_validation_and_slug(self):
        print("\n[CHECK] Validating Hugging Face repo IDs and safe run-folder slugs...")
        self.assertTrue(model_catalog.is_hf_repo("Qwen/Qwen2.5-Coder-7B-Instruct"))
        self.assertTrue(model_catalog.is_hf_repo("deepseek-ai/DeepSeek-R1-Distill-Qwen-7B"))
        self.assertFalse(model_catalog.is_hf_repo("../etc/passwd"))
        self.assertFalse(model_catalog.is_hf_repo("no-slash"))
        self.assertFalse(model_catalog.is_hf_repo("a/b/c"))
        slug = model_catalog.slug_for_model("Qwen/Qwen2.5-Coder-7B-Instruct")
        self.assertEqual(model_catalog.slug_for_model("deepseek"), "deepseek")
        self.assertEqual(slug, "qwen-qwen2-5-coder-7b-instruct")
        print(f"  -> Passed: repo ID rules enforced, slug='{slug}'")

    def test_size_and_vram_estimation(self):
        print("\n[CHECK] Estimating disk download size and BF16 vs 4-bit NF4 VRAM...")
        size_from_st = model_catalog._estimate_size_gb({"safetensors": {"total": 7_000_000_000}})
        self.assertEqual(size_from_st, 14.0)
        size_from_name = model_catalog._estimate_size_gb({"id": "org/SomeModel-8B-Instruct"})
        self.assertAlmostEqual(size_from_name, 16.8, places=1)
        vram = model_catalog._vram_estimates_gb(14.0)
        self.assertLess(vram["nf4"], vram["bf16"])
        print(f"  -> Passed: 7B size={size_from_st} GB, VRAM BF16={vram['bf16']} GB vs NF4={vram['nf4']} GB")

    def test_extract_qa_variants(self):
        print("\n[CHECK] Mapping Hugging Face dataset schemas (Alpaca, ShareGPT, OpenAI messages)...")
        r1 = model_catalog._extract_qa({"instruction": "Fix bug", "input": "x = 1/0", "output": "Check divisor."})
        self.assertEqual(r1["question"], "Fix bug\n\nx = 1/0")
        self.assertEqual(r1["answer"], "Check divisor.")
        r2 = model_catalog._extract_qa({
            "conversations": [
                {"from": "system", "value": "Helpful."},
                {"from": "human", "value": "Sort a list in Python"},
                {"from": "gpt", "value": "Use sorted(items)."},
            ]
        })
        self.assertEqual(r2, {"question": "Sort a list in Python", "answer": "Use sorted(items)."})
        r3 = model_catalog._extract_qa({
            "messages": [
                {"role": "user", "content": "What is 2+2?"},
                {"role": "assistant", "content": "4"},
            ]
        })
        self.assertEqual(r3, {"question": "What is 2+2?", "answer": "4"})
        print("  -> Passed: Alpaca, ShareGPT/OpenHermes, and OpenAI messages all mapped cleanly")

    def test_catalog_contains_coder_preset(self):
        print("\n[CHECK] Verifying built-in model catalog includes Qwen2.5-Coder-7B & VRAM estimates...")
        cat = model_catalog.catalog()
        self.assertIn("qwen25coder7", cat["models"])
        self.assertIn("vram", cat["models"]["deepseek"])
        print(f"  -> Passed: {len(cat['models'])} catalog presets loaded ({cat['free']} GB free disk)")

    def test_inspect_hf_model_disables_custom_vision_flag(self):
        fake_info = {"id": "org/Some-VL-7B", "pipeline_tag": "image-text-to-text", "tags": ["image-text-to-text"]}
        with mock.patch.object(model_catalog, "_hf_get_json", return_value=fake_info):
            spec = model_catalog.inspect_hf_model("org/Some-VL-7B")
        self.assertFalse(spec["vision"])

    def test_import_hf_dataset_bounds_unmappable_scan(self):
        calls = 0

        def fake_get(url, timeout=15):
            nonlocal calls
            if "/splits?" in url:
                return {"splits": [{"config": "default", "split": "train"}]}
            calls += 1
            return {"rows": [{"row": {"text": f"plain text {i}"}} for i in range(100)]}

        with mock.patch.object(model_catalog, "_hf_get_json", side_effect=fake_get):
            with self.assertRaises(ValueError):
                model_catalog.import_hf_dataset("org/plain-corpus", limit=10)
        self.assertLessEqual(calls, 6)


class TestTrainingValidation(unittest.TestCase):
    def test_split_rows_prevents_leakage_and_oversized_holdout(self):
        print("\n[CHECK] Testing group-aware train/validation split (leakage & oversized-group guard)...")
        rows = [{"question": "Same Question", "answer": f"A{i}"} for i in range(80)]
        rows += [{"question": f"Unique {i}", "answer": f"U{i}"} for i in range(20)]
        train, held = training.split_rows(rows, 10)
        self.assertGreaterEqual(len(train), 50)
        self.assertGreaterEqual(len(held), 1)
        self.assertEqual(len(train) + len(held), 100)
        train_qs = {" ".join(r["question"].casefold().split()) for r in train}
        held_qs = {" ".join(r["question"].casefold().split()) for r in held}
        self.assertFalse(train_qs & held_qs)
        print(f"  -> Passed: {len(train)} train / {len(held)} validation rows, 0 overlapping questions")

    def test_snapshot_rejects_images_for_text_model(self):
        print("\n[CHECK] Verifying snapshot() rejects image rows for text-only models...")
        with self.assertRaises(ValueError):
            training.snapshot(
                {"model": "deepseek", "rows": [{"question": "Hi", "answer": "Yo", "image": "pic.png"}], "images": {}},
                vision_allowed=False,
            )
        print("  -> Passed: image row rejected for text-only model")

    def test_trainer_python_returns_existing_path(self):
        print("\n[CHECK] Verifying cross-platform trainer Python interpreter resolution...")
        exe = training.trainer_python()
        self.assertTrue(exe.is_file())
        print(f"  -> Passed: resolved trainer interpreter '{exe}'")


class TestExportAndChat(unittest.TestCase):
    def test_sanitize_ollama_name(self):
        print("\n[CHECK] Sanitizing and validating Ollama export model names...")
        cleaned = export_gguf.sanitize_ollama_name("My Coder:Latest")
        self.assertEqual(cleaned, "my-coder:latest")
        with self.assertRaises(ValueError):
            export_gguf.sanitize_ollama_name("   !!!")
        print(f"  -> Passed: sanitized name='{cleaned}', invalid name rejected")

    def test_write_modelfile(self):
        print("\n[CHECK] Generating Ollama Modelfile for merged LoRA checkpoint...")
        with tempfile.TemporaryDirectory() as tmp:
            merged = Path(tmp) / "merged"
            merged.mkdir()
            mf = export_gguf.write_modelfile(merged, system_prompt="Be concise.", temperature=0.4)
            text = mf.read_text(encoding="utf-8")
            self.assertIn("FROM ", text)
            self.assertIn("PARAMETER temperature 0.40", text)
            self.assertIn("Be concise.", text)
        print("  -> Passed: Modelfile contains FROM path, temperature, and SYSTEM prompt")

    def test_run_id_regex_supports_custom_hf_slugs(self):
        print("\n[CHECK] Validating run ID regex accepts custom Hugging Face model slugs and blocks traversal...")
        sample = "20261229-091000-qwen-qwen2-5-coder-7b-instruct-a1b2c3"
        self.assertTrue(local_chat.RUN_ID.fullmatch(sample))
        self.assertFalse(local_chat.RUN_ID.fullmatch("../evil"))
        print(f"  -> Passed: accepted '{sample}', rejected '../evil'")

    def test_adapter_path_validation(self):
        print("\n[CHECK] Validating local chat adapter path resolution & invalid ID rejection...")
        p = local_chat.adapter_path("20261229-091000-deepseek-1234ab")
        self.assertTrue(str(p).endswith("adapter"))
        with self.assertRaises(ValueError):
            local_chat.adapter_path("invalid-id")
        print(f"  -> Passed: resolved '{p.name}', rejected 'invalid-id'")

    def test_stream_answer_unloads_on_early_close(self):
        class FakePipe:
            def __init__(self):
                self.msgs = [{"delta": "hi"}, {"delta": " there"}, {"done": True, "result": {"answer": "hi there"}}]

            def send(self, _):
                pass

            def poll(self, _):
                return True

            def recv(self):
                return self.msgs.pop(0)

        class FakeTimer:
            def start(self):
                pass

        with (
            mock.patch.object(local_chat, "_ensure_worker", return_value=(FakePipe(), FakeTimer())),
            mock.patch.object(local_chat, "unload") as unload_mock,
        ):
            gen = local_chat.stream_answer({"id": "test"}, [{"role": "user", "content": "hi"}], None, 0.2)
            first = next(gen)
            self.assertEqual(first, {"delta": "hi"})
            gen.close()
            unload_mock.assert_called_once()

    def test_stream_ollama_events_sets_keep_alive_zero(self):
        captured = {}

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_open(req, timeout=180):
            captured["body"] = json.loads(req.data.decode("utf-8"))
            payload = (
                json.dumps({"message": {"content": "OK"}, "done": False}) + "\n" +
                json.dumps({"message": {"content": ""}, "done": True, "eval_count": 1, "done_reason": "stop"}) + "\n"
            )
            return FakeResp(payload.encode("utf-8"))

        with (
            mock.patch.object(local_chat, "unload"),
            mock.patch.object(modelcamp.LOCAL, "open", side_effect=fake_open),
        ):
            events = list(modelcamp.stream_ollama_events(
                {"ollama_name": "my-ai:latest"}, [{"role": "user", "content": "hi"}], None, 0.0, False
            ))
        self.assertEqual(captured["body"].get("keep_alive"), 0)
        self.assertTrue(events[-1]["done"])
        self.assertEqual(events[-1]["result"]["answer"], "OK")

    def test_demo_build_includes_import_styles_and_upload_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            with mock.patch.object(build_demo, "SITE", site):
                build_demo.build()
            css = (site / "style.css").read_text(encoding="utf-8")
            demo_js = (site / "demo.js").read_text(encoding="utf-8")
            self.assertIn(".import-tab.active", css)
            self.assertIn(".hf-box", css)
            self.assertIn('upload: "Uploaded JSONL"', demo_js)

    def test_public_handler_streams_chat_and_blocks_training(self):
        import threading
        import urllib.error
        import urllib.request
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class FakeLocalModelCamp(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                size = int(self.headers.get("Content-Length", "0"))
                self.rfile.read(size)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.end_headers()
                self.wfile.write(b'data: {"delta": "Hi"}\n\n')
                self.wfile.flush()
                self.wfile.write(
                    b'data: {"done": true, "result": {"answer": "Hi", "tokens": 1, '
                    b'"temperature": 0.0, "reasoning": false, "truncated": false}}\n\n'
                )
                self.wfile.flush()

        with (
            ThreadingHTTPServer(("127.0.0.1", 0), FakeLocalModelCamp) as upstream,
            ThreadingHTTPServer(("127.0.0.1", 0), share_modelcamp.PublicHandler) as srv,
        ):
            srv.host = "example.trycloudflare.com"
            threading.Thread(target=upstream.serve_forever, daemon=True).start()
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with mock.patch.object(share_modelcamp, "PORT", upstream.server_port):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{srv.server_port}/api/chat/stream",
                        data=b'{"model":"ollama","prompt":"hi"}',
                        headers={
                            "Host": srv.host,
                            "Origin": "https://" + srv.host,
                            "Content-Type": "application/json",
                        },
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
                        text = resp.read().decode("utf-8")
                        self.assertIn('"delta": "Hi"', text)
                        self.assertIn('"done": true', text)

                blocked = urllib.request.Request(
                    f"http://127.0.0.1:{srv.server_port}/api/training/start",
                    data=b"{}",
                    headers={
                        "Host": srv.host,
                        "Origin": "https://" + srv.host,
                        "Content-Type": "application/json",
                    },
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(blocked, timeout=5)
                self.assertEqual(ctx.exception.code, 403)
            finally:
                srv.shutdown()
                upstream.shutdown()


if __name__ == "__main__":
    print("=== Running ModelCamp Upgrade Verification Suite ===")
    unittest.main(verbosity=2)
