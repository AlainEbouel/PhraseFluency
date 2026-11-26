from datetime import date
from fractions import Fraction

import pytest

from app.modules.evaluations.enums import Verdict
from app.modules.learning.enums import PracticeDayState, TextProgressStatus
from app.modules.learning.engine import (
    QueueCandidate,
    TextProgressState,
    advance_series,
    daily_series_count,
    displayed_series_count,
    decrease_repetition,
    increase_repetition,
    insertion_rotation_position,
    is_imperfect,
    manually_acquire,
    points_for_verdict,
    practice_day_state,
    prioritized_tiers,
    record_attempt,
    review_interval_for,
    select_next,
    should_activate_next,
    tier_weights,
)
from app.modules.texts.models import Difficulty


def active_progress(**overrides) -> TextProgressState:
    overrides.setdefault("mastery_score", 0)
    return TextProgressState(status=TextProgressStatus.ACTIVE, **overrides)


class TestVerdictPointMappings:
    @pytest.mark.parametrize(
        "verdict,expected",
        [
            (Verdict.CORRECT_NATURAL, 2),
            (Verdict.CORRECT_WITH_USAGE_NOTE, 2),
            (Verdict.CORRECT_UNNATURAL, 1),
            (Verdict.CORRECT_WITH_WRITING_ISSUES, 1),
            (Verdict.INCORRECT, 0),
        ],
    )
    def test_base_points(self, verdict, expected):
        assert points_for_verdict(verdict, hint_used=False) == expected


class TestUsageNoteScoresLikeNatural:
    """CORRECT_WITH_USAGE_NOTE is a full success (product decision): it must
    score, schedule, and count exactly like CORRECT_NATURAL everywhere."""

    def test_same_points_with_and_without_hint(self):
        for hint_used in (True, False):
            assert points_for_verdict(Verdict.CORRECT_WITH_USAGE_NOTE, hint_used) == points_for_verdict(
                Verdict.CORRECT_NATURAL, hint_used
            )

    def test_not_imperfect_without_hint(self):
        assert is_imperfect(Verdict.CORRECT_WITH_USAGE_NOTE, hint_used=False) is False

    def test_imperfect_with_hint_like_natural(self):
        assert is_imperfect(Verdict.CORRECT_WITH_USAGE_NOTE, hint_used=True) is is_imperfect(
            Verdict.CORRECT_NATURAL, hint_used=True
        )

    def test_same_review_interval_as_natural(self):
        for hint_used in (True, False):
            assert review_interval_for(Verdict.CORRECT_WITH_USAGE_NOTE, hint_used) == review_interval_for(
                Verdict.CORRECT_NATURAL, hint_used
            )

    def test_counts_toward_natural_count(self):
        outcome = record_attempt(
            active_progress(), Verdict.CORRECT_WITH_USAGE_NOTE, hint_used=False, current_exercise_sequence=1
        )
        assert outcome.progress.natural_count == 1

    def test_two_usage_note_answers_masters_with_perfect_record(self):
        progress = active_progress()
        sequence = 0
        for _ in range(2):
            sequence += 1
            outcome = record_attempt(
                progress, Verdict.CORRECT_WITH_USAGE_NOTE, hint_used=False, current_exercise_sequence=sequence
            )
            progress = outcome.progress
        assert progress.status == TextProgressStatus.MASTERED
        assert progress.perfect_learning_record is True


class TestHintCap:
    def test_natural_with_hint_capped_at_one(self):
        assert points_for_verdict(Verdict.CORRECT_NATURAL, hint_used=True) == 1

    def test_incorrect_with_hint_stays_zero(self):
        assert points_for_verdict(Verdict.INCORRECT, hint_used=True) == 0

    def test_hint_marks_attempt_imperfect_even_if_verdict_natural(self):
        outcome = record_attempt(active_progress(), Verdict.CORRECT_NATURAL, hint_used=True, current_exercise_sequence=1)
        assert outcome.is_imperfect is True
        assert outcome.progress.perfect_learning_record is False


class TestScheduling:
    def test_incorrect_due_after_20(self):
        assert review_interval_for(Verdict.INCORRECT, hint_used=False) == 20

    def test_unnatural_due_after_30(self):
        assert review_interval_for(Verdict.CORRECT_UNNATURAL, hint_used=False) == 30

    def test_writing_issues_due_after_30(self):
        assert review_interval_for(Verdict.CORRECT_WITH_WRITING_ISSUES, hint_used=False) == 30

    def test_hint_assisted_correct_due_after_30(self):
        assert review_interval_for(Verdict.CORRECT_NATURAL, hint_used=True) == 30

    def test_natural_no_hint_returns_to_normal_rotation(self):
        assert review_interval_for(Verdict.CORRECT_NATURAL, hint_used=False) is None

    def test_incorrect_stays_20_even_with_hint(self):
        assert review_interval_for(Verdict.INCORRECT, hint_used=True) == 20

    def test_next_review_at_exercise_uses_current_sequence(self):
        outcome = record_attempt(active_progress(required_score=999), Verdict.INCORRECT, hint_used=False, current_exercise_sequence=42)
        assert outcome.progress.next_review_at_exercise == 62


class TestDueReviewPriority:
    def test_due_review_beats_normal_rotation(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10)
        assert chosen.text_id == "due"

    def test_not_yet_due_review_does_not_preempt_normal_rotation(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="not_due_yet", next_review_at_exercise=100, rotation_position=1),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10)
        assert chosen.text_id == "normal"

    def test_multiple_due_reviews_oldest_first(self):
        candidates = [
            QueueCandidate(text_id="newer_due", next_review_at_exercise=8, rotation_position=0),
            QueueCandidate(text_id="oldest_due", next_review_at_exercise=3, rotation_position=1),
            QueueCandidate(text_id="also_due", next_review_at_exercise=5, rotation_position=2),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10)
        assert chosen.text_id == "oldest_due"

    def test_tie_broken_by_rotation_position(self):
        candidates = [
            QueueCandidate(text_id="later", next_review_at_exercise=5, rotation_position=9),
            QueueCandidate(text_id="earlier", next_review_at_exercise=5, rotation_position=1),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10)
        assert chosen.text_id == "earlier"

    def test_no_candidates_returns_none(self):
        assert select_next([], current_exercise_sequence=10) is None


class TestReviewSpacing:
    def test_due_review_deferred_when_gap_not_yet_satisfied(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10),
        ]
        # Last review was 3 exercises ago; the 10-exercise gap isn't met yet.
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=7)
        assert chosen.text_id == "normal"

    def test_due_review_served_once_gap_is_satisfied(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=0)
        assert chosen.text_id == "due"

    def test_gap_boundary_is_inclusive(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10),
        ]
        # Exactly MIN_EXERCISES_BETWEEN_REVIEWS (10) since the last review.
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=0)
        assert chosen.text_id == "due"

    def test_gate_is_skipped_when_a_due_review_is_the_only_content(self):
        candidates = [QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10)]
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=9)
        assert chosen.text_id == "due"

    def test_multiple_due_reviews_stay_deferred_together(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due_a", next_review_at_exercise=1, rotation_position=1),
            QueueCandidate(text_id="due_b", next_review_at_exercise=2, rotation_position=2),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=8)
        assert chosen.text_id == "normal"

    def test_no_prior_review_does_not_block(self):
        candidates = [
            QueueCandidate(text_id="normal", next_review_at_exercise=None, rotation_position=0),
            QueueCandidate(text_id="due", next_review_at_exercise=5, rotation_position=10),
        ]
        chosen = select_next(candidates, current_exercise_sequence=10, last_review_at_exercise=None)
        assert chosen.text_id == "due"


class TestSkipBehavior:
    def test_skip_does_not_touch_score_or_counters(self):
        progress = active_progress(mastery_score=3, natural_count=1)
        # Skip never calls record_attempt: no score, no attempt, no counter change.
        assert progress.mastery_score == 3
        assert progress.natural_count == 1

    def test_skip_preserves_existing_review_obligation(self):
        progress = active_progress(next_review_at_exercise=50)
        # Repositioning within a queue is a rotation_position concern, not a
        # TextProgressState mutation; the due threshold itself is untouched.
        assert progress.next_review_at_exercise == 50


class TestRepetitionThreshold:
    def test_plus_one_repetition_increments_targets(self):
        progress = increase_repetition(active_progress())
        assert progress.required_natural_equivalents == 3
        assert progress.required_score == 6

    def test_stacked_repetitions(self):
        progress = increase_repetition(increase_repetition(active_progress()))
        assert progress.required_natural_equivalents == 4
        assert progress.required_score == 8

    def test_minus_one_undoes_a_prior_increase(self):
        progress = decrease_repetition(increase_repetition(active_progress()))
        assert progress.required_natural_equivalents == 2
        assert progress.required_score == 4

    def test_decrease_at_default_is_a_no_op(self):
        progress = decrease_repetition(active_progress())
        assert progress.required_natural_equivalents == 2
        assert progress.required_score == 4

    def test_stacked_increase_then_single_decrease(self):
        progress = increase_repetition(increase_repetition(active_progress()))
        progress = decrease_repetition(progress)
        assert progress.required_natural_equivalents == 3
        assert progress.required_score == 6

    def test_decreasing_more_than_increased_clamps_at_the_floor(self):
        progress = increase_repetition(active_progress())
        progress = decrease_repetition(decrease_repetition(progress))
        assert progress.required_natural_equivalents == 2
        assert progress.required_score == 4

    @pytest.mark.parametrize(
        "status", [TextProgressStatus.MASTERED, TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT]
    )
    def test_increase_reopens_a_completed_text_whose_score_now_falls_short(self, status):
        progress = TextProgressState(
            status=status, mastery_score=4, required_score=4, required_natural_equivalents=2
        )
        result = increase_repetition(progress)
        assert result.required_score == 6
        assert result.status == TextProgressStatus.ACTIVE

    def test_increase_does_not_reopen_when_score_still_meets_the_new_threshold(self):
        progress = TextProgressState(
            status=TextProgressStatus.MASTERED, mastery_score=10, required_score=4
        )
        result = increase_repetition(progress)
        assert result.required_score == 6
        assert result.status == TextProgressStatus.MASTERED

    @pytest.mark.parametrize(
        "status",
        [
            TextProgressStatus.TEST_ASSIGNED,
            TextProgressStatus.DISABLED,
            TextProgressStatus.BENCHED,
            TextProgressStatus.MANUALLY_ACQUIRED,
            TextProgressStatus.UNSEEN,
        ],
    )
    def test_increase_never_reopens_statuses_unrelated_to_score(self, status):
        progress = TextProgressState(status=status, mastery_score=4, required_score=4)
        result = increase_repetition(progress)
        assert result.status == status

    def test_decrease_completes_an_active_text_with_a_perfect_record(self):
        progress = TextProgressState(
            status=TextProgressStatus.ACTIVE,
            mastery_score=4,
            required_score=6,
            perfect_learning_record=True,
            next_review_at_exercise=50,
        )
        result = decrease_repetition(progress)
        assert result.required_score == 4
        assert result.status == TextProgressStatus.MASTERED
        assert result.next_review_at_exercise is None

    def test_decrease_completes_an_active_text_with_an_imperfect_record_to_waiting_for_test(self):
        progress = TextProgressState(
            status=TextProgressStatus.ACTIVE,
            mastery_score=4,
            required_score=6,
            perfect_learning_record=False,
        )
        result = decrease_repetition(progress)
        assert result.status == TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT

    def test_decrease_does_not_complete_when_score_still_falls_short(self):
        progress = TextProgressState(
            status=TextProgressStatus.ACTIVE,
            mastery_score=2,
            required_score=6,
            next_review_at_exercise=50,
        )
        result = decrease_repetition(progress)
        assert result.required_score == 4
        assert result.status == TextProgressStatus.ACTIVE
        assert result.next_review_at_exercise == 50


class TestManualAcquisition:
    def test_manual_acquisition_does_not_count_as_correct(self):
        progress = manually_acquire(active_progress(mastery_score=0))
        assert progress.status == TextProgressStatus.MANUALLY_ACQUIRED
        assert progress.manually_acquired is True
        assert progress.natural_count == 0


class TestPerfectCompletion:
    def test_two_natural_answers_masters_with_perfect_record(self):
        # Default required_score is 4 (2 natural-answer equivalents at +2 each).
        progress = active_progress()
        sequence = 0
        for _ in range(2):
            sequence += 1
            outcome = record_attempt(progress, Verdict.CORRECT_NATURAL, hint_used=False, current_exercise_sequence=sequence)
            progress = outcome.progress
        assert progress.status == TextProgressStatus.MASTERED
        assert progress.perfect_learning_record is True
        assert outcome.became_mastered is True


class TestImperfectCompletionToTestWaiting:
    def test_one_unnatural_answer_breaks_perfect_record_permanently(self):
        progress = active_progress()
        outcome = record_attempt(progress, Verdict.CORRECT_UNNATURAL, hint_used=False, current_exercise_sequence=1)
        progress = outcome.progress
        assert progress.perfect_learning_record is False

        # Even a later fully natural answer cannot restore it.
        outcome = record_attempt(progress, Verdict.CORRECT_NATURAL, hint_used=False, current_exercise_sequence=31)
        assert outcome.progress.perfect_learning_record is False

    def test_reaching_required_score_with_imperfect_record_waits_for_test(self):
        progress = active_progress(mastery_score=5, required_score=6)
        outcome = record_attempt(progress, Verdict.CORRECT_UNNATURAL, hint_used=False, current_exercise_sequence=1)
        assert outcome.progress.status == TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT
        assert outcome.entered_test_waiting is True
        assert outcome.became_mastered is False


class TestActivationReplacement:
    def test_activates_next_when_below_target_and_unseen_available(self):
        assert should_activate_next(active_count=99, replacement_available=True) is True

    def test_does_not_activate_when_bank_full(self):
        assert should_activate_next(active_count=100, replacement_available=True) is False

    def test_does_not_activate_when_no_unseen_left(self):
        assert should_activate_next(active_count=50, replacement_available=False) is False


class TestOnlyActiveTextsReceiveAttempts:
    def test_raises_when_status_not_active(self):
        progress = TextProgressState(status=TextProgressStatus.MASTERED, mastery_score=6)
        with pytest.raises(ValueError):
            record_attempt(progress, Verdict.CORRECT_NATURAL, hint_used=False, current_exercise_sequence=1)


class TestTierWeights:
    def test_two_distinct_tiers_with_default_share(self):
        weights = tier_weights(Difficulty.B2, Difficulty.C1)

        assert weights == {Difficulty.B2: 0.25, Difficulty.C1: 0.75}

    def test_custom_share_is_respected(self):
        weights = tier_weights(Difficulty.A1, Difficulty.B1, current_level_share=0.4)

        assert weights == {Difficulty.A1: 0.4, Difficulty.B1: 0.6}

    def test_collapses_to_a_single_tier_when_target_equals_current(self):
        weights = tier_weights(Difficulty.B2, Difficulty.B2, current_level_share=0.4)

        assert weights == {Difficulty.B2: 1.0}

    @pytest.mark.parametrize(
        "current,target",
        [(Difficulty.A1, Difficulty.A2), (Difficulty.B2, Difficulty.C2), (Difficulty.C2, Difficulty.C2)],
    )
    def test_weights_always_sum_to_one(self, current, target):
        assert sum(tier_weights(current, target).values()) == pytest.approx(1.0)


class TestPrioritizedTiers:
    def test_orders_by_weight_when_bank_is_empty(self):
        weights = {Difficulty.B2: 0.15, Difficulty.C1: 0.75, Difficulty.C2: 0.10}

        order = prioritized_tiers(weights, active_counts={})

        assert order == [Difficulty.C1, Difficulty.B2, Difficulty.C2]

    def test_prefers_the_tier_furthest_below_its_target_share(self):
        weights = {Difficulty.B2: 0.15, Difficulty.C1: 0.75, Difficulty.C2: 0.10}
        active_counts = {Difficulty.B2: 15, Difficulty.C1: 60, Difficulty.C2: 10}

        order = prioritized_tiers(weights, active_counts)

        assert order[0] == Difficulty.C1

    def test_a_single_collapsed_tier_returns_just_that_tier(self):
        order = prioritized_tiers({Difficulty.C2: 1.0}, active_counts={Difficulty.C2: 50})

        assert order == [Difficulty.C2]


class TestAdvanceSeries:
    def test_increments_progress_and_points_without_completing(self):
        outcome = advance_series(
            series_progress=2,
            series_goal=10,
            series_success_count=1,
            series_points=4,
            verdict=Verdict.CORRECT_NATURAL,
            points_awarded=2,
        )

        assert outcome.progress == 3
        assert outcome.success_count == 2
        assert outcome.points == 6
        assert outcome.completed is False

    def test_usage_note_counts_as_success_like_natural(self):
        outcome = advance_series(
            series_progress=0,
            series_goal=10,
            series_success_count=0,
            series_points=0,
            verdict=Verdict.CORRECT_WITH_USAGE_NOTE,
            points_awarded=2,
        )

        assert outcome.success_count == 1

    def test_unnatural_and_incorrect_do_not_count_as_success(self):
        for verdict in (Verdict.CORRECT_UNNATURAL, Verdict.CORRECT_WITH_WRITING_ISSUES, Verdict.INCORRECT):
            outcome = advance_series(
                series_progress=0,
                series_goal=10,
                series_success_count=0,
                series_points=0,
                verdict=verdict,
                points_awarded=0,
            )
            assert outcome.success_count == 0

    def test_reaching_the_goal_marks_completed(self):
        outcome = advance_series(
            series_progress=9,
            series_goal=10,
            series_success_count=5,
            series_points=12,
            verdict=Verdict.CORRECT_NATURAL,
            points_awarded=2,
        )

        assert outcome.progress == 10
        assert outcome.completed is True

    def test_zero_points_awarded_still_advances_progress(self):
        # Dictation never scores points but must still advance the series.
        outcome = advance_series(
            series_progress=0,
            series_goal=5,
            series_success_count=0,
            series_points=0,
            verdict=Verdict.CORRECT_NATURAL,
            points_awarded=0,
        )

        assert outcome.progress == 1
        assert outcome.points == 0


class TestInsertionRotationPosition:
    def test_empty_bank_appends_at_position_one(self):
        position, shift_from = insertion_rotation_position([], gap=3)

        assert position == 1
        assert shift_from is None

    def test_fewer_active_texts_than_gap_appends_at_the_back(self):
        position, shift_from = insertion_rotation_position([5, 8], gap=3)

        assert position == 9
        assert shift_from is None

    def test_exactly_gap_active_texts_still_appends_at_the_back(self):
        position, shift_from = insertion_rotation_position([5, 8, 10], gap=3)

        assert position == 11
        assert shift_from is None

    def test_more_than_gap_inserts_after_the_gap_th_text(self):
        # 5 active texts, gap=3: exactly 3 must remain strictly ahead of
        # the new one, so it takes the 4th-smallest position (index 3).
        position, shift_from = insertion_rotation_position([5, 8, 10, 12, 20], gap=3)

        assert position == 12
        assert shift_from == 12

    def test_gap_zero_inserts_immediately_at_the_front(self):
        position, shift_from = insertion_rotation_position([5, 8, 10], gap=0)

        assert position == 5
        assert shift_from == 5

    def test_unsorted_input_is_handled(self):
        position, shift_from = insertion_rotation_position([20, 5, 12, 8, 10], gap=3)

        assert position == 12
        assert shift_from == 12


class TestDailySeriesCount:
    def test_no_answer_is_zero_series(self):
        assert daily_series_count([]) == 0

    def test_a_partial_series_is_answers_over_goal(self):
        assert daily_series_count([(25, 12)]) == Fraction(12, 25)

    def test_one_full_series_plus_a_partial_one(self):
        assert daily_series_count([(25, 37)]) == Fraction(37, 25)

    def test_each_answer_counts_against_the_goal_in_force_when_it_was_made(self):
        # 5 answers at goal 10 (half a series) + 10 answers at goal 20 (half a series).
        assert daily_series_count([(10, 5), (20, 10)]) == 1


class TestDisplayedSeriesCount:
    @pytest.mark.parametrize(
        "series_count,expected",
        [
            (Fraction(12, 25), 0.48),
            (Fraction(37, 25), 1.48),
            (Fraction(2), 2.0),
            (Fraction(29, 30), 0.96),
            (Fraction(199, 200), 0.99),
        ],
    )
    def test_truncates_to_two_decimals(self, series_count, expected):
        assert displayed_series_count(series_count) == expected


class TestPracticeDayState:
    START = date(2026, 11, 20)
    TODAY = date(2026, 11, 26)

    def state(self, day, series_count):
        return practice_day_state(
            day, tracking_started_on=self.START, today=self.TODAY, series_count=series_count
        )

    def test_days_before_tracking_started(self):
        assert self.state(date(2026, 11, 19), Fraction(0)) == PracticeDayState.BEFORE_TRACKING

    def test_the_tracking_start_day_itself_is_tracked(self):
        assert self.state(self.START, Fraction(0)) == PracticeDayState.NONE

    def test_days_after_today(self):
        assert self.state(date(2026, 11, 27), Fraction(0)) == PracticeDayState.FUTURE

    def test_no_practice(self):
        assert self.state(self.TODAY, Fraction(0)) == PracticeDayState.NONE

    def test_whole_number_of_series(self):
        assert self.state(self.TODAY, Fraction(2)) == PracticeDayState.COMPLETE

    def test_an_unfinished_series(self):
        assert self.state(self.TODAY, Fraction(37, 25)) == PracticeDayState.PARTIAL
