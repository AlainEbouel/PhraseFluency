export type TextProgressStatus =
  | "UNSEEN"
  | "ACTIVE"
  | "WAITING_FOR_TEST_ASSIGNMENT"
  | "TEST_ASSIGNED"
  | "MASTERED"
  | "MANUALLY_ACQUIRED"
  | "DISABLED"
  | "BENCHED";

export type Verdict =
  | "CORRECT_NATURAL"
  | "CORRECT_WITH_USAGE_NOTE"
  | "CORRECT_UNNATURAL"
  | "CORRECT_WITH_WRITING_ISSUES"
  | "INCORRECT";

export type Difficulty = "A1" | "A2" | "B1" | "B2" | "C1" | "C2";

export interface Progress {
  status: TextProgressStatus;
  mastery_score: number;
  required_score: number;
  required_natural_equivalents: number;
  natural_count: number;
  unnatural_count: number;
  writing_issue_count: number;
  incorrect_count: number;
  hint_count: number;
  perfect_learning_record: boolean;
}

export interface Exercise {
  text_id: string;
  french_text: string;
  is_review: boolean;
  draft: string | null;
  hint_level: number;
  hints_revealed: string[];
  progress: Progress;
  series_progress: number;
  series_goal: number;
}

export interface NoExerciseAvailable {
  available: false;
  message: string;
}

export interface LevelRequired {
  requires_level_selection: true;
}

export interface SubmitResult {
  committed: true;
  verdict: Verdict;
  points_awarded: number;
  corrected_answer: string | null;
  usage_note_alternative: string | null;
  feedback: string;
  writing_issues: string[];
  preferred_translation: string;
  alternatives: string[];
  patterns: string[];
  error_categories: string[];
  progress: Progress;
  new_tests_created: number;
  difficulty: Difficulty;
  series_progress: number;
  series_goal: number;
  series_success_count: number;
  series_points: number;
  series_completed: boolean;
}

export interface PendingSubmitResult {
  committed: false;
  verdict: Verdict;
  feedback: string;
  writing_issues: string[];
  difficulty: Difficulty;
}

export interface LevelSettings {
  accepted: true;
  current_level: Difficulty | null;
  target_level: Difficulty | null;
  current_level_share: number;
}

export interface LevelSettingsRejected {
  accepted: false;
  message: string;
  suggested_target_level: Difficulty;
}

export interface SeriesSettings {
  series_goal: number;
}

export interface InsertionSettings {
  new_text_insertion_gap: number;
}

export interface ReportTextResult {
  confirmed: boolean;
}

export interface ExploreResult {
  verdict: Verdict;
  meaning_preserved: boolean;
  corrected_answer: string | null;
  usage_note_alternative: string | null;
  feedback: string;
  writing_issues: string[];
}

export type PracticeDayState = "BEFORE_TRACKING" | "FUTURE" | "NONE" | "COMPLETE" | "PARTIAL";

export interface PracticeCalendarDay {
  day: string;
  state: PracticeDayState;
  series_count: number;
  answer_count: number;
}

export interface PracticeCalendar {
  year: number;
  month: number;
  first_month: string;
  current_month: string;
  days: PracticeCalendarDay[];
}
