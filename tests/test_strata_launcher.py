# -*- coding: utf-8 -*-
"""Tests for strata_launcher.pyw.

Run with a Python that has tkinter (the GUI's runtime):
    python -m unittest discover -s tests -v

The pure tests do not start the real 35B engine and never touch the project's
config/ directory: settings, presets and logs are redirected to temp dirs.
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "strata_launcher.pyw"


def load_launcher():
    loader = importlib.machinery.SourceFileLoader("strata_launcher", str(LAUNCHER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


m = load_launcher()


def sample_settings(tmp):
    """Settings whose files exist, so warnings_for has no file errors."""
    tmp = pathlib.Path(tmp)
    model_dir = tmp / "models" / "qwen4-35b-a3b"
    model_dir.mkdir(parents=True, exist_ok=True)
    model = model_dir / "Qwen4-35B-A3B-Compact.strata"
    ple = tmp / "Qwen4-35B-A3B-PLE-Q4.gguf"
    mtp = tmp / "Qwen4-35B-A3B-MTP.strata"
    loop = tmp / "Qwen4-35B-A3B-Loop.safetensors"
    vision = tmp / "Qwen4-35B-A3B-Vision.strata"
    tok = tmp / "tokenizer"
    tok.mkdir(exist_ok=True)
    for p in (model, ple, mtp, loop, vision):
        p.write_bytes(b"placeholder")
    s = dict(m.DEFAULTS)
    s.update({"model": str(model), "ple": str(ple), "mtp_file": str(mtp),
              "loop_file": "", "tokenizer": str(tok), "mtp": False,
              "vision_file": str(vision)})
    return m.normalize_settings(s)


class SettingsTests(unittest.TestCase):
    def test_normalize_non_dict(self):
        s = m.normalize_settings(None)
        self.assertEqual(s["effort"], "high")
        self.assertIs(s["thinking"], True)
        self.assertEqual(set(s), set(m.DEFAULTS))
        self.assertEqual(m.normalize_settings(["bad"])["port"], "8080")

    def test_bool_strings_are_parsed(self):
        s = m.normalize_settings({"mtp": "false", "vision": "true", "lazy_load": "on",
                                  "api_monitor": 1, "open_browser": "0"})
        self.assertIs(s["mtp"], False)
        self.assertIs(s["vision"], True)
        self.assertIs(s["lazy_load"], True)
        self.assertIs(s["api_monitor"], True)
        self.assertIs(s["open_browser"], False)
        # A False boolean must stay a boolean when read back from config.json;
        # the old string "False" is truthy to Tk's BooleanVar and would turn
        # Vision on at the next launch.
        for raw in ({"vision": False}, {"vision": "False"}, {"vision": "0"}):
            self.assertIs(m.normalize_settings(raw)["vision"], False, raw)

    def test_unknown_keys_are_dropped(self):
        s = m.normalize_settings({"unknown": 1, "max_ctx": 16384})
        self.assertNotIn("unknown", s)
        self.assertEqual(s["max_ctx"], "16384")

    def test_drafting_selector_and_old_mtp_flag(self):
        self.assertEqual(m.normalize_settings({"mtp": True})["drafting"], "mtp")
        self.assertIs(m.normalize_settings({"mtp": True})["mtp"], True)
        self.assertEqual(m.normalize_settings({"mtp": False})["drafting"], "off")
        s = m.normalize_settings({"drafting": "dflash2"})
        self.assertEqual((s["drafting"], s["mtp"]), ("dflash2", True))
        s = m.normalize_settings({"drafting": "off", "mtp": True})
        self.assertEqual((s["drafting"], s["mtp"]), ("off", False))
        # Old preset on top of a DFlash2 config: mtp:false must turn drafting off.
        base = m.normalize_settings({"drafting": "dflash2"})
        s = m.normalize_settings({"mtp": False}, base=base)
        self.assertEqual((s["drafting"], s["mtp"]), ("off", False))

    def test_dflash2_pack_location(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_df2_"))
        try:
            model = tmp / "models" / "qwen4-35b-a3b" / "Qwen4-35B-A3B-Compact.strata"
            model.parent.mkdir(parents=True)
            model.write_bytes(b"x")
            ready, path = m.dflash2_pack_info(str(model))
            self.assertFalse(ready)
            self.assertEqual(path.parent, tmp / "dflash2")
            path.parent.mkdir(parents=True)
            with open(path, "wb") as f:
                f.truncate(21 * 1024 * 1024)
            ready, got = m.dflash2_pack_info(str(model))
            self.assertTrue(ready)
            self.assertEqual(got, path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_dflash2_pack_outside_standard_model_layout(self):
        """A model picked from an arbitrary folder checks beside that folder."""
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_df2_custom_"))
        old_root = m.MODEL_ROOT
        m.MODEL_ROOT = None
        try:
            model = tmp / "custom" / "Qwen4-35B-A3B-Compact.strata"
            model.parent.mkdir(parents=True)
            model.write_bytes(b"x")
            ready, path = m.dflash2_pack_info(str(model))
            self.assertFalse(ready)
            self.assertEqual(path.parent, tmp / "custom" / "dflash2")
            self.assertEqual(path.name, m.DFLASH2_PACK_NAMES[0])
        finally:
            m.MODEL_ROOT = old_root
            shutil.rmtree(tmp, ignore_errors=True)

    def test_effort_and_thinking_stay_consistent(self):
        cases = [
            ({"effort": "high", "thinking": False}, "off", False),
            ({"effort": "off", "thinking": True}, "off", False),
            ({"effort": "low", "thinking": True}, "low", True),
            ({"thinking": False}, "off", False),
            ({"effort": "off"}, "off", False),
            ({"effort": "bogus", "thinking": True}, "high", True),
        ]
        for raw, effort, thinking in cases:
            got = m.normalize_settings(raw)
            self.assertEqual((got["effort"], got["thinking"]), (effort, thinking), raw)

    def test_sanitize_preset(self):
        self.assertIsNone(m.sanitize_preset(None))
        self.assertIsNone(m.sanitize_preset([]))
        self.assertIsNone(m.sanitize_preset({}))
        self.assertIsNone(m.sanitize_preset({"nope": 1}))
        got = m.sanitize_preset({"max_ctx": 16384, "mtp": "false", "bad": 1,
                                 "device": ["not", "scalar"]})
        self.assertEqual(got, {"max_ctx": "16384", "mtp": False})
        got = m.sanitize_preset({"thinking": False, "effort": "high"})
        self.assertEqual((got["effort"], got["thinking"]), ("off", False))

    def test_preset_filename(self):
        self.assertEqual(m.preset_filename("我的 128K"), "我的 128K.json")
        for bad in ("", "  ", "a/b", "a\\b", "..", "CON", "abc.", "a:b", "a?b"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    m.preset_filename(bad)
        with self.assertRaises(ValueError):
            m.preset_filename("x" * 81)

    def test_model_name_from_path(self):
        self.assertEqual(m.model_name_for_path("models/Qwen4-35B-A3B-Compact.strata"),
                         "qwen4-35b-a3b-compact")
        self.assertEqual(m.model_name_for_path("models/Qwen4-35B-A3B-Balanced.strata"),
                         "qwen4-35b-a3b-balanced")
        self.assertEqual(m.model_name_for_path("models/Qwen4-35B-A3B-Ultra.strata"),
                         "qwen4-35b-a3b-ultra")
        self.assertEqual(m.model_name_for_path("models/other.strata"),
                         "qwen4-35b-a3b-compact")

    def test_gpu_list(self):
        self.assertEqual(m.parse_gpu_list(""), [])
        self.assertEqual(m.parse_gpu_list("0"), [0])
        self.assertEqual(m.parse_gpu_list(" 0, 2 "), [0, 2])
        self.assertEqual(m.parse_gpu_list("0，1"), [0, 1])
        for bad in ("a", "0,", "0,,1", "-1", "0,0", "1.5"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    m.parse_gpu_list(bad)
        self.assertEqual(m.gpu_config_value({"device": ""}), 0)
        self.assertEqual(m.gpu_config_value({"device": "1"}), 1)
        self.assertEqual(m.gpu_config_value({"device": "0,1"}), [0, 1])

    def test_normalize_state(self):
        self.assertEqual(m.normalize_state(None), {"bench": [], "hashes": {}})
        got = m.normalize_state({"bench": [{"at": "12:00"}, "junk", []],
                                 "hashes": {"a": "b", "c": 1}})
        self.assertEqual(got["bench"], [{"at": "12:00"}])
        self.assertEqual(got["hashes"], {"a": "b"})

    def test_tokens(self):
        self.assertEqual(m.to_int("", 8080), 8080)
        self.assertEqual(m.to_int(" 12 "), 12)
        self.assertEqual(m.to_int("-3"), -3)
        for bad in ("1.0", "abc", "1e3"):
            with self.assertRaises(ValueError):
                m.to_int(bad)
        self.assertEqual(m.to_float("1.5"), 1.5)
        self.assertEqual(m.to_float("", 2.0), 2.0)
        for bad in ("nan", "inf", "abc"):
            with self.assertRaises(ValueError):
                m.to_float(bad)


class PortabilityTests(unittest.TestCase):
    """Defaults must not point at the author's machine or a fixed drive."""

    @staticmethod
    def _defaults_in_subprocess(env_patch):
        env = dict(os.environ)
        env.pop("STRATA_MODEL_DIR", None)
        env.update(env_patch)
        code = (
            "import importlib.machinery, importlib.util, json\n"
            "loader = importlib.machinery.SourceFileLoader('strata_launcher_probe', %r)\n"
            "spec = importlib.util.spec_from_loader(loader.name, loader)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(mod)\n"
            "keys = ('model', 'ple', 'tokenizer', 'mtp_file', 'vision_file')\n"
            "print(json.dumps({k: mod.DEFAULTS[k] for k in keys}))\n"
        ) % str(LAUNCHER)
        result = subprocess.run([sys.executable, "-c", code], env=env,
                                capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise AssertionError("launcher probe failed: %s" % result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_no_fixed_model_paths(self):
        keys = ("model", "ple", "tokenizer", "mtp_file", "vision_file")
        self.assertEqual(self._defaults_in_subprocess({}), {k: "" for k in keys})

    def test_optional_model_root_env_prefills_defaults(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_root_"))
        try:
            got = self._defaults_in_subprocess({"STRATA_MODEL_DIR": str(tmp)})
            base = tmp / "models" / "qwen4-35b-a3b"
            self.assertEqual(got["model"], str(base / "Qwen4-35B-A3B-Compact.strata"))
            self.assertEqual(got["ple"], str(base / "Qwen4-35B-A3B-PLE-Q4.gguf"))
            self.assertEqual(got["mtp_file"], str(base / "Qwen4-35B-A3B-MTP.strata"))
            self.assertEqual(got["vision_file"], str(base / "Qwen4-35B-A3B-Vision.strata"))
            self.assertEqual(got["tokenizer"],
                             str(tmp / "packs" / "qwen4-35b-a3b-compact" / "tokenizer"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="strata_cfg_")
        self.s = sample_settings(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_args_only_supported_explicit_items(self):
        args = m.build_args(self.s)
        joined = " ".join(args)
        self.assertIn("--model", args)
        self.assertIn("--ple-gguf", args)
        self.assertIn("--max-ctx", args)
        self.assertIn("--kv", args)
        self.assertIn("--vram-reserve", args)
        self.assertNotIn("--device", args)
        self.assertNotIn("--prefill", joined)
        self.assertNotIn("--ple-io", joined)
        self.assertNotIn("--spec-min-p", joined)
        self.assertNotIn("--mtp", args)
        self.assertNotIn("--loop-adapter", args)
        self.assertNotIn("--parallel", args)

    def test_optional_args_are_omitted_when_blank(self):
        s = dict(self.s)
        s.update({"max_ctx": "", "kv": "", "vram_reserve": "", "ram_reserve": "",
                  "device": ""})
        args = m.build_args(m.normalize_settings(s))
        self.assertNotIn("--max-ctx", args)
        self.assertNotIn("--kv", args)
        self.assertNotIn("--vram-reserve", args)
        self.assertNotIn("--ram-reserve-mib", args)

    def test_mtp_config_and_args(self):
        s = dict(self.s)
        s.update({"drafting": "mtp", "spec": "3"})
        s = m.normalize_settings(s)
        args = m.build_args(s)
        self.assertEqual(args.count("--mtp"), 1)
        self.assertEqual(args[args.index("--spec") + 1], "3")
        cfg = m.build_run_config(s)
        self.assertIs(cfg["mtp"], True)
        self.assertEqual(cfg["qwen4_mtp"], s["mtp_file"])
        self.assertEqual(cfg["qwen4_mtp_mode"], "on")
        self.assertFalse(cfg["qwen4_loop"] if "qwen4_loop" in cfg else False)
        # A blank K still sends the official .strata default 2.
        s_blank = m.normalize_settings({**s, "spec": ""})
        args_blank = m.build_args(s_blank)
        self.assertEqual(args_blank[args_blank.index("--spec") + 1], "2")

    def test_vision_args_and_no_vision_section(self):
        s = m.normalize_settings({**self.s, "vision": True, "vision_device": "cpu",
                                  "vision_max_pixels": "1000000"})
        args = m.build_args(s)
        self.assertEqual(args[args.index("--vision") + 1], s["vision_file"])
        self.assertEqual(args[args.index("--vision-device") + 1], "cpu")
        self.assertEqual(args[args.index("--vision-max-pixels") + 1], "1000000")
        cfg = m.build_run_config(s)
        # q4-lite reads pictures via --vision FILE; an external "vision"
        # section is the main/GGUF route and must not be written here.
        self.assertNotIn("vision", cfg)
        s_auto = m.normalize_settings({**self.s, "vision": True, "vision_device": "auto"})
        self.assertNotIn("--vision-device", m.build_args(s_auto))
        s_off = m.normalize_settings({**self.s, "vision": False})
        self.assertNotIn("--vision", m.build_args(s_off))

    def test_dflash2_uses_selector_not_raw_mtp_args(self):
        s = m.normalize_settings({**self.s, "drafting": "dflash2"})
        args = m.build_args(s)
        self.assertNotIn("--mtp", args)
        self.assertNotIn("--spec", args)
        self.assertNotIn("--draft", args)
        cfg = m.build_run_config(s)
        self.assertEqual(cfg["drafting"], "dflash2")
        self.assertIs(cfg["mtp"], True)
        self.assertEqual(cfg["qwen4_mtp"], s["mtp_file"])
        self.assertEqual(cfg["qwen4_mtp_mode"], "on")

    def test_first_batch_server_config(self):
        s = m.normalize_settings({**self.s, "reasoning_budget_tokens": "128",
                                  "idle_unload_s": "60", "temperature": "0.6",
                                  "top_p": "0.9", "top_k": "40", "min_p": "0.05"})
        cfg = m.build_run_config(s)
        self.assertEqual(cfg["reasoning_budget_tokens"], 128)
        self.assertEqual(cfg["idle_unload_s"], 60.0)
        self.assertEqual(cfg["sampling"], {"temperature": 0.6, "top_p": 0.9,
                                           "top_k": 40, "min_p": 0.05})
        s_blank = m.normalize_settings(self.s)
        cfg_blank = m.build_run_config(s_blank)
        for key in ("reasoning_budget_tokens", "idle_unload_s", "sampling"):
            self.assertNotIn(key, cfg_blank)

    def test_loop_config_key_and_args(self):
        s = dict(self.s)
        s["loop_file"] = s["mtp_file"]  # any existing file is enough for config shape
        s = m.normalize_settings(s)
        cfg = m.build_run_config(s)
        self.assertEqual(cfg["qwen4_loop"], s["loop_file"])
        self.assertEqual(cfg["args"].count("--loop-adapter"), 1)
        self.assertEqual(cfg["args"][cfg["args"].index("--loop-passes") + 1], "2")

    def test_parallel_and_gpu_in_config(self):
        s = dict(self.s)
        s.update({"parallel": "4", "device": "0,1"})
        s = m.normalize_settings(s)
        cfg = m.build_run_config(s)
        self.assertEqual(cfg["gpu"], [0, 1])
        self.assertEqual(cfg["args"][cfg["args"].index("--parallel") + 1], "4")
        self.assertNotIn("--device", cfg["args"])
        self.assertEqual(m.build_run_config(dict(self.s, device="1"))["gpu"], 1)

    def test_open_browser_needs_cli_open(self):
        s_off = dict(self.s, open_browser=False)
        s_on = dict(self.s, open_browser=True)
        self.assertNotIn("--open", m.build_server_command(s_off, "x.json"))
        self.assertIn("--open", m.build_server_command(s_on, "x.json"))
        self.assertIs(m.build_run_config(s_on).get("open_browser"), True)
        self.assertNotIn("open_browser", m.build_run_config(s_off))
        cmd = m.build_server_command(s_on, "x.json")
        self.assertEqual(cmd[cmd.index("--engine") + 1], "strata")
        self.assertEqual(cmd[cmd.index("--config") + 1], "x.json")

    def test_effort_thinking_written_consistently(self):
        for raw, effort, think in (({"effort": "high", "thinking": False}, "off", "off"),
                                   ({"effort": "low", "thinking": True}, "low", "on"),
                                   ({"thinking": False}, "off", "off")):
            s = m.normalize_settings({**self.s, **raw})
            cfg = m.build_run_config(s)
            self.assertEqual(cfg["effort"], effort)
            self.assertEqual(cfg["thinking"], think)
            self.assertEqual(cfg["ui_thinking_written"], think)

    def test_server_options_in_run_config(self):
        s = m.normalize_settings({**self.s, "lazy_load": True,
                                  "engine_silence_s": "30", "api_monitor": True})
        cfg = m.build_run_config(s)
        self.assertIs(cfg["lazy_load"], True)
        self.assertEqual(cfg["engine_silence_s"], 30)
        self.assertIs(cfg["api_monitor"], True)
        self.assertEqual(cfg["model_name"], "qwen4-35b-a3b-compact")
        self.assertEqual(cfg["arch"], "qwen4exp_q4_lite")
        self.assertEqual(cfg["exe"], "component:strata-q4-lite/strata-q4-lite")
        self.assertEqual(cfg["drafting"], "off")


class WarningsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="strata_warn_")
        self.s = sample_settings(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def bad(self, s):
        return [t for lv, t in m.warnings_for(s) if lv == "bad"]

    def test_default_temp_settings_are_startable(self):
        self.assertEqual(self.bad(self.s), [])

    def test_invalid_numbers_never_raise(self):
        for key, value in (("max_ctx", "abc"), ("vram_reserve", "x"),
                           ("ram_reserve", "1.5"), ("port", "nope"),
                           ("parallel", "two"), ("engine_silence_s", "x"),
                           ("spec", "x")):
            s = dict(self.s)
            s[key] = value
            if key == "spec":
                s["drafting"] = "mtp"
            with self.subTest(key=key):
                warns = m.warnings_for(s)
                self.assertTrue([t for lv, t in warns if lv == "bad"], (key, warns))

    def test_range_checks(self):
        cases = [
            ({"port": "0"}, True), ({"port": "65536"}, True), ({"port": "65535"}, False),
            ({"parallel": "0"}, True), ({"parallel": "65"}, True), ({"parallel": "64"}, False),
            ({"max_ctx": "1048577"}, True), ({"max_ctx": "1048576"}, False),
            ({"vram_reserve": "-1"}, True), ({"vram_reserve": "0"}, False),
            ({"engine_silence_s": "-1"}, True), ({"engine_silence_s": "0"}, False),
            ({"spec": "9", "drafting": "mtp"}, True), ({"spec": "8", "drafting": "mtp"}, False),
        ]
        for patch, has_bad in cases:
            with self.subTest(patch=patch):
                s = dict(self.s)
                s.update(patch)
                self.assertEqual(bool(self.bad(s)), has_bad, self.bad(s))

    def test_context_warnings_not_blocking_until_1m(self):
        levels = lambda value: [lv for lv, _ in m.warnings_for(dict(self.s, max_ctx=value))]
        self.assertNotIn("bad", levels("262144"))
        self.assertNotIn("bad", levels("1048576"))
        self.assertIn("warn", levels("262144"))
        self.assertIn("warn", levels("131073"))
        self.assertIn("bad", levels("1048577"))

    def test_blank_and_missing_files(self):
        s = dict(self.s, model="", ple="", tokenizer="")
        bad = self.bad(s)
        self.assertEqual(len([t for t in bad if "未设置" in t]), 3)
        s = dict(self.s, model=str(pathlib.Path(self.tmp.name) / "missing.strata"))
        self.assertTrue([t for t in self.bad(s) if "模型文件不存在" in t])
        s = dict(self.s, drafting="mtp", mtp_file=str(pathlib.Path(self.tmp.name) / "nope"))
        self.assertTrue([t for t in self.bad(s) if "MTP 文件不存在" in t])
        s = dict(self.s, loop_file=str(pathlib.Path(self.tmp.name) / "nope"))
        self.assertTrue([t for t in self.bad(s) if "Loop 文件不存在" in t])

    def test_first_batch_field_ranges(self):
        cases = [
            ({"reasoning_budget_tokens": "-1"}, True),
            ({"reasoning_budget_tokens": "abc"}, True),
            ({"reasoning_budget_tokens": "0"}, False),
            ({"idle_unload_s": "-1"}, True),
            ({"idle_unload_s": "abc"}, True),
            ({"idle_unload_s": "0"}, False),
            ({"temperature": "-0.1"}, True),
            ({"temperature": "0"}, False),
            ({"top_p": "0"}, True), ({"top_p": "1.1"}, True), ({"top_p": "1"}, False),
            ({"top_k": "0"}, True), ({"top_k": "65"}, True), ({"top_k": "64"}, False),
            ({"min_p": "-0.1"}, True), ({"min_p": "1.1"}, True), ({"min_p": "0"}, False),
        ]
        for patch, has_bad in cases:
            with self.subTest(patch=patch):
                s = dict(self.s, **patch)
                self.assertEqual(bool(self.bad(s)), has_bad, self.bad(s))

    def test_vision_warnings(self):
        s = dict(self.s, vision=True)
        self.assertEqual(self.bad(s), [])
        self.assertTrue(any("/health" in t for _, t in m.warnings_for(s)))
        s_missing = dict(self.s, vision=True, vision_file=str(pathlib.Path(self.tmp.name) / "no-vision"))
        self.assertTrue([t for t in self.bad(s_missing) if "Vision 文件不存在" in t])
        s_off = dict(self.s, vision=False, vision_file=str(pathlib.Path(self.tmp.name) / "no-vision"))
        self.assertEqual(self.bad(s_off), [])
        self.assertTrue(self.bad(dict(self.s, vision=True, vision_max_pixels="0")))

    def test_dflash2_warnings_and_pack_detection(self):
        s = dict(self.s, drafting="dflash2")
        warns = m.warnings_for(s)
        self.assertEqual([t for t in self.bad(s)], [])
        self.assertTrue(any("DFlash2 草稿包尚未找到" in t for _, t in warns))
        # Once a plausible pack file exists, the missing-pack warning goes away.
        ready, path = m.dflash2_pack_info(s["model"])
        self.assertFalse(ready)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            f.truncate(21 * 1024 * 1024)
        try:
            warns = m.warnings_for(s)
            self.assertTrue(any("已检测到 DFlash2 草稿包" in t for _, t in warns))
            self.assertFalse(any("尚未找到" in t for _, t in warns))
        finally:
            path.unlink(missing_ok=True)
        # parallel > 1 makes the server fall back to MTP; Loop overrides it.
        text = "\n".join(t for _, t in m.warnings_for(dict(s, parallel="2")))
        self.assertIn("DFlash2 不支持多请求", text)
        text = "\n".join(t for _, t in m.warnings_for(dict(s, loop_file=s["mtp_file"])))
        self.assertIn("关闭 MTP", text)
        # MTP missing must not block DFlash2: without a pack it falls back to plain decode.
        s2 = dict(s, mtp_file=str(pathlib.Path(self.tmp.name) / "no-mtp"))
        self.assertEqual(self.bad(s2), [])

    def test_invalid_enums(self):
        self.assertTrue(self.bad(dict(self.s, kv="bogus")))
        self.assertTrue(self.bad(dict(self.s, device="0,0")))
        # An invalid effort in a hand-edited config is normalized to the default.
        self.assertEqual(m.normalize_settings({**self.s, "effort": "bogus"})["effort"], "high")

    def test_loop_mtp_parallel_interactions(self):
        s = dict(self.s, loop_file=self.s["mtp_file"], drafting="mtp", parallel="2")
        warns = m.warnings_for(s)
        text = "\n".join(t for _, t in warns)
        self.assertIn("Loop 开启时", text)
        self.assertIn("--parallel", text)
        self.assertIn("关闭 MTP", text)
        # MTP is disabled by Loop, so it must not be blocked for MTP-only limits.
        s2 = dict(s, spec="9")
        self.assertEqual([t for t in self.bad(s2) if "草稿数" in t], ["草稿数 9 超过引擎支持的 8。"])

    def test_warnings_normalize_inconsistent_effort(self):
        raw = dict(self.s, effort="high", thinking=False)
        normalized = m.normalize_settings(raw)
        self.assertEqual((normalized["effort"], normalized["thinking"]), ("off", False))
        warns = m.warnings_for(raw)
        self.assertEqual(self.bad(dict(raw)), [])
        self.assertFalse(any("思考" in t for _, t in warns))


class LogParsingTests(unittest.TestCase):
    SAMPLE = (
        "[strata] 2026-12-15 00:00:00 engine started: exe --serve --max-ctx 131072 --vram-reserve 1536\n"
        "q4lite: mixers state arena 368.7 MiB for 1 slot(s)\n"
        "q4lite tier: 2632 of 8189 MiB of experts on the card (25.6 % of the experts), the rest in pinned RAM; floor 1536 MiB, 4.1 s\n"
        "experts: 2619 in VRAM (2.57 GiB), 7621 in pinned host memory (5.43 GiB), ranked by STRP profile; card free before 4.07 GiB (elastic)\n"
        "kv: 0.12 of 1.29 GiB mapped under 40 pools (virtual, grows with the context)\n"
        "q4lite: trunk 2.11 GiB, experts 8.00 GiB, 40 layers, load 1.3 s, packed S8 copies 0.00 GiB, embed_tokens on the host\n"
        "PLE table: stays on the drive (10.7 GiB needs more than the 6.6 GiB of the RAM budget left after the experts)\n"
        "MTP: weights 203.4 MiB (fp32), experts 254 MiB, scratch + KV 249 MiB, load 0.6 s\n"
        "[strata] 2026-12-15 00:10:00 engine started: exe --serve --max-ctx 131072 --vram-reserve 640\n"
        "q4lite: mixers state arena 369.2 MiB for 1 slot(s)\n"
        "q4lite tier: 3528 of 8189 MiB of experts on the card (35.7 % of the experts), the rest in pinned RAM; floor 640 MiB, 5.7 s\n"
        "experts: 3659 in VRAM (3.44 GiB), 6581 in pinned host memory (4.55 GiB), ranked by STRP profile; card free before 4.07 GiB (elastic)\n"
        "kv: 0.12 of 1.29 GiB mapped under 40 pools (virtual, grows with the context)\n"
        "q4lite: trunk 2.11 GiB, experts 8.00 GiB, 40 layers, load 1.4 s, packed S8 copies 0.00 GiB, embed_tokens on the host\n"
        "PLE table: stays on the drive (10.7 GiB needs more than the 6.4 GiB of the RAM budget left after the experts)\n"
    )

    def test_latest_start_block_wins(self):
        got = m.parse_engine_log(self.SAMPLE)
        self.assertEqual(got["floor"], 640.0)
        self.assertEqual(got["arena"], 369.2)
        self.assertEqual(got["vram_n"], 3659.0)
        self.assertEqual(got["ram_n"], 6581.0)
        self.assertEqual(got["kv_max"], 1.29)
        self.assertEqual(got["ple_have"], 6.4)
        self.assertEqual(got["trunk"], 2.11)
        self.assertEqual(got["experts_total"], 8.0)
        self.assertIn("--vram-reserve 640", got["argv"])
        self.assertNotIn("--mtp", got["argv"])

    def test_mtp_line_and_no_marker(self):
        got = m.parse_engine_log(self.SAMPLE.split("[strata] 2026-12-15 00:10:00")[0])
        self.assertEqual(got["floor"], 1536.0)
        self.assertEqual((got["mtp_w"], got["mtp_e"], got["mtp_s"]), (203.4, 254.0, 249.0))
        self.assertEqual(m.parse_engine_log("no log here"), {})
        self.assertEqual(m.parse_engine_log(None), {})


class PresetFileTests(unittest.TestCase):
    def test_preset_round_trip_helpers(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_preset_"))
        try:
            path = tmp / m.preset_filename("测试")
            raw = {"max_ctx": "32768", "kv": "int8", "mtp": False, "junk": 1}
            m.atomic_write(path, m.sanitize_preset(raw))
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["max_ctx"], "32768")
            self.assertNotIn("junk", loaded)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class PortTests(unittest.TestCase):
    def test_port_in_use(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            self.assertTrue(m.port_in_use(port))
        finally:
            srv.close()
        # A just-closed listening socket should be free; retry briefly for TIME_WAIT
        for _ in range(20):
            if not m.port_in_use(port):
                break
            time.sleep(0.05)
        self.assertFalse(m.port_in_use(port))


@unittest.skipUnless(os.name == "nt", "process-tree test uses Windows taskkill")
class EngineTreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_tree_"))
        self.old = {k: getattr(m, k) for k in
                    ("STRATA_PY", "SERVER_PY", "RUN_CONFIG_PATH", "LOG_DIR")}
        self.pids_file = self.tmp / "pids.json"
        fake = self.tmp / "fake_server.py"
        fake.write_text(
            "import json, os, pathlib, subprocess, sys, time\n"
            "tmp = pathlib.Path(%r)\n"
            "tmp.joinpath('argv.json').write_text(json.dumps(sys.argv[1:]), encoding='utf-8')\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "tmp.joinpath('pids.json').write_text(json.dumps({'parent': os.getpid(), 'child': child.pid}))\n"
            "time.sleep(120)\n" % str(self.tmp),
            encoding="utf-8")
        m.STRATA_PY = pathlib.Path(sys.executable)
        m.SERVER_PY = fake
        m.RUN_CONFIG_PATH = self.tmp / "run-config.json"
        m.LOG_DIR = self.tmp / "logs"

    def tearDown(self):
        for k, v in self.old.items():
            setattr(m, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _alive(self, pid):
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                           capture_output=True, text=True)
        return str(pid) in r.stdout

    def test_start_command_and_full_tree_stop(self):
        s = m.normalize_settings({**m.DEFAULTS, "open_browser": True,
                                  "port": "18099"})
        eng = m.Engine(lambda line: None)
        eng.start(s)
        try:
            for _ in range(100):
                if self.pids_file.is_file():
                    break
                time.sleep(0.05)
            self.assertTrue(self.pids_file.is_file(), "fake server did not start")
            pids = json.loads(self.pids_file.read_text(encoding="utf-8"))
            self.assertTrue(self._alive(pids["parent"]))
            self.assertTrue(self._alive(pids["child"]))
            argv = json.loads((self.tmp / "argv.json").read_text(encoding="utf-8"))
            self.assertIn("--open", argv)
            self.assertIn("--engine", argv)
            self.assertEqual(argv[argv.index("--port") + 1], "18099")
            with self.assertRaises(RuntimeError):
                eng.start(s)
        finally:
            t0 = time.time()
            eng.stop()
            self.assertLess(time.time() - t0, 15, "stop took too long")
        time.sleep(0.3)
        self.assertFalse(eng.alive())
        self.assertFalse(self._alive(pids["parent"]), "server parent still alive")
        self.assertFalse(self._alive(pids["child"]), "engine child was orphaned")
        self.assertEqual(json.loads(m.RUN_CONFIG_PATH.read_text(encoding="utf-8"))["gpu"], 0)


class TkSmokeTests(unittest.TestCase):
    def test_app_build_and_callbacks(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as e:  # pragma: no cover - no display/tkinter
            self.skipTest("tkinter/display unavailable: %s" % e)
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="strata_tk_"))
        old = {k: getattr(m, k) for k in
               ("CONFIG_DIR", "CONFIG_PATH", "PRESET_DIR", "LOG_DIR", "STATE_PATH", "RUN_CONFIG_PATH")}
        try:
            m.CONFIG_DIR = tmp
            m.CONFIG_PATH = tmp / "config.json"
            m.PRESET_DIR = tmp / "presets"
            m.LOG_DIR = tmp / "logs"
            m.STATE_PATH = tmp / "state.json"
            m.RUN_CONFIG_PATH = tmp / "run-config.json"
            s = m.normalize_settings({**m.DEFAULTS, "model": "", "ple": "",
                                      "tokenizer": "", "mtp_file": "", "max_ctx": "abc"})
            m.CONFIG_PATH.write_text(json.dumps(s), encoding="utf-8")
            m.PRESET_DIR.mkdir(parents=True)
            (m.PRESET_DIR / "existing.json").write_text(
                json.dumps({"max_ctx": "16384", "kv": "int8"}), encoding="utf-8")
            root.withdraw()
            app = m.App(root)
            root.update()
            # "mtp" is the legacy fallback flag derived from the "drafting" selector.
            self.assertEqual(len(app.vars), len(m.DEFAULTS) - 1)
            # Existing presets must be rendered at startup.
            self.assertTrue(app.preset_box.winfo_children())
            # Invalid input must update warnings without raising.
            app.vars["max_ctx"].set("abc")
            root.update()
            self.assertTrue(any(lv == "bad" for lv, _ in m.warnings_for(app.settings)))
            app.vars["max_ctx"].set("131072")
            root.update()
            # Effort <-> thinking linkage.
            app.vars["thinking"].set(False)
            app._on_thinking_toggle()
            root.update()
            self.assertEqual((app.settings["effort"], app.settings["thinking"]), ("off", False))
            app.vars["effort"].set("high")
            app._on_effort_change()
            root.update()
            self.assertEqual((app.settings["effort"], app.settings["thinking"]), ("high", True))
            # Applying a partial preset keeps other settings.
            app.vars["port"].set("18098")
            app._apply_preset({"max_ctx": "16384", "kv": "int8"}, "test")
            root.update()
            self.assertEqual(app.settings["max_ctx"], "16384")
            self.assertEqual(app.settings["port"], "18098")
            # Drafting selector and backward compatibility with old mtp presets.
            app._apply_preset({"drafting": "dflash2"}, "df2")
            root.update()
            self.assertEqual((app.settings["drafting"], app.settings["mtp"]), ("dflash2", True))
            self.assertEqual(app.vars["drafting"].get(), "dflash2")
            app._apply_preset({"mtp": True}, "old mtp")
            root.update()
            self.assertEqual((app.settings["drafting"], app.settings["mtp"]), ("mtp", True))
            self.assertEqual(app.vars["drafting"].get(), "mtp")
            app._apply_preset({"mtp": False}, "old off")
            root.update()
            self.assertEqual((app.settings["drafting"], app.settings["mtp"]), ("off", False))
            # New first-batch fields are wired and reflected in the preview.
            app.vars["vision"].set(True)
            app._changed()
            root.update()
            self.assertIn("--vision", app.preview.get("1.0", "end-1c"))
            self.assertIs(app.settings["vision"], True)
            self.assertIs(json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))["vision"], True)
            self.assertTrue(app.lbl_dflash.cget("text"))
            app.vars["vision"].set(False)
            app._changed()
            root.update()
            self.assertIs(app.settings["vision"], False)
            self.assertIs(json.loads(m.CONFIG_PATH.read_text(encoding="utf-8"))["vision"], False)
            app.vars["temperature"].set("0.7")
            app._changed()
            root.update()
            self.assertEqual(app.settings["temperature"], "0.7")
            # Engine log view must refresh when the file changes.
            app.src.set("engine")
            app._refilter()
            m.LOG_DIR.mkdir(parents=True, exist_ok=True)
            (m.LOG_DIR / "engine.log").write_text("first line\n", encoding="utf-8")
            app._sync_engine_log()
            self.assertIn("first line", app.console.get("1.0", "end"))
            # Clearing the engine view must survive a filter refresh (read from
            # the cleared offset, not from the start of the file again).
            app._clear_log()
            app.filter_var.set("x")
            root.update()
            self.assertNotIn("first line", app.console.get("1.0", "end"))
            app.filter_var.set("")
            root.update()
            # One bad event must not stop the queue loop: the following event
            # is still handled after the malformed state event raises.
            app.src.set("server")
            app.q.put(("state", (app.run_token, {"state": "run", "vram": {"trunk": "bad"}})))
            app.q.put(("log", "AFTER-BAD-EVENT"))
            app._drain()
            root.update()
            self.assertIn("AFTER-BAD-EVENT", app.console.get("1.0", "end"))
            # Idle stop / close should not try to kill anything or raise.
            app._close()
        finally:
            for k, v in old.items():
                setattr(m, k, v)
            try:
                root.destroy()
            except Exception:
                pass
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
