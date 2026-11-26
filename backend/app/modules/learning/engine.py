"""Deterministic pedagogical rules (docs/learning-engine.md).

Pure Python: no FastAPI, SQLAlchemy, or LLM-provider imports. Persistence
and orchestration live in service.py.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction

from app.modules.evaluations.enums import Verdict
from app.modules.learning.enums import PracticeDayState, TextProgressStatus
from app.modules.texts.models import Difficulty

NATURAL_POINTS = 2
IMPERFECT_POINTS = 1
INCORRECT_POINTS = 0
HINT_CAPPED_POINTS = 1

# CORRECT_UNNATURAL/INCORRECT get up to this many "want to improve?" offers
# before submit_answer commits the result unconditionally (product
# decision) — writing-issue retries are unlimited and unaffected.
MAX_RETRIES = 2

DEFAULT_REQUIRED_NATURAL_EQUIVALENTS = 2
DEFAULT_REQUIRED_SCORE = 4
REPETITION_NATURAL_EQUIVALENT_INCREMENT = 1
REPETITION_SCORE_INCREMENT = 2

REVIEW_INTERVAL_INCORRECT = 20
REVIEW_INTERVAL_IMPERFECT = 30
MIN_EXERCISES_BETWEEN_REVIEWS = 10

DEFAULT_ACTIVE_BANK_SIZE = 100

CEFR_ORDER = [
    Difficulty.A1,
    Difficulty.A2,
    Difficulty.B1,
    Difficulty.B2,
    Difficulty.C1,
    Difficulty.C2,
]
DEFAULT_CURRENT_LEVEL_SHARE = 0.25
MAX_CURRENT_LEVEL_SHARE = 0.5

DEFAULT_SERIES_GOAL = 10
MIN_SERIES_GOAL = 1
MAX_SERIES_GOAL = 50

DEFAULT_NEW_TEXT_INSERTION_GAP = 3
MIN_NEW_TEXT_INSERTION_GAP = 0
MAX_NEW_TEXT_INSERTION_GAP = 20

_BASE_POINTS = {
    Verdict.CORRECT_NATURAL: NATURAL_POINTS,
    Verdict.CORRECT_WITH_USAGE_NOTE: NATURAL_POINTS,
    Verdict.CORRECT_UNNATURAL: IMPERFECT_POINTS,
    Verdict.CORRECT_WITH_WRITING_ISSUES: IMPERFECT_POINTS,
    Verdict.INCORRECT: INCORRECT_POINTS,
}

# A usage note is a full success (product decision) — it must score,
# schedule, and count exactly like CORRECT_NATURAL everywhere below.
_FULL_SUCCESS_VERDICTS = (Verdict.CORRECT_NATURAL, Verdict.CORRECT_WITH_USAGE_NOTE)


def points_for_verdict(verdict: Verdict, hint_used: bool) -> int:
    points = _BASE_POINTS[verdict]
    if hint_used:
        points = min(points, HINT_CAPPED_POINTS)
    return points


def is_imperfect(verdict: Verdict, hint_used: bool) -> bool:
    return hint_used or verdict not in _FULL_SUCCESS_VERDICTS


def review_interval_for(verdict: Verdict, hint_used: bool) -> int | None:
    """Exercises-count interval after which a text becomes due again.

    None means the text returns through the normal active rotation
    instead of being scheduled as a review (a fully natural, hint-free
    answer).
    """
    if verdict == Verdict.INCORRECT:
        return REVIEW_INTERVAL_INCORRECT
    if hint_used or verdict in (
        Verdict.CORRECT_UNNATURAL,
        Verdict.CORRECT_WITH_WRITING_ISSUES,
    ):
        return REVIEW_INTERVAL_IMPERFECT
    return None


@dataclass(frozen=True)
class TextProgressState:
    status: TextProgressStatus
    mastery_score: int
    required_score: int = DEFAULT_REQUIRED_SCORE
    required_natural_equivalents: int = DEFAULT_REQUIRED_NATURAL_EQUIVALENTS
    times_presented: int = 0
    natural_count: int = 0
    unnatural_count: int = 0
    writing_issue_count: int = 0
    incorrect_count: int = 0
    hint_count: int = 0
    manually_acquired: bool = False
    perfect_learning_record: bool = True
    next_review_at_exercise: int | None = None
    rotation_position: int = 0


@dataclass(frozen=True)
class AttemptOutcome:
    progress: TextProgressState
    points_awarded: int
    is_imperfect: bool
    became_mastered: bool
    entered_test_waiting: bool


def record_attempt(
    progress: TextProgressState,
    verdict: Verdict,
    hint_used: bool,
    current_exercise_sequence: int,
) -> AttemptOutcome:
    if progress.status != TextProgressStatus.ACTIVE:
        raise ValueError("Only ACTIVE texts can receive a learning attempt")

    points = points_for_verdict(verdict, hint_used)
    imperfect = is_imperfect(verdict, hint_used)
    interval = review_interval_for(verdict, hint_used)

    new_score = progress.mastery_score + points
    new_perfect = progress.perfect_learning_record and not imperfect
    completes_learning = new_score >= progress.required_score

    if completes_learning:
        new_status = (
            TextProgressStatus.MASTERED
            if new_perfect
            else TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT
        )
        next_review = None
    else:
        new_status = TextProgressStatus.ACTIVE
        next_review = (
            current_exercise_sequence + interval if interval is not None else None
        )

    new_progress = replace(
        progress,
        status=new_status,
        mastery_score=new_score,
        times_presented=progress.times_presented + 1,
        natural_count=progress.natural_count
        + (1 if verdict in _FULL_SUCCESS_VERDICTS else 0),
        unnatural_count=progress.unnatural_count
        + (1 if verdict == Verdict.CORRECT_UNNATURAL else 0),
        writing_issue_count=progress.writing_issue_count
        + (1 if verdict == Verdict.CORRECT_WITH_WRITING_ISSUES else 0),
        incorrect_count=progress.incorrect_count
        + (1 if verdict == Verdict.INCORRECT else 0),
        hint_count=progress.hint_count + (1 if hint_used else 0),
        perfect_learning_record=new_perfect,
        next_review_at_exercise=next_review,
    )

    return AttemptOutcome(
        progress=new_progress,
        points_awarded=points,
        is_imperfect=imperfect,
        became_mastered=completes_learning and new_perfect,
        entered_test_waiting=completes_learning and not new_perfect,
    )


_COMPLETED_BY_SCORE_STATUSES = (
    TextProgressStatus.MASTERED,
    TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT,
)


def increase_repetition(progress: TextProgressState) -> TextProgressState:
    new_required_natural_equivalents = (
        progress.required_natural_equivalents + REPETITION_NATURAL_EQUIVALENT_INCREMENT
    )
    new_required_score = progress.required_score + REPETITION_SCORE_INCREMENT
    # Status is derived from score vs. threshold, never set independently:
    # raising the bar can pull a just-completed text back into rotation.
    reopens = (
        progress.status in _COMPLETED_BY_SCORE_STATUSES
        and progress.mastery_score < new_required_score
    )
    return replace(
        progress,
        required_natural_equivalents=new_required_natural_equivalents,
        required_score=new_required_score,
        status=TextProgressStatus.ACTIVE if reopens else progress.status,
    )


def decrease_repetition(progress: TextProgressState) -> TextProgressState:
    # Floored at the defaults rather than tracked separately: nothing else
    # mutates these two fields, so the floor alone already guarantees you
    # can undo exactly as many increases as you made, never fewer.
    new_required_natural_equivalents = max(
        DEFAULT_REQUIRED_NATURAL_EQUIVALENTS,
        progress.required_natural_equivalents - REPETITION_NATURAL_EQUIVALENT_INCREMENT,
    )
    new_required_score = max(
        DEFAULT_REQUIRED_SCORE, progress.required_score - REPETITION_SCORE_INCREMENT
    )
    # Symmetric case: lowering the bar can complete an active text right
    # away - same branch record_attempt uses on a normal completion.
    completes_now = (
        progress.status == TextProgressStatus.ACTIVE
        and progress.mastery_score >= new_required_score
    )
    new_status = progress.status
    next_review = progress.next_review_at_exercise
    if completes_now:
        new_status = (
            TextProgressStatus.MASTERED
            if progress.perfect_learning_record
            else TextProgressStatus.WAITING_FOR_TEST_ASSIGNMENT
        )
        next_review = None
    return replace(
        progress,
        required_natural_equivalents=new_required_natural_equivalents,
        required_score=new_required_score,
        status=new_status,
        next_review_at_exercise=next_review,
    )


def manually_acquire(progress: TextProgressState) -> TextProgressState:
    return replace(
        progress,
        status=TextProgressStatus.MANUALLY_ACQUIRED,
        manually_acquired=True,
        next_review_at_exercise=None,
    )


def disable(progress: TextProgressState) -> TextProgressState:
    return replace(
        progress,
        status=TextProgressStatus.DISABLED,
        next_review_at_exercise=None,
    )


def bench(progress: TextProgressState) -> TextProgressState:
    """Temporarily pull an ACTIVE text out of rotation for tier rebalancing.

    Unlike disable(), this only changes status — mastery_score, counts,
    next_review_at_exercise, and rotation_position are all untouched, so
    reactivate() can resume exactly where the text left off.
    """
    return replace(progress, status=TextProgressStatus.BENCHED)


def reactivate(progress: TextProgressState) -> TextProgressState:
    """Undo bench(): resume with the exact same progress as before."""
    return replace(progress, status=TextProgressStatus.ACTIVE)


def insertion_rotation_position(
    active_positions: list[int], gap: int
) -> tuple[int, int | None]:
    """Where to place a freshly-activated (never-seen-before) text so it
    resurfaces after `gap` other active texts, instead of at the very
    back of the rotation (product decision: inject novelty early rather
    than after up to ~100 exercises).

    Returns (new_position, shift_from). When shift_from is not None, every
    existing active row with rotation_position >= shift_from must be
    bumped by +1 first to make room — the new row then reuses that exact
    value, so exactly `gap` texts remain strictly ahead of it.

    Degrades to today's append-at-the-back behavior (shift_from=None)
    whenever there are `gap` or fewer active texts — so the initial bulk
    fill (onboarding) needs no special case.
    """
    sorted_positions = sorted(active_positions)
    if len(sorted_positions) <= gap:
        return (sorted_positions[-1] if sorted_positions else 0) + 1, None
    insert_at = sorted_positions[gap]
    return insert_at, insert_at


@dataclass(frozen=True)
class SeriesOutcome:
    progress: int
    success_count: int
    points: int
    completed: bool  # True if THIS submission just finished the series


def advance_series(
    *,
    series_progress: int,
    series_goal: int,
    series_success_count: int,
    series_points: int,
    verdict: Verdict,
    points_awarded: int,
) -> SeriesOutcome:
    """One more committed exercise (translation or dictation) toward the
    user's mini-goal series — a presentation layer over the existing
    100-text queue, not a new ordering. Caller resets progress/success/
    points to 0 when `completed` is True, but the RETURNED values are the
    pre-reset ones so the response can show e.g. "10/10", never "0/10".
    """
    progress = series_progress + 1
    success_count = series_success_count + (1 if verdict in _FULL_SUCCESS_VERDICTS else 0)
    points = series_points + points_awarded
    return SeriesOutcome(
        progress=progress,
        success_count=success_count,
        points=points,
        completed=progress >= series_goal,
    )



def daily_series_count(answers_by_goal: Iterable[tuple[int, int]]) -> Fraction:
    """Series completed in one day, from (series_goal, answer_count) pairs.

    Each committed answer is worth 1/goal of the series goal in force when
    it was made, so changing the goal later never rewrites past days.
    Exact arithmetic keeps "is this a whole number of series" reliable.
    """
    return sum((Fraction(count, goal) for goal, count in answers_by_goal), Fraction(0))


def displayed_series_count(series_count: Fraction) -> float:
    """Two decimals, truncated rather than rounded so an unfinished day
    never reads as a whole number (199/200 shows 0.99, never 1.00)."""
    return math.floor(series_count * 100) / 100


def practice_day_state(
    day: date, *, tracking_started_on: date, today: date, series_count: Fraction
) -> PracticeDayState:
    if day < tracking_started_on:
        return PracticeDayState.BEFORE_TRACKING
    if day > today:
        return PracticeDayState.FUTURE
    if series_count == 0:
        return PracticeDayState.NONE
    if series_count.denominator == 1:
        return PracticeDayState.COMPLETE
    return PracticeDayState.PARTIAL

def tier_weights(
    current_level: Difficulty,
    target_level: Difficulty,
    current_level_share: float = DEFAULT_CURRENT_LEVEL_SHARE,
) -> dict[Difficulty, float]:
    """Target share of the active bank for the current and target levels.

    Two tiers only. Collapses to a single 100% tier when target_level
    equals current_level (the escape hatch offered when
    current_level_share would otherwise have to exceed
    MAX_CURRENT_LEVEL_SHARE).
    """
    if target_level == current_level:
        return {current_level: 1.0}
    return {current_level: current_level_share, target_level: 1.0 - current_level_share}


def prioritized_tiers(
    weights: dict[Difficulty, float], active_counts: dict[Difficulty, int]
) -> list[Difficulty]:
    """Weighted tiers ordered most-under-served-first.

    Deficit is each tier's target share of the (hypothetically +1) active
    bank minus how many of that difficulty are active now. Ties keep a
    stable order (target level before the tiers around it would only tie
    at bank size 0, where weight order already prioritizes correctly).
    """
    total_active = sum(active_counts.get(level, 0) for level in weights)

    def deficit(level: Difficulty) -> float:
        return weights[level] * (total_active + 1) - active_counts.get(level, 0)

    return sorted(weights, key=deficit, reverse=True)


def should_activate_next(
    active_count: int,
    replacement_available: bool,
    target_active_count: int = DEFAULT_ACTIVE_BANK_SIZE,
) -> bool:
    return replacement_available and active_count < target_active_count


@dataclass(frozen=True)
class QueueCandidate:
    text_id: str
    next_review_at_exercise: int | None
    rotation_position: int


def select_next(
    candidates: list[QueueCandidate],
    current_exercise_sequence: int,
    last_review_at_exercise: int | None = None,
    min_review_gap: int = MIN_EXERCISES_BETWEEN_REVIEWS,
) -> QueueCandidate | None:
    """Oldest due review first, else the fairest normal-rotation item.

    Due reviews are injected one at a time: once a review has been
    served, another one only becomes eligible after min_review_gap
    further exercises, even if several texts are simultaneously due
    (they stay due and get picked up on a later call). The gap is
    skipped only when a due review is the sole content left to serve.
    """
    due = [
        c
        for c in candidates
        if c.next_review_at_exercise is not None
        and c.next_review_at_exercise <= current_exercise_sequence
    ]
    normal = [c for c in candidates if c.next_review_at_exercise is None]

    gap_satisfied = (
        last_review_at_exercise is None
        or current_exercise_sequence - last_review_at_exercise >= min_review_gap
    )

    if due and (gap_satisfied or not normal):
        return min(due, key=lambda c: (c.next_review_at_exercise, c.rotation_position))

    if normal:
        return min(normal, key=lambda c: c.rotation_position)
    return None
