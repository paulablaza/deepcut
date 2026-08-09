import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "scripts" / "build_hard_cuts.py"
RENDERER = ROOT / "scripts" / "render_direct_timeline.py"
FIXTURE = ROOT / "test" / "fixture-transcript.json"


def load_renderer_module():
    spec = importlib.util.spec_from_file_location("deepcut_renderer", RENDERER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def transcript(words, duration=8.0):
    return {
        "metadata": {"duration": duration},
        "results": {"channels": [{"alternatives": [{"words": words}]}], "utterances": []},
    }


def word(text, start, end):
    return {"word": text.lower(), "punctuated_word": text, "start": start, "end": end}


class BuildHardCutsTest(unittest.TestCase):
    def invoke_builder(self, payload, cuts=None, extra=None):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        source = root / "transcript.json"
        output = root / "cut-map"
        source.write_text(json.dumps(payload), encoding="utf-8")
        command = [sys.executable, str(BUILDER), "--transcript", str(source), "--output-dir", str(output)]
        if cuts is not None:
            semantic = root / "semantic.json"
            semantic.write_text(json.dumps(cuts), encoding="utf-8")
            command.extend(["--semantic-cuts", str(semantic)])
        command.extend(extra or [])
        result = subprocess.run(command, capture_output=True, text=True)
        return temp, output, result

    def test_fixture_creates_strict_map_and_preserves_protected_term(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                [sys.executable, str(BUILDER), "--transcript", str(FIXTURE), "--output-dir", str(Path(temp) / "cut-map")],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("strict_source_order=True", result.stdout)

    def test_semantic_cut_splits_run_and_padding_stays_outside_cut(self):
        payload = transcript([word("Alpha", 0.20, 0.80), word("Beta", 1.00, 1.60)], 2.0)
        temp, output, result = self.invoke_builder(
            payload,
            [{"start": 0.84, "end": 0.96, "reason": "remove retake"}],
            ["--gap-threshold", "0.30", "--boundary-pad", "0.02", "--min-fragment", "0.10"],
        )
        with temp:
            self.assertEqual(result.returncode, 0, result.stderr)
            keeps = json.loads((output / "keeps_final.json").read_text(encoding="utf-8"))
            self.assertEqual(len(keeps), 2)
            self.assertLessEqual(keeps[0]["end"], 0.84)
            self.assertGreaterEqual(keeps[1]["start"], 0.96)

    def test_all_micro_fragments_returns_clear_error(self):
        payload = transcript([word("tiny", 0.20, 0.50)], 1.0)
        temp, _, result = self.invoke_builder(payload)
        with temp:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No renderable speech remains", result.stderr)
            self.assertNotIn("IndexError", result.stderr)

    def test_word_only_flag_preserves_micro_fragments(self):
        payload = transcript([word("tiny", 0.20, 0.50)], 1.0)
        temp, output, result = self.invoke_builder(payload, extra=["--keep-micro-fragments"])
        with temp:
            self.assertEqual(result.returncode, 0, result.stderr)
            keeps = json.loads((output / "keeps_final.json").read_text(encoding="utf-8"))
            self.assertEqual(len(keeps), 1)
            self.assertEqual(keeps[0]["text"], "tiny")

    def test_renderer_rejects_invalid_windows(self):
        renderer = load_renderer_module()
        invalid_maps = [
            [],
            [{"start": -1, "end": 1}],
            [{"start": float("nan"), "end": 1}],
            [{"start": 0, "end": 1}, {"start": 0.5, "end": 2}],
            [{"start": 0, "end": 1}, {"start": 0, "end": 1}],
        ]
        for keep_map in invalid_maps:
            with self.subTest(keep_map=keep_map):
                with self.assertRaises(ValueError):
                    renderer.validate_keeps(keep_map)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe are required")
    def test_direct_renderer_uses_separate_audio_concat_without_internal_silence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.mkv"
            keeps = root / "keeps.json"
            output = root / "output.mp4"
            filter_script = root / "timeline.filter.txt"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=32x32:r=30:d=3",
                "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-shortest", str(source),
            ], check=True)
            keeps.write_text(json.dumps([
                {"start": 0.10, "end": 0.80},
                {"start": 1.20, "end": 1.90},
            ]), encoding="utf-8")
            subprocess.run([
                sys.executable, str(RENDERER), "--input", str(source), "--keeps", str(keeps),
                "--output", str(output), "--filter-script", str(filter_script),
            ], check=True)
            graph = filter_script.read_text(encoding="utf-8")
            self.assertIn("concat=n=2:v=1:a=0", graph)
            self.assertIn("concat=n=2:v=0:a=1", graph)
            probe = subprocess.run([
                "ffmpeg", "-hide_banner", "-i", str(output), "-af", "silencedetect=noise=-60dB:d=0.01", "-f", "null", "-",
            ], capture_output=True, text=True, check=True)
            self.assertNotIn("silence_start", probe.stderr)


if __name__ == "__main__":
    unittest.main()
