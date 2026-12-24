"""Regression tests. Run with: python -m unittest discover tests

Uses a temporary HOME, so the real log and settings are never touched.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from unittest import mock

HOME = tempfile.mkdtemp(prefix="hamlog-test-")
os.environ.update(
    HOME=HOME, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYGAME_HIDE_SUPPORT_PROMPT="1"
)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv = ["main.py", "--dev"]

import pygame

import config_manager
import export_utils
import logger
import lookup_utils
import main
import power
import ui_components
from paths import data_path, resolve_data_path

LOG = data_path("logs", "hamputer_adif_log.adi")
HEADER = "Test\n<EOH>\n"


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


def record(call, date="20260101", time_on="1200"):
    return (
        f"<CALL:{len(call)}>{call} <RST_SENT:2>59 <RST_RCVD:2>59 <QSO_DATE:8>{date} "
        f"<TIME_ON:4>{time_on} <BAND:2>2m <MODE:2>FM <FREQ:7>145.500 <EOR>\n"
    )


class HamLogTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(data_path(), ignore_errors=True)
        os.makedirs(data_path("logs"))
        os.makedirs(data_path("config"))
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def write(self, content, path=LOG):
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())
        return path

    def calls(self, path=LOG):
        return [r.fields["CALL"] for r in logger.load_records(path)]


class DataTest(HamLogTest):
    def test_multi_line_foreign_adif(self):
        self.write(
            "Foreign\n<eoh>\n<call:5>DL1AA\n<qso_date:8:D>20260102 <time_on:4>1000\n<eor>\n"
            "<call:5>DL2BB\n<qso_date:8:D>20260101 <time_on:4>0900\n<comment:3>a<b\n<eor>\n"
        )
        logger.ADIFLogger({"logfile": LOG}).log_qso(
            "DL3CC", "59", "59", "2m", "FM", "145.5", datetime(2026, 1, 3, 12, 0)
        )
        self.assertEqual(self.calls(), ["DL2BB", "DL1AA", "DL3CC"])
        first, second, _ = logger.load_records(LOG)
        self.assertEqual(first.fields["COMMENT"], "a<b")

        self.assertTrue(logger.delete_qso_record(LOG, second))
        self.assertEqual(self.calls(), ["DL2BB", "DL3CC"])
        self.assertNotIn("20260102", open(LOG).read())

    def test_records_without_line_break_or_eor(self):
        one = record("DL1AA").strip()
        self.write(HEADER + one + "\\n" + record("DL2BB").replace("<EOR>\n", "") + record("DL3CC"))
        self.assertEqual(self.calls(), ["DL1AA", "DL2BB", "DL3CC"])

    def test_lengths_counted_in_bytes(self):
        self.write(HEADER + "<CALL:5>DL1AA<NAME:7>Jürgen<BAND:2>2m<EOR>\n")
        fields = logger.load_records(LOG)[0].fields
        self.assertEqual((fields["NAME"], fields["BAND"]), ("Jürgen", "2m"))

    def test_latin1_log_keeps_umlauts(self):
        self.write(HEADER.encode() + "<CALL:5>DL1AA <NAME:6>Jürgen <EOR>\n".encode("latin-1"))
        logger.ADIFLogger({"logfile": LOG}).log_qso("DL2BB", "59", "59", "2m", "FM")
        self.assertIn("Jürgen", open(LOG, encoding="utf-8").read())

    def test_unreadable_log_is_not_overwritten(self):
        self.write(HEADER + record("DL1AA"))
        with mock.patch("builtins.open", side_effect=PermissionError), self.assertRaises(OSError):
            logger.ADIFLogger({"logfile": LOG}).log_qso("DL2BB", "59", "59", "2m", "FM")
        self.assertEqual(self.calls(), ["DL1AA"])

    def test_export(self):
        self.write(HEADER + record("DL1AA") + record("DL2BB", "20260102"))
        config_manager.save_user_config({"station_callsign": "DN9GRK/P"})
        filename, _ = export_utils.export_by_date_adif(LOG, datetime(2026, 1, 1))
        self.assertEqual(filename, data_path("logs", "DN9GRK_P-2026-01-01.adi"))
        self.assertEqual(self.calls(filename), ["DL1AA"])

    def test_export_never_overwrites_active_log(self):
        config_manager.save_user_config({"station_callsign": "DN9GRK"})
        log = self.write(
            HEADER + record("DL1AA") + record("DL2BB", "20260102"),
            data_path("logs", "DN9GRK-2026-01-01.adi"),
        )
        filename, _ = export_utils.export_by_date_adif(log, datetime(2026, 1, 1))
        self.assertNotEqual(filename, log)
        self.assertEqual(self.calls(log), ["DL1AA", "DL2BB"])

    def test_config(self):
        config_manager.save_user_config({"theme_box": "1,2,3", "qrz_password": "a&b"})
        config = config_manager.load_user_config()
        self.assertEqual((config["theme_box"], config["qrz_password"]), ("1,2,3", "a&b"))
        for path in (config_manager.USER_CONFIG_FILE, config_manager.KEY_FILE):
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        os.remove(config_manager.KEY_FILE)
        self.assertEqual(config_manager.load_user_config()["qrz_password"], "")

    def test_session_from_before_0_1_2(self):
        self.write("freq=7.1\nmode=USB\nstx_string=\n", config_manager.APP_STATE_FILE)
        state = config_manager.load_app_state()
        self.assertEqual((state["freq"], state["mode"], state["stx_string"]), ("7.1", "USB", "001"))

    def test_logfile_path(self):
        self.assertEqual(resolve_data_path("  "), LOG)
        self.assertEqual(resolve_data_path("~/x.adi"), os.path.join(HOME, "x.adi"))

    def test_lookup_urls_are_quoted(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError) as urlopen:
            lookup_utils._get_qrz_session_key("me", "a&b;c#d e")
            lookup_utils.lookup_callsign_hamdb("DL1AA/P")
        urls = [call.args[0].full_url for call in urlopen.call_args_list]
        self.assertTrue(urls[0].endswith("username=me;password=a%26b%3Bc%23d%20e"))
        self.assertIn("/v1/DL1AA%2FP/json/", urls[1])

    def test_bands(self):
        expected = {"3,9": "80m", "5.3515": "60m", "70.2": "4m", "1296.2": "23cm", "27": "N/A", "": "N/A"}
        self.assertEqual({f: logger.get_band_from_freq(f) for f in expected}, expected)

    def test_modes_are_stored_as_adif_modes(self):
        app = [mode for modes in ui_components.ModeSelector.MODES.values() for mode in modes]
        for mode in app:
            logger.ADIFLogger({"logfile": LOG}).log_qso("DL1AA", "59", "59", "2m", mode)
            fields = logger.load_records(LOG)[-1].fields
            self.assertEqual(logger.mode_name(fields), mode)
            self.assertIn(
                fields["MODE"],
                {"AM", "CW", "DIGITALVOICE", "FM", "FT8", "JT65", "JT9", "MFSK", "PSK", "RTTY", "SSB", "SSTV"},
            )
            os.remove(LOG)

    def test_log_from_before_0_1_2(self):
        old = {"USB": "SSB", "FT4": "MFSK", "NFM": "FM", "DMR": "DIGITALVOICE", "FM": "FM"}
        lines = [
            record(f"DL{i}AA", time_on=f"120{i}").replace("<MODE:2>FM", f"<MODE:{len(m)}>{m}")
            for i, m in enumerate(old)
        ]
        self.write(HEADER + "".join(lines))

        records = logger.load_records(LOG)
        self.assertEqual([logger.mode_name(r.fields) for r in records], list(old))
        self.assertIn(("2m", "SSB"), logger.worked_calls(logger.load_records(LOG))["DL0AA"])

        # Logging a new QSO leaves the old records alone, the export converts them
        logger.ADIFLogger({"logfile": LOG}).log_qso(
            "DL9ZZ", "59", "59", "20m", "LSB", "14.2", datetime(2026, 1, 1, 13, 0)
        )
        self.assertTrue(open(LOG).read().startswith(HEADER + "".join(lines)))
        filename, _ = export_utils.export_by_date_adif(LOG, datetime(2026, 1, 1))
        exported = logger.load_records(filename)
        self.assertEqual([r.fields["MODE"] for r in exported], [*old.values(), "SSB"])
        self.assertEqual([logger.mode_name(r.fields) for r in exported], [*old, "LSB"])

    def test_foreign_submode_is_kept(self):
        line = "<CALL:5>DL1AA <QSO_DATE:8>20260101 <MODE:6>OLIVIA <SUBMODE:12>OLIVIA 4/125 <EOR>"
        self.write(HEADER + line + "\n")
        fields = logger.load_records(LOG)[0].fields
        self.assertEqual(logger.mode_name(fields), "OLIVIA 4/125")
        self.assertIs(logger.normalize_mode(fields), fields)

    def test_step_datetime(self):
        step = ui_components.step_datetime
        self.assertEqual(step(datetime(2026, 1, 31), "month", 1), datetime(2026, 2, 28))
        self.assertEqual(step(datetime(2026, 1, 1), "day", -1), datetime(2026, 1, 31))
        self.assertEqual(step(datetime(2026, 1, 1, 0, 59), "minute", 1), datetime(2026, 1, 1, 0, 0))
        selector = ui_components.DateSelector(datetime(2026, 1, 1), None, None, None)
        selector.handle_event(mock.Mock(key=pygame.K_UP))
        self.assertEqual(selector.dt.year, 2027)


class PowerTest(HamLogTest):
    def setUp(self):
        super().setUp()
        self.level = self.write("90", data_path("brightness"))
        patcher = mock.patch("power.BACKLIGHT", self.level)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.backlight = power.Backlight(0)
        self.backlight.set_timeout("60")

    def brightness(self):
        return int(open(self.level).read())

    def test_dims_turns_off_and_wakes(self):
        light = self.backlight
        self.assertEqual(light.seconds_left(0), 50)
        light.update(50)
        self.assertEqual((light.state, self.brightness()), ("dim", 30))
        self.assertFalse(light.activity(55))  # a dimmed display still accepts the key
        self.assertEqual(self.brightness(), 90)
        light.update(105)
        light.update(115)
        self.assertEqual((light.state, self.brightness()), ("off", 0))
        self.assertIsNone(light.seconds_left(115))
        self.assertTrue(light.activity(200))
        self.assertEqual((light.state, self.brightness()), ("on", 90))

    def test_never(self):
        self.backlight.set_timeout("0")
        self.backlight.update(10**6)
        self.assertEqual((self.backlight.seconds_left(0), self.brightness()), (None, 90))

    def test_only_changed_rows_are_sent(self):
        self.assertIsNone(main.changed_rows(b"aabbcc", b"aabbcc", 2))
        self.assertEqual(main.changed_rows(None, b"aabbcc", 2), (0, 6))
        self.assertEqual(main.changed_rows(b"aabbccdd", b"aaxbcxdd", 2), (2, 6))


class AppTest(HamLogTest):
    """Drives the real main loop. A script yields once per frame and receives main()'s locals."""

    def run_app(self, script, lookup=lambda *args: None, **config):
        config_manager.save_user_config(config)
        steps = script()

        class Stop(Exception):
            pass

        next(steps)

        def wait_for_input(fds, timeout, dev_mode):
            try:
                steps.send(sys._getframe(1).f_locals)
            except StopIteration:
                raise Stop from None
            return []

        pygame.display.init()
        pygame.event.clear()
        with mock.patch("main.wait_for_input", wait_for_input), mock.patch("main.lookup_callsign", lookup):
            with contextlib.suppress(Stop):
                main.main()

    @staticmethod
    def press(*keys):
        for key in keys:
            code, char = (0, key) if isinstance(key, str) else (key, "")
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code, unicode=char, mod=0))

    def test_failed_auto_lookup_still_logs(self):
        def script():
            yield
            self.press(*"DL1ABC", pygame.K_RETURN)
            for _ in range(20):
                time.sleep(0.005)
                yield

        self.run_app(script, lookup_auto="1")
        self.assertEqual(self.calls(), ["DL1ABC"])

    def test_quit_or_timeout_during_auto_lookup_still_logs(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def quit_script():
            yield
            self.press(*"DL1ABC", pygame.K_RETURN)
            yield
            yield

        def timeout_script():
            yield from quit_script()
            for _ in range(20):
                time.sleep(0.01)
                yield
            self.assertEqual(self.calls(), ["DL1ABC"])

        self.run_app(quit_script, lambda *args: release.wait(5), lookup_auto="1")
        self.assertEqual(self.calls(), ["DL1ABC"])
        os.remove(LOG)
        with mock.patch("main.LOOKUP_TIMEOUT", 0.05):
            self.run_app(timeout_script, lambda *args: release.wait(5), lookup_auto="1")

    def test_write_error_keeps_entry(self):
        seen = {}

        def script():
            yield
            self.press(*"DL1ABC", pygame.K_RETURN)
            yield
            seen["call"] = (yield)["main_screen"].fields[0][0].value

        self.run_app(script, logfile="/proc/nope/log.adi")
        self.assertEqual(seen["call"], "DL1ABC")

    def test_invalid_colour_does_not_crash(self):
        def script():
            yield
            yield

        self.run_app(script, theme_bg="300,0,0", theme_text="1,2")

    def test_dupes(self):
        self.write(HEADER + record("DL1AA").replace("<MODE:2>FM", "<MODE:3>USB"))
        seen = []

        def script():
            screen = (yield)["main_screen"]
            for freq, mode in (("145.500", "LSB"), ("145.500", "FM"), ("14.200", "USB")):
                screen.fields[0][2].value, screen.fields[1][2].value = freq, mode
                seen.append(screen.is_dupe("dl1aa"))
            seen.append(screen.is_dupe("DL2BB"))

        self.run_app(script, contest_mode="1")
        self.assertEqual(seen, [True, False, False, False])
        seen.clear()
        self.run_app(script)
        self.assertEqual(seen, [True, True, True, False])

    def test_editor_modes(self):
        old = {"CALL": "DL1AA", "QSO_DATE": "20260101", "TIME_ON": "1200", "MODE": "USB"}
        font = mock.Mock()
        enter = mock.Mock(key=pygame.K_RETURN, unicode="")

        def save(original, mode=None):
            editor = ui_components.QSOEditorScreen(original, font, font, None)
            setting = next(s for s in editor.settings if s["key"] == "MODE")
            setting["value"] = mode or setting["value"]
            editor.focus_on_buttons = True
            data = editor.handle_event(enter)["data"]
            return data["MODE"], data["SUBMODE"] if "SUBMODE" in data else ""

        self.assertEqual(save(old), ("SSB", "USB"))
        self.assertEqual(save(old, "CW"), ("CW", ""))
        self.assertEqual(save({**old, "MODE": "SSB", "SUBMODE": "USB"}, "FT4"), ("MFSK", "FT4"))
        foreign = {**old, "MODE": "OLIVIA", "SUBMODE": "OLIVIA 4/125"}
        self.assertEqual(save(foreign), ("OLIVIA", "OLIVIA 4/125"))

    def test_editor_rejects_invalid_date(self):
        self.write(HEADER + record("DL1AA"))
        pygame.font.init()
        font = pygame.font.Font(None, 18)
        viewer = ui_components.LogViewer(LOG, font, font, None)

        def send(key):
            viewer.handle_event(mock.Mock(key=key, unicode=""))

        def edit(key, value):
            next(s for s in viewer.editor.settings if s["key"] == key)["value"] = value
            viewer.editor.focus_on_buttons = True
            send(pygame.K_RETURN)

        send(pygame.K_RETURN)
        send(pygame.K_RETURN)
        edit("QSO_DATE", "20260231")
        self.assertEqual(viewer.message, "invalid_date_time")
        self.assertIsNotNone(viewer.editor)
        with mock.patch("logger.write_atomic", side_effect=OSError):
            edit("QSO_DATE", "2026-02-03")
        self.assertEqual(viewer.message, "write_failed")
        self.assertIsNotNone(viewer.editor)
        edit("QSO_DATE", "2026-02-03")
        self.assertIsNone(viewer.editor)
        self.assertEqual(logger.load_records(LOG)[0].fields["QSO_DATE"], "20260203")


if __name__ == "__main__":
    unittest.main()
