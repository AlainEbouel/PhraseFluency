import { useEffect, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, GraduationCap } from "lucide-react";
import { Link } from "react-router-dom";
import {
  confirmImport,
  createAdminUser,
  disableText,
  disableTextEverywhere,
  disableTextForUser,
  disableUser,
  enableText,
  enableUser,
  fetchAdminTexts,
  fetchAdminUserTextBank,
  fetchAdminUsers,
  fetchImportBatches,
  previewDuplicateTexts,
  previewImport,
  previewSharedSentenceTexts,
  resolveDuplicateTexts,
} from "../../api/admin";
import type {
  AdminTextSummary,
  AdminUser,
  AdminUserTextBankItem,
  DuplicatesPreview,
  ImportBatch,
  ImportPreview,
  SharedSentencesPreview,
} from "../../api/admin";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { DIFFICULTY_LABELS, DIFFICULTY_ORDER, DIFFICULTY_PILL } from "../../constants/difficulty";
import {
  TEXT_PROGRESS_STATUS_LABELS,
  TEXT_PROGRESS_STATUS_ORDER,
  TEXT_PROGRESS_STATUS_PILL,
} from "../../constants/textProgressStatus";
import { useAuth } from "../auth/AuthContext";

const CEFR_LEVELS = Object.keys(DIFFICULTY_LABELS);

// Mirrors DEFAULT_ACTIVE_BANK_SIZE in backend/app/modules/learning/engine.py.
const ACTIVE_BANK_TARGET = 100;

type Tab = "texts" | "imports" | "users";

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("texts");

  return (
    <div className="admin-page">
      <div className="page-header">
        <div>
          <h1>Administration</h1>
          <p className="page-subtitle">Contenu, imports et utilisateurs.</p>
        </div>
        <Link to="/learn" className="primary-button page-header-cta">
          <GraduationCap /> Continuer l'apprentissage
        </Link>
      </div>
      <div className="admin-tabs">
        <button className={tab === "texts" ? "active" : ""} onClick={() => setTab("texts")}>
          Textes
        </button>
        <button className={tab === "imports" ? "active" : ""} onClick={() => setTab("imports")}>
          Imports
        </button>
        <button className={tab === "users" ? "active" : ""} onClick={() => setTab("users")}>
          Utilisateurs
        </button>
      </div>

      {tab === "texts" && <TextsTab />}
      {tab === "imports" && <ImportsTab />}
      {tab === "users" && <UsersTab />}
    </div>
  );
}

function TextsTab() {
  const [texts, setTexts] = useState<AdminTextSummary[] | null>(null);
  const [search, setSearch] = useState("");
  const [dupLevel, setDupLevel] = useState(CEFR_LEVELS[0]);
  const [dupPreview, setDupPreview] = useState<DuplicatesPreview | null>(null);
  const [isCheckingDup, setIsCheckingDup] = useState(false);
  const [isResolvingDup, setIsResolvingDup] = useState(false);
  const [showResolveConfirm, setShowResolveConfirm] = useState(false);
  const [dupError, setDupError] = useState<string | null>(null);
  const [sentencePreview, setSentencePreview] = useState<SharedSentencesPreview | null>(null);
  const [isCheckingSentences, setIsCheckingSentences] = useState(false);
  const [sentenceError, setSentenceError] = useState<string | null>(null);
  const [disableTarget, setDisableTarget] = useState<{ id: string; french_text: string; affected_user_count: number } | null>(null);
  const [isDisablingTarget, setIsDisablingTarget] = useState(false);

  function reload() {
    fetchAdminTexts(search || undefined).then(setTexts).catch(() => setTexts([]));
  }

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function toggle(text: AdminTextSummary) {
    if (text.enabled) {
      await disableText(text.id);
    } else {
      await enableText(text.id);
    }
    reload();
  }

  async function checkDuplicates() {
    setDupError(null);
    setIsCheckingDup(true);
    try {
      const result = await previewDuplicateTexts(dupLevel);
      setDupPreview(result);
    } catch {
      setDupError("Impossible de vérifier les doublons pour le moment.");
    } finally {
      setIsCheckingDup(false);
    }
  }

  async function handleResolveDuplicates() {
    setShowResolveConfirm(false);
    setIsResolvingDup(true);
    try {
      await resolveDuplicateTexts(dupLevel);
      await checkDuplicates();
      reload();
    } catch {
      setDupError("La suppression des doublons a échoué.");
    } finally {
      setIsResolvingDup(false);
    }
  }

  async function checkSharedSentences() {
    setSentenceError(null);
    setIsCheckingSentences(true);
    try {
      const result = await previewSharedSentenceTexts(dupLevel);
      setSentencePreview(result);
    } catch {
      setSentenceError("Impossible de vérifier les phrases communes pour le moment.");
    } finally {
      setIsCheckingSentences(false);
    }
  }

  async function handleDisableTarget() {
    if (!disableTarget) return;
    setIsDisablingTarget(true);
    try {
      await disableTextEverywhere(disableTarget.id);
      setDisableTarget(null);
      await checkSharedSentences();
      reload();
    } catch {
      setSentenceError("La désactivation a échoué.");
    } finally {
      setIsDisablingTarget(false);
    }
  }

  const totalAffectedUsers = dupPreview?.groups.reduce((sum, g) => sum + g.affected_user_count, 0) ?? 0;

  return (
    <div>
      <div className="card">
        <h2>Détection de doublons</h2>
        <p className="explore-hint">
          Compare les textes actifs d'un niveau CEFR et repère ceux dont le texte français est
          identique (espaces et casse ignorés). Le plus ancien de chaque groupe est conservé, les
          autres sont désactivés — y compris s'ils sont déjà en cours d'utilisation.
        </p>
        <div className="admin-search-row">
          <select value={dupLevel} onChange={(e) => setDupLevel(e.target.value)}>
            {CEFR_LEVELS.map((level) => (
              <option key={level} value={level}>
                {DIFFICULTY_LABELS[level]}
              </option>
            ))}
          </select>
          <button type="button" onClick={checkDuplicates} disabled={isCheckingDup}>
            {isCheckingDup ? "Vérification..." : "Vérifier les doublons"}
          </button>
        </div>
        {dupError && <p className="error-text">{dupError}</p>}
        {dupPreview && (
          <div className="import-preview">
            {dupPreview.groups.length === 0 ? (
              <p className="success-text">Aucun doublon trouvé pour ce niveau.</p>
            ) : (
              <>
                <p>
                  {dupPreview.groups.length} groupe(s) de doublons · {totalAffectedUsers}{" "}
                  utilisateur(s) affecté(s) au total
                </p>
                <ul className="import-preview-list">
                  {dupPreview.groups.map((group, i) => (
                    <li key={i}>
                      {group.french_text} — {group.duplicate_count} doublon(s), {group.affected_user_count}{" "}
                      utilisateur(s) affecté(s)
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => setShowResolveConfirm(true)}
                  disabled={isResolvingDup}
                >
                  {isResolvingDup ? "Suppression..." : "Confirmer la suppression des doublons"}
                </button>
              </>
            )}
          </div>
        )}
        {showResolveConfirm && (
          <ConfirmDialog
            title="Supprimer ces doublons ?"
            message={`${dupPreview?.groups.length ?? 0} texte(s) seront désactivés définitivement, affectant ${totalAffectedUsers} utilisateur(s) — y compris ceux les ayant déjà actifs ou acquis. Cette action est irréversible.`}
            confirmLabel="Supprimer"
            onConfirm={handleResolveDuplicates}
            onCancel={() => setShowResolveConfirm(false)}
          />
        )}
      </div>

      <div className="card">
        <h2>Textes à phrase commune</h2>
        <p className="explore-hint">
          Repère les textes d'un niveau CEFR qui partagent au moins une phrase complète (le reste
          pouvant différer) — utile quand une même mise en situation a été déclinée en plusieurs
          variantes quasi identiques. Rien n'est désactivé automatiquement : chaque texte se
          désactive individuellement, à toi de choisir.
        </p>
        <div className="admin-search-row">
          <select value={dupLevel} onChange={(e) => setDupLevel(e.target.value)}>
            {CEFR_LEVELS.map((level) => (
              <option key={level} value={level}>
                {DIFFICULTY_LABELS[level]}
              </option>
            ))}
          </select>
          <button type="button" onClick={checkSharedSentences} disabled={isCheckingSentences}>
            {isCheckingSentences ? "Vérification..." : "Vérifier les phrases communes"}
          </button>
        </div>
        {sentenceError && <p className="error-text">{sentenceError}</p>}
        {sentencePreview && (
          <div className="import-preview">
            {sentencePreview.groups.length === 0 ? (
              <p className="success-text">Aucune phrase commune trouvée pour ce niveau.</p>
            ) : (
              <p>{sentencePreview.groups.length} groupe(s) trouvé(s)</p>
            )}
            {sentencePreview.groups.map((group, i) => (
              <div key={i} className="card">
                <p>
                  <strong>Phrase commune :</strong> {group.sentence}
                </p>
                <table className="stats-table">
                  <thead>
                    <tr>
                      <th>Texte français</th>
                      <th>Statut</th>
                      <th>Utilisateurs affectés</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {group.texts.map((text) => (
                      <tr key={text.id}>
                        <td>{text.french_text}</td>
                        <td>
                          <span className={text.enabled ? "pill pill-good" : "pill pill-critical"}>
                            {text.enabled ? "Actif" : "Désactivé"}
                          </span>
                        </td>
                        <td>{text.affected_user_count}</td>
                        <td>
                          {text.enabled && (
                            <button
                              type="button"
                              onClick={() => setDisableTarget(text)}
                              disabled={isDisablingTarget}
                            >
                              Désactiver partout
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        )}
        {disableTarget && (
          <ConfirmDialog
            title="Désactiver ce texte partout ?"
            message={`"${disableTarget.french_text}" sera désactivé définitivement, affectant ${disableTarget.affected_user_count} utilisateur(s) — y compris ceux l'ayant déjà actif ou acquis. Cette action est irréversible.`}
            confirmLabel="Désactiver"
            onConfirm={handleDisableTarget}
            onCancel={() => setDisableTarget(null)}
          />
        )}
      </div>

      <div className="admin-search-row">
        <input
          type="text"
          placeholder="Rechercher un texte français..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && reload()}
        />
        <button type="button" onClick={reload}>
          Rechercher
        </button>
      </div>
      <div className="card">
        <table className="stats-table">
          <thead>
            <tr>
              <th>Texte français</th>
              <th>Difficulté</th>
              <th>Type</th>
              <th>Statut</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {texts?.map((text) => (
              <tr key={text.id}>
                <td>{text.french_text}</td>
                <td>{text.difficulty}</td>
                <td>{text.exercise_type}</td>
                <td>
                  <span className={text.enabled ? "pill pill-good" : "pill pill-critical"}>
                    {text.enabled ? "Actif" : "Désactivé"}
                  </span>
                </td>
                <td>
                  <button type="button" onClick={() => toggle(text)}>
                    {text.enabled ? "Désactiver" : "Activer"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ImportsTab() {
  const [batches, setBatches] = useState<ImportBatch[] | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reload() {
    fetchImportBatches().then(setBatches).catch(() => setBatches([]));
  }

  useEffect(() => {
    reload();
  }, []);

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    try {
      const result = await previewImport(file);
      setPreview(result);
    } catch {
      setError("Aperçu de l'import impossible. Vérifiez le format du fichier (CSV/JSON).");
    }
  }

  async function handleConfirm() {
    if (!preview) return;
    setIsImporting(true);
    try {
      await confirmImport(
        preview.filename,
        preview.rows.filter((r) => r.status !== "INVALID")
      );
      setPreview(null);
      reload();
    } catch {
      setError("La confirmation de l'import a échoué.");
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <div>
      <h2>Importer des textes (CSV/JSON)</h2>
      <input type="file" accept=".csv,.json" onChange={handleFileChange} />
      {error && <p className="error-text">{error}</p>}

      {preview && (
        <div className="import-preview">
          <p>
            {preview.valid_count} valide(s) · {preview.duplicate_count} doublon(s) ·{" "}
            {preview.invalid_count} invalide(s) sur {preview.total_rows}
          </p>
          <ul className="import-preview-list">
            {preview.rows.map((row) => (
              <li key={row.row_number} className={`import-row-${row.status.toLowerCase()}`}>
                {row.french_text || "(vide)"} — {row.status}
                {row.errors.length > 0 && ` (${row.errors.join(", ")})`}
              </li>
            ))}
          </ul>
          <button type="button" className="primary-button" onClick={handleConfirm} disabled={isImporting}>
            {isImporting ? "Import..." : `Confirmer l'import de ${preview.valid_count} texte(s)`}
          </button>
        </div>
      )}

      <h2>Historique des imports</h2>
      <div className="card">
        <table className="stats-table">
          <thead>
            <tr>
              <th>Fichier</th>
              <th>Total</th>
              <th>Importés</th>
              <th>Doublons</th>
              <th>Rejetés</th>
            </tr>
          </thead>
          <tbody>
            {batches?.map((batch) => (
              <tr key={batch.id}>
                <td>{batch.filename}</td>
                <td>{batch.total_rows}</td>
                <td>{batch.imported_count}</td>
                <td>{batch.duplicate_count}</td>
                <td>{batch.rejected_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function UsersTab() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"USER" | "ADMIN">("USER");
  const [isCreating, setIsCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);

  function reload() {
    fetchAdminUsers().then(setUsers).catch(() => setUsers([]));
  }

  useEffect(() => {
    reload();
  }, []);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setIsCreating(true);
    setError(null);
    try {
      await createAdminUser(email, password, role);
      setEmail("");
      setPassword("");
      setRole("USER");
      reload();
    } catch {
      setError("Impossible de créer ce compte (email déjà utilisé ?).");
    } finally {
      setIsCreating(false);
    }
  }

  async function toggle(user: AdminUser) {
    setError(null);
    try {
      if (user.is_active) {
        await disableUser(user.id);
      } else {
        await enableUser(user.id);
      }
      reload();
    } catch {
      setError("Impossible de modifier le statut de ce compte.");
    }
  }

  if (selectedUser) {
    return <UserBankView user={selectedUser} onBack={() => setSelectedUser(null)} />;
  }

  return (
    <div>
      <div className="card create-user-card">
        <h2>Créer un compte</h2>
        <form className="create-user-form" onSubmit={handleCreate}>
          <input
            type="email"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <input
            type="password"
            placeholder="Mot de passe"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <select value={role} onChange={(e) => setRole(e.target.value as "USER" | "ADMIN")}>
            <option value="USER">Utilisateur</option>
            <option value="ADMIN">Admin</option>
          </select>
          <button type="submit" className="primary-button" disabled={isCreating}>
            {isCreating ? "Création..." : "Créer"}
          </button>
        </form>
        {error && <p className="error-text">{error}</p>}
      </div>

      <div className="card">
        <table className="stats-table">
          <thead>
            <tr>
              <th>Email</th>
              <th>Rôle</th>
              <th>Statut</th>
              <th>Banque active</th>
              <th>Créé le</th>
              <th>Dernière connexion</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {users?.map((user) => (
              <tr key={user.id}>
                <td>{user.email}</td>
                <td>
                  <span className={user.role === "ADMIN" ? "pill pill-brand" : "pill"}>{user.role}</span>
                </td>
                <td>
                  <span className={user.is_active ? "pill pill-good" : "pill pill-critical"}>
                    {user.is_active ? "Actif" : "Désactivé"}
                  </span>
                </td>
                <td>
                  <span
                    className={
                      user.active_text_count >= ACTIVE_BANK_TARGET ? "pill pill-good" : "pill pill-warning"
                    }
                    title={
                      user.active_text_count < ACTIVE_BANK_TARGET
                        ? "Banque sous la cible — envisager d'importer plus de textes à son niveau."
                        : undefined
                    }
                  >
                    {user.active_text_count}/{ACTIVE_BANK_TARGET}
                  </span>
                </td>
                <td>{new Date(user.created_at).toLocaleDateString()}</td>
                <td>{user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "—"}</td>
                <td>
                  <button type="button" onClick={() => setSelectedUser(user)}>
                    Voir la banque
                  </button>{" "}
                  <button
                    type="button"
                    onClick={() => toggle(user)}
                    disabled={user.id === currentUser?.id}
                    title={user.id === currentUser?.id ? "Vous ne pouvez pas désactiver votre propre compte" : undefined}
                  >
                    {user.is_active ? "Désactiver" : "Activer"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

type BankSortKey = "text" | "level" | "status" | "presented" | "natural" | "incorrect";

interface BankSort {
  key: BankSortKey;
  direction: 1 | -1;
}

const STATUS_ORDER: readonly string[] = TEXT_PROGRESS_STATUS_ORDER;
const LEVEL_ORDER: readonly string[] = DIFFICULTY_ORDER;

// Unknown values sort last instead of first (indexOf would give -1).
function rankIn(order: readonly string[], value: string): number {
  const index = order.indexOf(value);
  return index === -1 ? order.length : index;
}

function normalizeForSearch(value: string): string {
  return value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

function compareBankItems(key: BankSortKey, a: AdminUserTextBankItem, b: AdminUserTextBankItem): number {
  switch (key) {
    case "text":
      return a.french_text.localeCompare(b.french_text, "fr");
    case "level":
      return rankIn(LEVEL_ORDER, a.difficulty) - rankIn(LEVEL_ORDER, b.difficulty);
    case "status":
      return rankIn(STATUS_ORDER, a.status) - rankIn(STATUS_ORDER, b.status);
    case "presented":
      return a.times_presented - b.times_presented;
    case "natural":
      return a.natural_count - b.natural_count;
    case "incorrect":
      return a.incorrect_count - b.incorrect_count;
    default:
      return 0;
  }
}

const TIE_BREAK_KEYS: BankSortKey[] = ["status", "level", "text"];

function SortableHeader({
  label,
  sortKey,
  sort,
  onSort,
}: {
  label: string;
  sortKey: BankSortKey;
  sort: BankSort;
  onSort: (key: BankSortKey) => void;
}) {
  const isSorted = sort.key === sortKey;
  const Icon = !isSorted ? ArrowUpDown : sort.direction === 1 ? ArrowUp : ArrowDown;
  return (
    <th aria-sort={isSorted ? (sort.direction === 1 ? "ascending" : "descending") : "none"}>
      <button
        type="button"
        className={`sortable-header${isSorted ? " is-sorted" : ""}`}
        onClick={() => onSort(sortKey)}
      >
        {label}
        <Icon aria-hidden="true" />
      </button>
    </th>
  );
}

function UserBankView({ user, onBack }: { user: AdminUser; onBack: () => void }) {
  const [items, setItems] = useState<AdminUserTextBankItem[] | null>(null);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<BankSort>({ key: "status", direction: 1 });
  const [hiddenStatuses, setHiddenStatuses] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [confirmTarget, setConfirmTarget] = useState<AdminUserTextBankItem | null>(null);

  function reload() {
    fetchAdminUserTextBank(user.id)
      .then(setItems)
      .catch(() => setItems([]));
  }

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user.id]);

  async function handleDisable() {
    if (!confirmTarget) return;
    setError(null);
    try {
      await disableTextForUser(user.id, confirmTarget.text_id);
      setConfirmTarget(null);
      reload();
    } catch {
      setError("Impossible de désactiver ce texte.");
      setConfirmTarget(null);
    }
  }

  function handleSort(key: BankSortKey) {
    setSort((current) =>
      current.key === key ? { key, direction: current.direction === 1 ? -1 : 1 } : { key, direction: 1 }
    );
  }

  function toggleStatus(status: string) {
    setHiddenStatuses((current) => {
      const next = new Set(current);
      if (next.has(status)) {
        next.delete(status);
      } else {
        next.add(status);
      }
      return next;
    });
  }

  const allItems = items ?? [];
  const statusCounts = new Map<string, number>();
  for (const item of allItems) {
    statusCounts.set(item.status, (statusCounts.get(item.status) ?? 0) + 1);
  }
  const statuses = [
    ...STATUS_ORDER,
    ...[...statusCounts.keys()].filter((status) => !STATUS_ORDER.includes(status)),
  ];

  const needle = normalizeForSearch(search.trim());
  const visibleItems = allItems
    .filter((item) => !hiddenStatuses.has(item.status))
    .filter((item) => !needle || normalizeForSearch(item.french_text).includes(needle))
    .sort((a, b) => {
      const primary = compareBankItems(sort.key, a, b) * sort.direction;
      if (primary !== 0) return primary;
      for (const key of TIE_BREAK_KEYS) {
        const tie = compareBankItems(key, a, b);
        if (tie !== 0) return tie;
      }
      return 0;
    });

  return (
    <div>
      <button type="button" onClick={onBack} className="back-link">
        ← Retour aux utilisateurs
      </button>
      <h2>Banque de {user.email}</h2>

      <section className="card bank-status-summary" aria-labelledby="bank-status-title">
        <div className="bank-status-summary-header">
          <h2 id="bank-status-title">Questions par statut</h2>
          <span className="bank-status-total">Total : {allItems.length}</span>
        </div>
        <ul className="bank-status-list">
          {statuses.map((status) => {
            const count = statusCounts.get(status) ?? 0;
            return (
              <li key={status}>
                <label className={`bank-status-option${count === 0 ? " is-empty" : ""}`}>
                  <input
                    type="checkbox"
                    checked={!hiddenStatuses.has(status)}
                    onChange={() => toggleStatus(status)}
                  />
                  <span className={`pill ${TEXT_PROGRESS_STATUS_PILL[status] ?? "pill"}`}>
                    {TEXT_PROGRESS_STATUS_LABELS[status] ?? status}
                  </span>
                  <span className="bank-status-count">{count}</span>
                </label>
              </li>
            );
          })}
        </ul>
        <div className="bank-status-actions">
          <button type="button" className="link-button" onClick={() => setHiddenStatuses(new Set())}>
            Tout afficher
          </button>
          <button type="button" className="link-button" onClick={() => setHiddenStatuses(new Set(statuses))}>
            Tout masquer
          </button>
        </div>
      </section>

      <div className="admin-search-row">
        <input
          type="search"
          placeholder="Rechercher un texte français..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Rechercher un texte français"
        />
      </div>

      {error && <p className="error-text">{error}</p>}

      <div className="card table-scroll">
        {items !== null && (
          <p className="page-subtitle">
            {visibleItems.length} question(s) affichée(s) sur {allItems.length}
          </p>
        )}
        <table className="stats-table bank-table">
          <thead>
            <tr>
              <SortableHeader label="Texte" sortKey="text" sort={sort} onSort={handleSort} />
              <SortableHeader label="Niveau" sortKey="level" sort={sort} onSort={handleSort} />
              <SortableHeader label="Statut" sortKey="status" sort={sort} onSort={handleSort} />
              <SortableHeader label="Présenté" sortKey="presented" sort={sort} onSort={handleSort} />
              <SortableHeader label="Réponses naturelles" sortKey="natural" sort={sort} onSort={handleSort} />
              <SortableHeader label="Réponses incorrectes" sortKey="incorrect" sort={sort} onSort={handleSort} />
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visibleItems.map((item) => (
              <tr key={item.text_id}>
                <td>{item.french_text}</td>
                <td>
                  <span className={`pill ${DIFFICULTY_PILL[item.difficulty] ?? ""}`}>{item.difficulty}</span>
                </td>
                <td>
                  <span className={`pill ${TEXT_PROGRESS_STATUS_PILL[item.status] ?? "pill"}`}>
                    {TEXT_PROGRESS_STATUS_LABELS[item.status] ?? item.status}
                  </span>
                </td>
                <td>{item.times_presented}</td>
                <td>{item.natural_count}</td>
                <td>{item.incorrect_count}</td>
                <td>
                  {item.status !== "DISABLED" && (
                    <button type="button" onClick={() => setConfirmTarget(item)}>
                      Désactiver
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {items?.length === 0 && <p className="empty-state">Aucun texte pour l'instant.</p>}
        {items !== null && items.length > 0 && visibleItems.length === 0 && (
          <p className="empty-state">Aucune question ne correspond aux statuts ou à la recherche choisis.</p>
        )}
      </div>

      {confirmTarget && (
        <ConfirmDialog
          title="Désactiver ce texte pour cet utilisateur ?"
          message={`"${confirmTarget.french_text}" ne sera plus jamais proposé à ${user.email}. Un nouveau texte de la banque générale prendra automatiquement sa place si ce texte était actif. Cette action est définitive.`}
          confirmLabel="Désactiver"
          onConfirm={handleDisable}
          onCancel={() => setConfirmTarget(null)}
        />
      )}
    </div>
  );
}
