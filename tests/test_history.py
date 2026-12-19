"""Offline saved-run inventory through the CLI, with isolated run files only."""
import codecs
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import buildornot as bon


class HistoryTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.runs = Path(home.name) / "runs"
        for mocker in (patch.object(bon, "HOME", Path(home.name)),
                       patch.object(bon, "run", side_effect=AssertionError("must stay offline")),
                       patch.object(bon, "save_run", side_effect=AssertionError("must not save"))):
            mocker.start()
            self.addCleanup(mocker.stop)

    def history(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            status = bon.main(["--history", *args])
        return status, output.getvalue(), errors.getvalue()

    def test_needs_search_finds_incomplete_coverage_before_limit_after_grouping(self):
        self.runs.mkdir()
        for day, (idea, coverage) in enumerate([
            ("Bike map", "not run"), ("Train map", "failed"), ("City map", "partial"),
            ("Bus map", "failed"), ("BUS MAP", "complete"), ("Legacy map", None),
            ("Unknown map", "unknown"), ("Walk map", "complete"),
        ], 1):
            record = {"request": {"state": {"idea": idea}}, "verdict": "MAYBE",
                      "strength": "held back", "composite": 0.8, "queries": ["OMITTED"]}
            if coverage is not None:
                record["search_status"] = coverage
            record["evidence_sha256"] = bon.evidence_digest(record)
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        args = ["--needs-search", "--filter", "map", "--verdict", "maybe", "--needs-outcome"]
        status, output, errors = self.history(*args, "--latest-per-idea", "--limit", "2", "--json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([row["idea"] for row in json.loads(output)], ["City map", "Train map"])
        self.assertNotIn("OMITTED", output)
        self.assertEqual([row["idea"] for row in json.loads(self.history(*args, "--json")[1])],
                         ["Bus map", "City map", "Train map", "Bike map"])
        self.assertEqual(self.history("--needs-search", "--filter", "Walk map")[1], "No matching saved runs.\n")

    def test_needs_search_requires_history(self):
        for mode in (["idea"], ["--replay", "-"]):
            errors = io.StringIO()
            with self.assertRaises(SystemExit), redirect_stderr(errors):
                bon.main([*mode, "--needs-search"])
            self.assertIn("--needs-search requires --history", errors.getvalue())

    def test_needs_outcome_filters_before_limit_without_disclosing_notes(self):
        self.runs.mkdir()
        for day, outcome in enumerate((None, None, "  ", [], {}, False, 0, "OMITTED", {"notes": "OMITTED"})):
            record = {"request": {"state": {"idea": f"Map {day}"}}, "verdict": "BUILD",
                      "strength": "clear", "composite": 0.9}
            record["evidence_sha256"] = bon.evidence_digest(record)
            if day != 0:
                record["outcome"] = outcome
            (self.runs / f"202601{day+1:02}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        status, output, errors = self.history("--needs-outcome", "--filter", "MAP", "--verdict", "build",
                                              "--limit", "2", "--json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([row["idea"] for row in json.loads(output)], ["Map 4", "Map 3"])
        self.assertNotIn("outcome", output)
        self.assertIn("Map 0", self.history("--needs-outcome")[1])
        self.assertIn("Map 1", self.history("--needs-outcome")[1])
        self.assertIn("Map 2", self.history("--needs-outcome")[1])
        self.assertEqual(self.history("--needs-outcome", "--filter", "Map 7"), (0, "No matching saved runs.\n", ""))
        self.assertEqual(len(json.loads(self.history("--json")[1])), 9)
        self.assertNotIn("OMITTED", self.history()[1])

    def test_nonfinite_numeric_outcomes_cannot_hide_the_latest_followup(self):
        self.runs.mkdir()
        base = {"request": {"state": {"idea": "Synthetic kiln scheduler"}},
                "verdict": "BUILD", "strength": "clear", "composite": 0.9, "outcome": None}
        older = self.runs / "20260101-120000-1234abcd.json"
        newer = self.runs / "20260102-120000-1234abcd.json"
        older.write_text(json.dumps(base), encoding="utf-8")
        for value in ("NaN", "Infinity", "-Infinity", "1e999", "0", "false", '"NaN"'):
            with self.subTest(value=value):
                text = json.dumps(base).replace('"outcome": null', '"outcome": ' + value)
                newer.write_text(text, encoding="utf-16")
                code, stdout, stderr = self.history("--latest-per-idea", "--needs-outcome", "--json")
                self.assertEqual((code, stderr), (0, ""))
                expected = [newer.name] if value in ("NaN", "Infinity", "-Infinity", "1e999") else []
                self.assertEqual([row["file"] for row in json.loads(stdout)], expected)
                self.assertEqual(newer.read_text(encoding="utf-16"), text)

    def test_latest_per_idea_groups_valid_runs_before_verdict_outcome_and_limit(self):
        self.runs.mkdir()
        for day, (idea, verdict, outcome) in enumerate([
            ("Cafe map", "BUILD", None), ("Transit map", "BUILD", None),
            ("Café map", "BUILD", None), ("City map", "BUILD", None),
            ("CAFE\u0301   MAP", "MAYBE", None), ("City map", "BUILD", 0),
        ], 1):
            record = {"request": {"state": {"idea": idea}}, "verdict": verdict,
                      "strength": "clear", "composite": 0.81, "outcome": outcome}
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        record["request"]["state"]["idea"] = "Transit map"
        record["composite"] = 2
        (self.runs / "20260107-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        args = ["--verdict", "build", "--needs-outcome", "--limit", "2", "--json"]
        self.assertEqual([r["idea"] for r in json.loads(self.history(*args)[1])], ["City map", "Café map"])
        status, output, errors = self.history("--latest-per-idea", "--filter", "map", *args)
        self.assertEqual(status, 0)
        self.assertIn("Skipped 1", errors)
        self.assertEqual([r["idea"] for r in json.loads(output)], ["Transit map", "Cafe map"])
        text = self.history("--latest-per-idea")[1]
        self.assertEqual(text.count("City map"), 1)
        self.assertIn("CAFE\u0301   MAP", text)
        self.assertNotIn("Café map", text)

    def test_bom_encoded_receipts_take_part_in_latest_per_idea(self):
        self.runs.mkdir()
        data = json.loads((Path(__file__).resolve().parents[1] / "examples" / "replay.json").read_text(encoding="utf-8"))
        data["request"]["state"]["idea"] = "Café newsletter"
        data.update(verdict="BUILD", strength="leaning", composite=0.65)
        data["response"]["answers"]["overlap_0"]["noul"] = 0.4
        data["evidence_sha256"] = bon.evidence_digest(data)
        older = self.runs / "20260101-120000-1234abcd.json"
        older.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        data.update(verdict="MAYBE", strength="leans build", composite=0.57)
        data["response"]["answers"]["overlap_0"]["noul"] = 0.9
        data["evidence_sha256"] = bon.evidence_digest(data)
        newer = self.runs / "20260102-120000-1234abcd.json"
        for encoding, bom in (("utf-8", codecs.BOM_UTF8), ("utf-16-le", codecs.BOM_UTF16_LE),
                              ("utf-16-be", codecs.BOM_UTF16_BE)):
            with self.subTest(encoding=encoding):
                text = json.dumps(data, ensure_ascii=False)
                payload = bom + text.encode(encoding)
                newer.write_bytes(payload)
                status, output, errors = self.history("--latest-per-idea", "--filter", "café", "--json")
                self.assertEqual((status, errors), (0, ""))
                self.assertEqual([(row["file"], row["verdict"]) for row in json.loads(output)],
                                 [(newer.name, "MAYBE")])
                self.assertEqual(self.history("--latest-per-idea", "--verdict", "build", "--needs-outcome",
                                              "--json"), (0, "[]\n", ""))
                with redirect_stdout(io.StringIO()) as replayed:
                    self.assertEqual(bon.main(["--replay-saved", newer.name, "--compare", "--json"]), 0)
                replay = json.loads(replayed.getvalue())
                self.assertEqual((replay["verdict"], replay["evidence"]), ("MAYBE", "matched"))
                self.assertFalse(replay["comparison"]["verdict_changed"])
                self.assertEqual(newer.read_bytes(), payload)

        # Encoding support never makes edited or ambiguous evidence eligible.
        tampered = text.replace("Café newsletter", "Different newsletter")
        duplicate = text.replace('"verdict": "MAYBE"', '"verdict": "BUILD", "verdict": "MAYBE"')
        for corrupt in (tampered, duplicate):
            newer.write_bytes(codecs.BOM_UTF16_BE + corrupt.encode("utf-16-be"))
            status, output, errors = self.history("--latest-per-idea", "--limit", "1", "--json")
            self.assertEqual(status, 0)
            self.assertIn("Skipped 1", errors)
            self.assertEqual([row["file"] for row in json.loads(output)], [older.name])

    def test_latest_per_idea_requires_history(self):
        for mode in (["idea"], ["--replay", "-"]):
            errors = io.StringIO()
            with self.assertRaises(SystemExit), redirect_stderr(errors):
                bon.main([*mode, "--latest-per-idea"])
            self.assertIn("--latest-per-idea requires --history", errors.getvalue())

    def test_needs_outcome_requires_history(self):
        for mode in (["idea"], ["--replay", "-"]):
            errors = io.StringIO()
            with self.assertRaises(SystemExit), redirect_stderr(errors):
                bon.main([*mode, "--needs-outcome"])
            self.assertIn("--needs-outcome requires --history", errors.getvalue())

    def test_duplicate_fields_skip_ambiguous_run_before_limit(self):
        self.runs.mkdir()
        record = {"request": {"state": {"idea": "Original"}}, "verdict": "BUILD",
                  "strength": "clear", "composite": 0.9}
        clean = json.dumps(record)
        edited = clean.replace('"Original"', '"Edited"').replace('"BUILD"', '"MAYBE", "verdict": "BUILD"')
        for day, text in enumerate((clean, edited), 1):
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(text, encoding="utf-8")
        status, output, errors = self.history("--limit", "1", "--json")
        self.assertEqual(status, 0)
        self.assertEqual([r["idea"] for r in json.loads(output)], ["Original"])
        self.assertIn("1", errors)

    def test_empty_history_does_not_create_storage(self):
        self.assertEqual(self.history(), (0, "No saved runs.\n", ""))
        self.assertEqual(json.loads(self.history("--json")[1]), [])
        self.assertFalse(self.runs.exists())

    def test_newest_first_skips_invalid_files_and_omits_raw_payloads(self):
        self.runs.mkdir()
        record = {"request": {"state": {"idea": "Plan meals for students", "builder": "OMITTED"}},
                  "verdict": "MAYBE", "strength": "held back", "composite": 0.73,
                  "response": {"answers": "OMITTED"}, "outcome": "OMITTED"}
        for suffix in ("-10", "-2", ""):
            (self.runs / f"20260101-120000-1234abcd{suffix}.json").write_text(json.dumps(record), encoding="utf-8")
        (self.runs / "20260102-120000-1234abcd.json").write_text("{", encoding="utf-8")
        (self.runs / "unrelated.json").write_text("not a run", encoding="utf-8")
        status, output, errors = self.history("--json")
        self.assertEqual(status, 0)
        rows = json.loads(output)
        self.assertEqual([r["file"] for r in rows],
                         [f"20260101-120000-1234abcd{s}.json" for s in ("-10", "-2", "")])
        self.assertEqual(rows[0]["verdict"], "MAYBE")
        self.assertEqual(rows[0]["composite"], 0.73)
        self.assertNotIn("OMITTED", output + errors)
        self.assertIn("Skipped 1", errors)
        text = self.history()[1]
        self.assertIn("MAYBE (held back)", text)
        self.assertIn("Plan meals for students", text)

    def test_precise_history_names_keep_legacy_and_break_exact_ties_deterministically(self):
        self.runs.mkdir()
        record = {"request": {"state": {"idea": "Gallery map"}}, "verdict": "BUILD",
                  "strength": "clear", "composite": 0.9}
        ordered = [
            "20260102-120000-00000000.json",
            "20260101-120000.000000009-00000000.json",
            "20260101-120000.000000001-ffffffff.json",
            "20260101-120000.000000001-00000000-10.json",
            "20260101-120000.000000001-00000000-2.json",
            "20260101-120000.000000001-00000000.json",
            "20260101-120000-ffffffff-99.json",
        ]
        for name in reversed(ordered + ["20260101-120000.000001-ffffffff.json",
                                        "20260101-120000.000000001-ffffffff-100.json"]):
            (self.runs / name).write_text(json.dumps(record), encoding="utf-8")
        status, output, errors = self.history("--json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([row["file"] for row in json.loads(output)], ordered)

    def test_outcome_edit_with_utf8_bom_keeps_original_verdict_visible(self):
        self.runs.mkdir()
        record = {"request": {"state": {"idea": "Café map for students"}},
                  "verdict": "BUILD", "strength": "clear", "composite": 0.92, "outcome": "Published"}
        path = self.runs / "20260101-120000-1234abcd.json"
        original = json.dumps(record, ensure_ascii=False).encode("utf-8-sig")
        path.write_bytes(original)
        (self.runs / "20260102-120000-1234abcd.json").write_bytes(b"\xef\xbb\xbf{")
        status, output, errors = self.history("--filter", "CAFÉ", "--json")
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(output), [{"file": path.name, "idea": "Café map for students",
                                              "verdict": "BUILD", "strength": "clear", "composite": 0.92}])
        self.assertIn("Skipped 1 ", errors)
        self.assertIn("Café map for students", self.history()[1])
        self.assertEqual(path.read_bytes(), original)

    def test_filter_accepts_original_pasted_whitespace_after_run_normalizes_idea(self):
        self.runs.mkdir()
        idea = "Meal planner for students"
        record = {"request": {"state": {"idea": idea}}, "verdict": "BUILD",
                  "strength": "clear", "composite": 0.92}
        (self.runs / "20260101-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        for query in ("Meal  planner", "Meal\nplanner\tfor students", "MEAL\u00a0planner"):
            with self.subTest(query=query):
                status, output, errors = self.history("--filter", query, "--json")
                self.assertEqual((status, errors), (0, ""))
                self.assertEqual([row["idea"] for row in json.loads(output)], [idea])
        self.assertEqual(json.loads(self.history("--filter", "Mealplanner", "--json")[1]), [])

    def test_filter_matches_equivalent_accents_without_changing_idea_text(self):
        self.runs.mkdir()
        ideas = ["Café map", "Cafe\u0301 map", "Cafe map"]
        for day, idea in enumerate(ideas, 1):
            record = {"request": {"state": {"idea": idea}}, "verdict": "BUILD",
                      "strength": "clear", "composite": 0.92}
            record["evidence_sha256"] = bon.evidence_digest(record)
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        for query in ("CAFÉ", "CAFE\u0301"):
            status, output, errors = self.history("--filter", query, "--json")
            self.assertEqual((status, errors), (0, ""))
            self.assertEqual([row["idea"] for row in json.loads(output)], [ideas[1], ideas[0]])

    def test_changed_evidence_cannot_inherit_a_verdict(self):
        self.runs.mkdir()
        record = {"request": {"state": {"idea": "Original idea"}}, "verdict": "BUILD",
                  "strength": "clear", "composite": 0.92}
        record["evidence_sha256"] = bon.evidence_digest(record)
        record["outcome"] = "Shipped"
        (self.runs / "20260101-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        record["request"]["state"]["idea"] = "Unrelated idea"
        (self.runs / "20260102-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        status, output, errors = self.history("--json")
        self.assertEqual(status, 0)
        self.assertEqual([row["idea"] for row in json.loads(output)], ["Original idea"])
        self.assertIn("Skipped 1 ", errors)
        self.assertIn("No matching saved runs.", self.history("--filter", "unrelated")[1])

    def test_history_skips_impossible_scores_before_limit_but_keeps_both_endpoints(self):
        self.runs.mkdir()
        for day, score in enumerate((-bon.OVERLAP_PENALTY, 1, 1.01, -0.09, True, float("nan")), 1):
            record = {"request": {"state": {"idea": f"Example {day}"}}, "verdict": "MAYBE",
                      "strength": "held back", "composite": score}
            record["evidence_sha256"] = bon.evidence_digest(record)
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")

        status, output, errors = self.history("--json", "--limit", "2")
        self.assertEqual(status, 0)
        self.assertEqual([row["composite"] for row in json.loads(output)], [1, -bon.OVERLAP_PENALTY])
        self.assertIn("Skipped 4 ", errors)
        self.assertIn("Example 2", self.history("--limit", "1")[1])

    def test_history_limits_valid_runs_not_files_examined(self):
        self.runs.mkdir()
        for day in range(1, 13):
            record = {"request": {"state": {"idea": f"Example {day}"}}, "verdict": "BUILD",
                      "strength": "clear", "composite": 0.92}
            path = self.runs / f"202601{day:02d}-120000-1234abcd.json"
            path.write_text(json.dumps(record) if day != 11 else "null", encoding="utf-8")
        before = sorted(self.runs.iterdir())
        rows = json.loads(self.history("--json")[1])
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]["idea"], "Example 12")
        self.assertEqual(rows[-1]["idea"], "Example 2")
        self.assertEqual(sorted(self.runs.iterdir()), before)

    def test_filter_applies_to_idea_only_before_limit(self):
        self.runs.mkdir()
        for day in range(1, 23):
            idea = f"Straße [A] map {day}" if day <= 11 else f"Other idea {day}"
            record = {"request": {"state": {"idea": idea, "builder": "Straße [A]"}},
                      "verdict": "MAYBE", "strength": "held back", "composite": 0.73}
            (self.runs / f"202601{day:02d}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        (self.runs / "20260123-120000-1234abcd.json").write_text("{", encoding="utf-8")
        status, output, errors = self.history("--filter", "  STRASSE [a] ", "--json")
        self.assertEqual(status, 0)
        self.assertIn("Skipped 1", errors)
        self.assertEqual([r["idea"] for r in json.loads(output)],
                         [f"Straße [A] map {day}" for day in range(11, 1, -1)])
        self.assertIn("Straße [A] map 11", self.history("--filter", "[a]")[1])

        expanded = self.history("--filter", "map", "--limit", "11", "--json")
        self.assertEqual([r["idea"] for r in json.loads(expanded[1])],
                         [f"Straße [A] map {day}" for day in range(11, 0, -1)])
        latest = self.history("--filter", "map", "--limit", "1")[1]
        self.assertIn("map 11", latest)
        self.assertNotIn("map 10", latest)

    def test_limit_requires_history_and_positive_integer(self):
        for args in (["--history", "--limit", "0"], ["--history", "--limit", "-1"],
                     ["--history", "--limit", "2.5"], ["--replay", "run.json", "--limit", "1"],
                     ["An otherwise valid idea", "--limit", "10"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                bon.main(args)
            self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.runs.exists())

    def test_audience_filters_before_grouping_and_limit_without_changing_json(self):
        self.runs.mkdir()
        for day, (idea, audience, verdict) in enumerate([
            ("Gallery map", "Café students", "BUILD"),
            ("Transit map", "Café students", "BUILD"),
            ("GALLERY MAP", "Cafe\u0301 students", "MAYBE"),
            ("Gallery map", "Museum staff", "BUILD"),
            ("Campus map", "not stated", "BUILD"),
            ("Shopping map", None, "BUILD"),
        ], 1):
            state = {"idea": idea}
            if audience is not None:
                state["for_whom"] = audience
            record = {"request": {"state": state}, "verdict": verdict,
                      "strength": "clear", "composite": 0.9}
            record["evidence_sha256"] = bon.evidence_digest(record)
            (self.runs / f"202601{day:02}-120000-1234abcd.json").write_text(
                json.dumps(record), encoding="utf-8")
        flags = ("--filter", "map", "--latest-per-idea", "--json", "--limit", "1")
        status, output, errors = self.history(*flags, "--audience", "CAFÉ\tSTUDENTS")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), [{
            "file": "20260103-120000-1234abcd.json", "idea": "GALLERY MAP",
            "verdict": "MAYBE", "strength": "clear", "composite": 0.9,
        }])
        self.assertEqual(json.loads(self.history(*flags, "--audience", "students",
                                                 "--verdict", "build")[1])[0]["idea"], "Transit map")
        self.assertEqual(json.loads(self.history(*flags)[1])[0]["idea"], "Shopping map")
        self.assertEqual(self.history("--audience", "not stated"), (0, "No matching saved runs.\n", ""))

    def test_audience_rejects_other_modes_and_blank_text(self):
        for args, diagnostic in [
            (["idea", "--audience", "staff"], "--audience requires --history"),
            (["--replay", "-", "--audience", "staff"], "--audience requires --history"),
            (["--history", "--audience", " \t "], "--audience requires nonblank text"),
        ]:
            errors = io.StringIO()
            with self.subTest(args=args), redirect_stderr(errors), self.assertRaises(SystemExit) as failure:
                bon.main(args)
            self.assertEqual(failure.exception.code, 2)
            self.assertIn(diagnostic, errors.getvalue())
        self.assertFalse(self.runs.exists())

    def test_utc_only_sorts_repeated_hour_before_grouping_and_limits(self):
        self.runs.mkdir()
        fixtures = [
            ("015500", "2026-11-01T06:55:00.000000001Z", "BUILD"),
            ("010500", "2026-11-01T07:05:00.000000002Z", "MAYBE"),
            ("013000", None, "DON'T BUILD"),
            ("023000", "2026-11-31T08:30:00.000000000Z", "BUILD"),
        ]
        for clock, utc, verdict in fixtures:
            record = {"request": {"state": {"idea": "Gallery map"}}, "verdict": verdict,
                      "strength": "clear", "composite": 0.8}
            if utc is not None:
                record["saved_at_utc"] = utc
            (self.runs / f"20261101-{clock}.000000000-1234abcd.json").write_text(
                json.dumps(record), encoding="utf-8")
        status, output, errors = self.history("--utc-only", "--json")
        self.assertEqual(status, 0)
        self.assertIn("Excluded 2 saved run(s)", errors)
        self.assertEqual([row["saved_at_utc"] for row in json.loads(output)],
                         [fixtures[1][1], fixtures[0][1]])
        status, latest, _ = self.history("--utc-only", "--latest-per-idea", "--limit", "1", "--json")
        self.assertEqual((status, json.loads(latest)[0]["verdict"]), (0, "MAYBE"))
        self.assertEqual(self.history("--utc-only", "--latest-per-idea", "--verdict", "build", "--json")[1],
                         "[]\n")
        default = json.loads(self.history("--json")[1])
        self.assertEqual([row["file"][9:15] for row in default], ["023000", "015500", "013000", "010500"])
        self.assertNotIn("saved_at_utc", default[0])
        self.assertIn("Saved UTC: 2026-11-01T07:05:00.000000002Z", self.history("--utc-only")[1])

    def test_utc_only_requires_history(self):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as failure:
            bon.main(["--replay", "-", "--utc-only"])
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("--utc-only requires --history", errors.getvalue())

    def test_filter_no_matches(self):
        self.assertEqual(self.history("--filter", "missing"), (0, "No matching saved runs.\n", ""))
        self.assertEqual(json.loads(self.history("--filter", "missing", "--json")[1]), [])
        self.assertFalse(self.runs.exists())

    def test_filter_requires_history_and_nonblank_text(self):
        for args in (["--history", "--filter", "  "], ["--replay", "run.json", "--filter", "map"],
                     ["An otherwise valid idea", "--filter", "map"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                bon.main(args)
            self.assertEqual(error.exception.code, 2)

    def test_history_rejects_live_options(self):
        for args in (("a full sentence idea",), ("--builder", "developer"), ("--md",)):
            with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                self.history(*args)
            self.assertEqual(error.exception.code, 2)

    def test_unreadable_directory_is_not_empty_history(self):
        self.runs.write_text("not a directory", encoding="utf-8")
        status, output, errors = self.history()
        self.assertEqual((status, output), (1, ""))
        self.assertIn("buildornot:", errors)

    def test_verdict_uses_saved_label_before_limit_and_combines_with_text(self):
        self.runs.mkdir()
        for day, (idea, verdict) in enumerate([("Meal map", "BUILD"), ("Meal plan", "BUILD"),
                                                ("Meal prep", "DON'T BUILD"), ("City map", "BUILD")], 1):
            record = {"request": {"state": {"idea": idea}}, "verdict": verdict,
                      "strength": "clear", "composite": 0.91}
            (self.runs / f"2026010{day}-120000-1234abcd.json").write_text(json.dumps(record), encoding="utf-8")
        status, output, errors = self.history("--verdict", "BUILD", "--filter", "meal", "--limit", "1", "--json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([row["idea"] for row in json.loads(output)], ["Meal plan"])
        self.assertIn("Meal prep", self.history("--verdict", "dont-build")[1])
        self.assertEqual(self.history("--verdict", "maybe"), (0, "No matching saved runs.\n", ""))
        self.assertEqual(json.loads(self.history("--verdict", "maybe", "--json")[1]), [])

    def test_verdict_requires_history_and_known_label(self):
        for args in (["--history", "--verdict", "unknown"], ["--replay", "run.json", "--verdict", "build"],
                     ["An otherwise valid idea", "--verdict", "maybe"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                bon.main(args)
            self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.runs.exists())

    def test_replay_history_filename_with_compare_and_checksum_checks(self):
        self.runs.mkdir()
        path = self.runs / "20260101-120000-1234abcd-10.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "replay.json"
        record = json.loads(example.read_text(encoding="utf-8"))
        record.update(verdict="BUILD", strength="clear", composite=0.91, evidence_sha256=bon.evidence_digest(record))
        original = json.dumps(record).encode()
        path.write_bytes(original)
        name = json.loads(self.history("--json")[1])[0]["file"]
        args = ["--replay-saved", name, "--compare", "--json"]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(bon.main(args), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["evidence"], "matched")
        self.assertTrue(result["comparison"]["verdict_changed"])
        self.assertEqual(path.read_bytes(), original)

        record["request"]["state"]["idea"] = "Changed"
        path.write_text(json.dumps(record), encoding="utf-8")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(bon.main(args), 1)
        self.assertIn("checksum mismatch", errors.getvalue())
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(bon.main([*args, "--what-if"]), 0)
        self.assertEqual(json.loads(output.getvalue())["evidence"], "what-if")

    def test_replay_saved_requires_a_history_name_and_exclusive_mode(self):
        name = "20260101-120000-1234abcd.json"
        precise = "20260101-120000.000000001-1234abcd.json"
        for args in (["../" + name], ["./" + name], ["../" + precise],
                     ["20260101-120000.00001-1234abcd.json"],
                     ["20260101-120000.1234567890-1234abcd.json"], ["-"], [""], ["other.json"],
                     [name, "--history"], [name, "--replay", "-"], [name, "--search", "maps"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                bon.main(["--replay-saved", *args])
            self.assertEqual(error.exception.code, 2)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(bon.main(["--replay-saved", name]), 1)
            self.assertFalse(self.runs.exists())
            (self.runs / name).mkdir(parents=True)
            with patch.object(bon, "replay", side_effect=AssertionError("not a regular file")):
                self.assertEqual(bon.main(["--replay-saved", name]), 1)
