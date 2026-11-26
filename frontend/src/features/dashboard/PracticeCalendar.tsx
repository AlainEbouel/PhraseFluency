import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { fetchPracticeCalendar, fetchSeriesSettings } from "../../api/learning";
import type { PracticeCalendar as PracticeCalendarData, PracticeCalendarDay } from "../../types/learning";

const WEEKDAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];

const MONTH_FORMAT = new Intl.DateTimeFormat("fr-CA", { month: "long", year: "numeric" });
const DAY_FORMAT = new Intl.DateTimeFormat("fr-CA", { weekday: "long", day: "numeric", month: "long" });

interface YearMonth {
  year: number;
  month: number;
}

function localIsoDate(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

// "YYYY-MM-DD" parsed as a local date: new Date("YYYY-MM-DD") would be UTC midnight, the day before in America/*.
function parseIsoDate(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function monthKey({ year, month }: YearMonth): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

function shiftMonth({ year, month }: YearMonth, delta: number): YearMonth {
  const shifted = new Date(year, month - 1 + delta, 1);
  return { year: shifted.getFullYear(), month: shifted.getMonth() + 1 };
}

function cellValue(day: PracticeCalendarDay): string {
  switch (day.state) {
    case "NONE":
      return "0";
    case "COMPLETE":
      return String(Math.round(day.series_count));
    case "PARTIAL":
      return day.series_count.toFixed(2);
    default:
      return "";
  }
}

function cellDescription(day: PracticeCalendarDay): string {
  const label = DAY_FORMAT.format(parseIsoDate(day.day));
  switch (day.state) {
    case "BEFORE_TRACKING":
      return `${label} : avant le début du suivi`;
    case "FUTURE":
      return label;
    case "NONE":
      return `${label} : aucune question`;
    default:
      return `${label} : ${cellValue(day)} série(s), ${day.answer_count} question(s)`;
  }
}

export function PracticeCalendar() {
  const [shown, setShown] = useState<YearMonth>(() => {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() + 1 };
  });
  const [calendar, setCalendar] = useState<PracticeCalendarData | null>(null);
  const [seriesGoal, setSeriesGoal] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSeriesSettings()
      .then((settings) => setSeriesGoal(settings.series_goal))
      .catch(() => setSeriesGoal(null));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    fetchPracticeCalendar(shown.year, shown.month)
      .then((data) => {
        if (!cancelled) setCalendar(data);
      })
      .catch(() => {
        if (!cancelled) setError("Impossible de charger le calendrier.");
      });
    return () => {
      cancelled = true;
    };
  }, [shown]);

  const shownKey = monthKey(shown);
  const canGoBack = calendar !== null && shownKey > calendar.first_month.slice(0, 7);
  const canGoForward = calendar !== null && shownKey < calendar.current_month.slice(0, 7);
  const isCurrentData = calendar !== null && monthKey(calendar) === shownKey;
  const leadingBlanks = (new Date(shown.year, shown.month - 1, 1).getDay() + 6) % 7;
  const today = localIsoDate(new Date());

  return (
    <section className="card practice-calendar" aria-labelledby="practice-calendar-title">
      <div className="practice-calendar-header">
        <div>
          <h2 id="practice-calendar-title">Séries par jour</h2>
          {seriesGoal !== null && (
            <p className="practice-calendar-subtitle">Objectif actuel : 1 série = {seriesGoal} questions</p>
          )}
        </div>
        <div className="practice-calendar-nav">
          <button
            type="button"
            className="icon-only-button"
            onClick={() => setShown((current) => shiftMonth(current, -1))}
            disabled={!canGoBack}
            aria-label="Mois précédent"
          >
            <ChevronLeft />
          </button>
          <span className="practice-calendar-month">
            {MONTH_FORMAT.format(new Date(shown.year, shown.month - 1, 1))}
          </span>
          <button
            type="button"
            className="icon-only-button"
            onClick={() => setShown((current) => shiftMonth(current, 1))}
            disabled={!canGoForward}
            aria-label="Mois suivant"
          >
            <ChevronRight />
          </button>
        </div>
      </div>

      {error && <p className="error-text">{error}</p>}

      <div className="practice-calendar-grid" aria-busy={!isCurrentData}>
        {WEEKDAYS.map((weekday) => (
          <div key={weekday} className="practice-calendar-weekday" aria-hidden="true">
            {weekday}
          </div>
        ))}
        {isCurrentData &&
          Array.from({ length: leadingBlanks }, (_, index) => (
            <div key={`blank-${index}`} className="practice-calendar-blank" aria-hidden="true" />
          ))}
        {isCurrentData &&
          calendar.days.map((day) => (
            <div
              key={day.day}
              className={`practice-day practice-day-${day.state.toLowerCase().replace("_", "-")}${
                day.day === today ? " practice-day-today" : ""
              }`}
              title={cellDescription(day)}
              aria-label={cellDescription(day)}
              role="img"
            >
              <span className="practice-day-number">{Number(day.day.slice(8))}</span>
              <span className="practice-day-value">{cellValue(day)}</span>
            </div>
          ))}
      </div>

      <ul className="practice-calendar-legend">
        <li>
          <span className="practice-legend-swatch practice-day-none" aria-hidden="true" />
          Aucune question
        </li>
        <li>
          <span className="practice-legend-swatch practice-day-complete" aria-hidden="true" />
          Séries complètes
        </li>
        <li>
          <span className="practice-legend-swatch practice-day-partial" aria-hidden="true" />
          Série incomplète
        </li>
        <li>
          <span className="practice-legend-swatch practice-day-before-tracking" aria-hidden="true" />
          Avant le suivi
        </li>
      </ul>
    </section>
  );
}
