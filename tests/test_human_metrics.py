"""Synthetic-only coverage for the standalone human-observation aggregator."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest


SPEC = importlib.util.spec_from_file_location(
    "human_metrics_standalone", Path(__file__).resolve().parents[1] / "scripts" / "human_metrics.py")
human = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(human)
IDS = ["decision", "condition"]
METRICS = [
    "human_comprehension", "human_completion", "human_locating", "human_effort",
    "human_continuation", "human_delayed_recall", "human_preference", "human_rework",
]


def answers(*statuses):
    return [{"id": key, "status": status} for key, status in zip(IDS, statuses)]


def person(key="synthetic-a", **updates):
    return {"id": key, "answers": answers("correct", "correct"), "completed": True,
            "elapsed_seconds": 30, "continuation_eligible": True, "continued": True, "effort": 2,
            "locating": {"status": "success", "seconds": 12},
            "delayed_answers": answers("correct", "correct"), "delayed_seconds": 300,
            "preference": "win", "rework": {"status": "completed", "active_seconds": 60, "waiting_seconds": 600},
            **updates}


def payload(*participants):
    return {"consented": True, "protocol": "Synthetic protocol: fixed tasks, delay 300 seconds, blind comparison.",
            "participants": list(participants)}


def rows(data, requirement_ids=IDS):
    return {row["id"]: row for row in human.aggregate(data, requirement_ids)}


class HumanMetricsTests(unittest.TestCase):
    def test_none_returns_all_rows_with_explicit_needed_inputs(self):
        result = human.aggregate(None, IDS)
        self.assertEqual([row["id"] for row in result], METRICS)
        for row in result:
            self.assertEqual(row["state"], "unmeasured")
            self.assertIn("Needed input:", row["scope"])
            self.assertEqual(row["values"]["checked"], 0)
            for key in ("denominator", "missing_records", "ratio"):
                self.assertIn(key, row["values"])
                self.assertIsNone(row["values"][key])

    def test_complete_records_are_measured_without_pass_judgments(self):
        data = payload(person())
        original = copy.deepcopy(data)
        result = rows(data)
        self.assertEqual(data, original)
        self.assertEqual(set(result), set(METRICS))
        for row in result.values():
            self.assertEqual(row["state"], "measured")
            self.assertEqual(row["values"]["missing_records"], 0)
            self.assertNotIn("pass", row)
            self.assertNotIn("threshold", row["values"])
        json.dumps(list(result.values()), allow_nan=False)

    def test_empty_cohort_and_no_observations_are_unmeasured(self):
        for data in (payload(), payload({"id": "synthetic-no-observations"})):
            for row in rows(data).values():
                self.assertEqual(row["state"], "unmeasured")
                self.assertIsNone(row["values"]["ratio"])
        for row in rows(payload({"id": "synthetic-no-observations"})).values():
            self.assertEqual(row["values"]["missing_records"], 1)

    def test_missing_person_is_retained_in_every_denominator(self):
        result = rows(payload(person(), {"id": "synthetic-missing"}))
        for row in result.values():
            self.assertEqual(row["state"], "partial")
            self.assertEqual(row["values"]["missing_records"], 1)
            self.assertEqual(row["values"]["participants"], 2)
        self.assertEqual(result["human_comprehension"]["values"]["denominator"], 4)
        self.assertEqual(result["human_comprehension"]["values"]["ratio"], .5)
        self.assertEqual(result["human_completion"]["values"]["ratio"], .5)
        self.assertEqual(result["human_locating"]["values"]["ratio"], .5)
        self.assertEqual(result["human_rework"]["values"]["ratio"], .5)
        self.assertEqual(result["human_preference"]["values"]["denominator"], 1)
        self.assertEqual(result["human_continuation"]["values"]["missing_eligibility"], 1)

    def test_comprehension_keeps_unanswered_and_omitted_slots(self):
        result = rows(payload(
            person(answers=answers("correct", "unanswered")),
            person("synthetic-b", answers=answers("incorrect")),
            person("synthetic-c"),
        ))["human_comprehension"]
        values = result["values"]
        self.assertEqual(result["state"], "partial")
        self.assertEqual(values["denominator"], 6)
        self.assertEqual(values["checked"], 5)
        self.assertEqual(values["attempted"], 4)
        self.assertEqual(values["unanswered"], 1)
        self.assertEqual(values["missing_slots"], 1)
        self.assertEqual(values["missing_records"], 1)
        self.assertEqual(values["ratio"], .5)
        self.assertEqual(values["whole_person_all_correct"], 1)
        self.assertEqual(values["whole_person_ratio"], 1 / 3)

    def test_explicit_unanswered_is_measured_zero_not_missing(self):
        row = rows(payload(person(answers=answers("unanswered", "unanswered"))))["human_comprehension"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["ratio"], 0)
        self.assertEqual(row["values"]["attempted"], 0)
        self.assertEqual(row["values"]["missing_records"], 0)

    def test_exact_task_id_matching_and_order_independence(self):
        data = payload(person(answers=list(reversed(answers("correct", "incorrect")))))
        self.assertEqual(rows(data)["human_comprehension"]["values"]["ratio"], .5)
        for bad in ("Decision", "decision ", "unknown"):
            data = payload(person(answers=[{"id": bad, "status": "correct"}]))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rows(data)

    def test_no_frozen_tasks_is_inapplicable_only_to_recall(self):
        result = rows(payload({"id": "synthetic-a"}), [])
        for key in ("human_comprehension", "human_delayed_recall"):
            self.assertEqual(result[key]["state"], "not_applicable")
            self.assertIsNone(result[key]["values"]["ratio"])
        self.assertEqual(result["human_completion"]["state"], "unmeasured")

    def test_completion_keeps_failed_timeout_and_abandoned_people(self):
        participants = [person(), person("synthetic-failed", completed=False),
                        person("synthetic-timeout", completed=False, locating={"status": "timeout"}),
                        person("synthetic-abandoned", completed=False, locating={"status": "abandoned"})]
        row = rows(payload(*participants))["human_completion"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["denominator"], 4)
        self.assertEqual(row["values"]["failed"], 3)
        self.assertEqual(row["values"]["ratio"], .25)

    def test_completion_does_not_infer_outcome_from_elapsed_time(self):
        row = rows(payload({"id": "synthetic-a", "elapsed_seconds": 10}))["human_completion"]
        self.assertEqual(row["state"], "partial")
        self.assertIsNone(row["values"]["ratio"])
        row = rows(payload({"id": "synthetic-a", "completed": True}))["human_completion"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["missing_elapsed_records"], 1)
        self.assertIsNone(row["values"]["elapsed_seconds_successful"]["median"])

    def test_locating_uses_successful_only_times_and_all_participants(self):
        participants = [person("synthetic-" + str(i), locating={"status": "success", "seconds": i}) for i in range(1, 11)]
        participants += [person("synthetic-failed", locating={"status": "failed", "seconds": 999}),
                         person("synthetic-timeout", locating={"status": "timeout"}),
                         person("synthetic-abandoned", locating={"status": "abandoned"})]
        row = rows(payload(*participants))["human_locating"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["median_seconds"], 5.5)
        self.assertEqual(row["values"]["p90_seconds"], 9)
        self.assertEqual(row["values"]["ratio"], 10 / 13)
        self.assertEqual(row["values"]["checked"], 13)

    def test_locating_missing_success_time_is_partial_not_zero_or_inapplicable(self):
        row = rows(payload(person(locating={"status": "success"})))["human_locating"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["ratio"], 1)
        self.assertEqual(row["values"]["missing_records"], 1)
        self.assertEqual(row["values"]["missing_success_seconds"], 1)
        self.assertIsNone(row["values"]["median_seconds"])

    def test_all_locating_failures_have_zero_success_and_no_success_time(self):
        row = rows(payload(person(locating={"status": "timeout"})))["human_locating"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["ratio"], 0)
        self.assertIsNone(row["values"]["median_seconds"])

    def test_locating_time_without_status_is_partial_but_never_a_success(self):
        row = rows(payload({"id": "synthetic-a", "locating": {"seconds": 5}}))["human_locating"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_status_records"], 1)
        self.assertEqual(row["values"]["checked"], 0)
        self.assertIsNone(row["values"]["ratio"])
        self.assertIsNone(row["values"]["median_seconds"])

    def test_effort_is_actual_ordinal_summary_not_success_or_fatigue(self):
        row = rows(payload(person(effort=1), person("synthetic-b", effort=7), person("synthetic-c", effort=4)))["human_effort"]
        self.assertEqual(row["values"]["median"], 4)
        self.assertEqual(row["values"]["range"], [1, 7])
        self.assertEqual(row["values"]["n"], 3)
        self.assertIsNone(row["values"]["ratio"])
        self.assertNotIn("fatigue", row["values"])

    def test_continuation_denominator_is_eligible_not_all_people(self):
        row = rows(payload(person(), person("synthetic-b", continued=False),
                           person("synthetic-c", continuation_eligible=False, continued=False)))["human_continuation"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["denominator"], 2)
        self.assertEqual(row["values"]["ineligible"], 1)
        self.assertEqual(row["values"]["ratio"], .5)

    def test_continuation_missing_eligibility_is_not_no_eligible(self):
        row = rows(payload({"id": "synthetic-a", "continuation_eligible": False},
                           {"id": "synthetic-b"}))["human_continuation"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_records"], 1)
        self.assertIsNone(row["values"]["ratio"])
        row = rows(payload({"id": "synthetic-a", "continuation_eligible": False}))["human_continuation"]
        self.assertEqual(row["state"], "not_applicable")

    def test_eligible_missing_actual_continuation_is_partial(self):
        row = rows(payload({"id": "synthetic-a", "continuation_eligible": True}))["human_continuation"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_continued"], 1)
        self.assertEqual(row["values"]["denominator"], 1)
        self.assertIsNone(row["values"]["ratio"])

    def test_continuation_without_eligibility_stays_pending(self):
        row = rows(payload({"id": "synthetic-a", "continued": True}))["human_continuation"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["continued"], 0)
        self.assertEqual(row["values"]["missing_eligibility"], 1)

    def test_delayed_recall_requires_delay_and_keeps_all_frozen_slots(self):
        first = person(delayed_answers=answers("correct", "unanswered"))
        second = person("synthetic-b")
        del second["delayed_seconds"]
        row = rows(payload(first, second))["human_delayed_recall"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["denominator"], 4)
        self.assertEqual(row["values"]["checked"], 2)
        self.assertEqual(row["values"]["provided_slots"], 4)
        self.assertEqual(row["values"]["missing_slots"], 2)
        self.assertEqual(row["values"]["missing_delay_records"], 1)
        self.assertEqual(row["values"]["ratio"], .25)

    def test_delayed_answers_without_any_delay_are_not_scored(self):
        row = rows(payload({"id": "synthetic-a", "delayed_answers": answers("correct", "correct")}))["human_delayed_recall"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["checked"], 0)
        self.assertIsNone(row["values"]["ratio"])

    def test_preference_keeps_unassessable_and_missing_separate(self):
        row = rows(payload(person(preference="win"), person("synthetic-b", preference="tie"),
                           person("synthetic-c", preference="loss"), person("synthetic-d", preference="unassessable"),
                           {"id": "synthetic-missing"}))["human_preference"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["denominator"], 3)
        self.assertEqual(row["values"]["unassessable"], 1)
        self.assertEqual(row["values"]["missing_records"], 1)
        self.assertEqual(row["values"]["participants"], 5)
        self.assertEqual(row["values"]["ratio"], .5)

    def test_all_unassessable_preferences_are_observed_with_null_ratio(self):
        row = rows(payload(person(preference="unassessable")))["human_preference"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["denominator"], 0)
        self.assertIsNone(row["values"]["ratio"])

    def test_rework_times_are_active_only_completed_only_waiting_separate(self):
        row = rows(payload(person(), person("synthetic-b", rework={"status": "completed", "active_seconds": 120, "waiting_seconds": 0}),
                           person("synthetic-c", rework={"status": "incomplete", "active_seconds": 900, "waiting_seconds": 10}),
                           person("synthetic-d", rework={"status": "abandoned", "active_seconds": 999, "waiting_seconds": 20})))["human_rework"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["median_active_seconds"], 90)
        self.assertEqual(row["values"]["median_waiting_seconds"], 15)
        self.assertEqual(row["values"]["ratio"], .5)
        self.assertEqual(row["values"]["incomplete"], 1)
        self.assertEqual(row["values"]["abandoned"], 1)

    def test_missing_rework_fields_are_explicit_and_do_not_erase_status(self):
        row = rows(payload(person(rework={"status": "completed", "active_seconds": 60})))["human_rework"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_records"], 1)
        self.assertEqual(row["values"]["missing_waiting_records"], 1)
        self.assertEqual(row["values"]["ratio"], 1)
        self.assertEqual(row["values"]["median_active_seconds"], 60)

    def test_rework_without_status_is_partial_but_not_completed(self):
        row = rows(payload({"id": "synthetic-a", "rework": {"active_seconds": 5, "waiting_seconds": 1}}))["human_rework"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_status_records"], 1)
        self.assertIsNone(row["values"]["ratio"])
        self.assertIsNone(row["values"]["median_active_seconds"])

    def test_all_unfinished_rework_keeps_completion_denominator_and_null_median(self):
        row = rows(payload(person(rework={"status": "abandoned", "active_seconds": 0, "waiting_seconds": 0})))["human_rework"]
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["denominator"], 1)
        self.assertEqual(row["values"]["ratio"], 0)
        self.assertIsNone(row["values"]["median_active_seconds"])
        self.assertEqual(row["values"]["median_waiting_seconds"], 0)

    def test_valid_zero_times_and_complete_missing_delayed_answer_counts(self):
        row = rows(payload(person(elapsed_seconds=0, delayed_seconds=0,
                                  locating={"status": "success", "seconds": 0},
                                  delayed_answers=answers("unanswered"))))["human_delayed_recall"]
        self.assertEqual(row["state"], "partial")
        self.assertEqual(row["values"]["missing_slots"], 1)
        self.assertEqual(row["values"]["missing_records"], 1)
        self.assertEqual(row["values"]["ratio"], 0)
        self.assertEqual(row["values"]["delay_seconds"]["median"], 0)

    def test_large_finite_times_do_not_overflow_the_median(self):
        row = rows(payload(person(locating={"status": "success", "seconds": 1e308}),
                           person("synthetic-b", locating={"status": "success", "seconds": 1e308})))["human_locating"]
        self.assertEqual(row["values"]["median_seconds"], 1e308)
        json.dumps(row, allow_nan=False)

    def test_consent_and_nonempty_protocol_are_required(self):
        for update in ({"consented": False}, {"consented": 1}, {"protocol": " "}, {"protocol": None}, {"participants": None}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                rows({**payload(person()), **update})
        for missing in ("consented", "protocol", "participants"):
            data = payload(person())
            del data[missing]
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                rows(data)

    def test_duplicate_and_invalid_ids_are_rejected(self):
        for bad in (payload(person(), person()), payload({"id": " "}), payload({"id": 1}),
                    payload(person(answers=answers("correct") * 2)),
                    payload(person(delayed_answers=[{"id": "unknown", "status": "correct"}]))):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                rows(bad)
        for ids in (["x", "x"], [None], [""], [1], "decision", None):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                human.aggregate(None, ids)

    def test_negative_nonfinite_boolean_and_nonnumeric_numbers_rejected_everywhere(self):
        for value in (-1, float("nan"), float("inf"), -float("inf"), True, False, "12", None, 10 ** 400):
            updates = [{"elapsed_seconds": value}, {"delayed_seconds": value}, {"effort": value},
                       {"locating": {"status": "failed", "seconds": value}},
                       {"rework": {"status": "incomplete", "active_seconds": value}},
                       {"rework": {"status": "completed", "waiting_seconds": value}}]
            for update in updates:
                with self.subTest(value=value, update=update), self.assertRaises(ValueError):
                    rows(payload(person(**update)))
        for value in (0, 7.1, 8):
            with self.subTest(effort=value), self.assertRaises(ValueError):
                rows(payload(person(effort=value)))

    def test_wrong_types_unknown_fields_and_statuses_fail_closed(self):
        for update in ({"completed": 1}, {"continued": "yes"}, {"continuation_eligible": 0},
                       {"answers": None}, {"answers": [{"id": "decision", "status": "partial"}]},
                       {"answers": [{"id": "decision", "status": "correct", "score": 1}]},
                       {"preference": "pass"}, {"preference": []}, {"locating": None},
                       {"locating": {"status": "pass"}}, {"locating": {"eligible": True}},
                       {"rework": None}, {"rework": {"status": "success"}}, {"unknown": 1},
                       {"continuation_eligible": False, "continued": True}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                rows(payload(person(**update)))
        for data in ([], {**payload(person()), "guessed_success_rate": 1}, payload("not-a-participant")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                rows(data)


if __name__ == "__main__":
    unittest.main()
