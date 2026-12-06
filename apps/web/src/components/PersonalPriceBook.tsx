"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Icon } from "@/components/Icon";
import { useI18n } from "@/i18n/context";
import {
  deletePriceBookEntry,
  editPriceBookEntry,
  entryUnitPrice,
  filterPriceBookEntries,
  generatePriceBookId,
  localTodayIso,
  mergeImportBook,
  parsePriceBook,
  PRICE_BOOK_FILE_LIMIT,
  PRICE_BOOK_KEY,
  PRICE_BOOK_LIMIT,
  PriceBookError,
  readPriceBookState,
  replacePriceBook,
  serializePriceBook,
  SHOPPING_UNITS,
  updatePriceBook,
  validatePriceBookDraft,
  type PriceBook,
  type PriceBookDraft,
  type PriceBookDraftFieldError,
  type PriceBookEntry,
  type PriceBookStorageState,
  type ShoppingUnit,
} from "@/lib/shopping";

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

function emptyDraft(locale: string, today: string): PriceBookDraft {
  return {
    name: "",
    barcode: "",
    store: "",
    purchased_on: today,
    price: "",
    quantity: "",
    unit: "g",
    packs: "1",
    currency: locale === "vi" ? "VND" : "USD",
  };
}

function entryToDraft(entry: PriceBookEntry): PriceBookDraft {
  return {
    name: entry.name,
    barcode: entry.barcode,
    store: entry.store,
    purchased_on: entry.purchased_on,
    price: String(entry.price),
    quantity: String(entry.quantity),
    unit: entry.unit,
    packs: String(entry.packs),
    currency: entry.currency,
  };
}

function safeBrowserStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function downloadTextFile(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function importErrorKey(err: unknown): string {
  if (err instanceof PriceBookError) {
    if (err.code === "invalid_date") return "priceBook.error.invalid_date_import";
    if (
      err.code === "file_too_large" ||
      err.code === "invalid_json" ||
      err.code === "invalid_schema" ||
      err.code === "row_limit" ||
      err.code === "invalid_entry" ||
      err.code === "duplicate_id" ||
      err.code === "conflict" ||
      err.code === "book_full"
    ) {
      return `priceBook.error.${err.code}`;
    }
  }
  return "priceBook.error.generic";
}

interface PersonalPriceBookProps {
  onUseEntry: (entry: PriceBookEntry, slot: 0 | 1) => void;
  formatMoney: (amount: number, code: string) => string;
}

export function PersonalPriceBook({ onUseEntry, formatMoney }: PersonalPriceBookProps) {
  const { t, locale, formatNumber, formatDate } = useI18n();
  const [today, setToday] = useState("2026-12-05");
  const [storageState, setStorageState] = useState<PriceBookStorageState>({
    status: "ready",
    book: { schema_version: 1, entries: [] },
  });
  const [draft, setDraft] = useState<PriceBookDraft>(() => emptyDraft(locale, "2026-12-05"));
  const [editingEntry, setEditingEntry] = useState<PriceBookEntry | null>(null);
  const [pendingReplacement, setPendingReplacement] = useState<PriceBookEntry | null>(null);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [confirmingClearCorrupted, setConfirmingClearCorrupted] = useState(false);
  const [pendingFullReplace, setPendingFullReplace] = useState<PriceBook | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<keyof PriceBookDraft, PriceBookDraftFieldError>>>({});
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [writeFailed, setWriteFailed] = useState(false);
  const [filterQuery, setFilterQuery] = useState("");
  const [hydrated, setHydrated] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const formHeadingRef = useRef<HTMLHeadingElement | null>(null);

  const syncFromStorage = useCallback((currentToday: string) => {
    const nextState = readPriceBookState(safeBrowserStorage(), currentToday);
    setStorageState(nextState);
  }, []);

  useEffect(() => {
    const currentToday = localTodayIso();
    setToday(currentToday);
    setDraft((prev) => ({
      ...prev,
      purchased_on: prev.purchased_on === "2026-12-05" ? currentToday : prev.purchased_on,
    }));
    syncFromStorage(currentToday);
    setHydrated(true);

    const onStorage = (event: StorageEvent) => {
      if (event.key === null || event.key === PRICE_BOOK_KEY) {
        syncFromStorage(localTodayIso());
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [syncFromStorage]);

  const currentBook: PriceBook = useMemo(() => {
    if (storageState.status === "ready") return storageState.book;
    return { schema_version: 1, entries: [] };
  }, [storageState]);

  const [sessionEntries, setSessionEntries] = useState<PriceBookEntry[]>([]);
  const activeEntries = storageState.status === "unavailable" ? sessionEntries : currentBook.entries;

  const filteredEntries = useMemo(
    () => filterPriceBookEntries(activeEntries, filterQuery),
    [activeEntries, filterQuery],
  );

  function updateDraftField<K extends keyof PriceBookDraft>(key: K, value: PriceBookDraft[K]) {
    setDraft((prev) => ({ ...prev, [key]: value }));
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
    setPendingReplacement(null);
  }

  function resetForm(nextToday = today) {
    setEditingEntry(null);
    setPendingReplacement(null);
    setFieldErrors({});
    setDraft(emptyDraft(locale, nextToday));
  }

  function commitBookMutation(
    mutate: (book: PriceBook) => PriceBook,
    onSessionMutate: (entries: PriceBookEntry[]) => PriceBookEntry[],
  ): PriceBook | null {
    setWriteFailed(false);
    if (storageState.status === "unavailable") {
      const nextEntries = onSessionMutate(sessionEntries);
      if (nextEntries.length > PRICE_BOOK_LIMIT) {
        setErrorMessage(t("priceBook.error.book_full"));
        return null;
      }
      setSessionEntries(nextEntries);
      return { schema_version: 1, entries: nextEntries };
    }
    const storage = safeBrowserStorage();
    if (!storage) {
      setStorageState({ status: "unavailable" });
      setWriteFailed(true);
      return null;
    }
    try {
      const updated = updatePriceBook(storage, localTodayIso(), mutate);
      setStorageState({ status: "ready", book: updated });
      return updated;
    } catch (err) {
      if (err instanceof PriceBookError && (err.code === "book_full" || err.code === "row_limit" || err.code === "conflict" || err.code === "not_found")) {
        setErrorMessage(t(importErrorKey(err) as Parameters<typeof t>[0]));
      } else {
        setWriteFailed(true);
        setErrorMessage(t("priceBook.writeErrorTitle"));
      }
      return null;
    }
  }

  function handleFormSubmit(event: FormEvent) {
    event.preventDefault();
    setStatusMessage(null);
    setErrorMessage(null);

    if (storageState.status === "corrupted") {
      setErrorMessage(t("priceBook.corruptedTitle"));
      return;
    }

    const targetId = editingEntry ? editingEntry.id : generatePriceBookId();
    const validation = validatePriceBookDraft(draft, today, targetId);
    if (!validation.ok) {
      setFieldErrors(validation.errors);
      setErrorMessage(t("priceBook.error.summary"));
      return;
    }

    const nextEntry = validation.entry;
    if (editingEntry) {
      if (JSON.stringify(editingEntry) === JSON.stringify(nextEntry)) {
        setStatusMessage(t("priceBook.status.unchanged", { name: nextEntry.name }));
        resetForm();
        return;
      }
      setPendingReplacement(nextEntry);
      return;
    }

    if (activeEntries.length >= PRICE_BOOK_LIMIT) {
      setErrorMessage(t("priceBook.error.book_full"));
      return;
    }

    const saved = commitBookMutation(
      (book) => ({ schema_version: 1, entries: [nextEntry, ...book.entries] }),
      (entries) => [nextEntry, ...entries],
    );
    if (saved) {
      setStatusMessage(t("priceBook.status.saved", { name: nextEntry.name }));
      resetForm();
    }
  }

  function handleConfirmReplacement() {
    if (!pendingReplacement) return;
    setStatusMessage(null);
    setErrorMessage(null);
    const updatedEntry = pendingReplacement;
    const saved = commitBookMutation(
      (book) => editPriceBookEntry(book, updatedEntry),
      (entries) => entries.map((item) => (item.id === updatedEntry.id ? updatedEntry : item)),
    );
    if (saved) {
      setStatusMessage(t("priceBook.status.updated", { name: updatedEntry.name }));
      resetForm();
    }
  }

  function handleStartEdit(entry: PriceBookEntry) {
    setEditingEntry(entry);
    setPendingReplacement(null);
    setPendingDeleteId(null);
    setFieldErrors({});
    setStatusMessage(null);
    setErrorMessage(null);
    setDraft(entryToDraft(entry));
    formHeadingRef.current?.scrollIntoView({ block: "nearest" });
  }

  function handleConfirmDelete(entry: PriceBookEntry) {
    setStatusMessage(null);
    setErrorMessage(null);
    const saved = commitBookMutation(
      (book) => deletePriceBookEntry(book, entry.id),
      (entries) => entries.filter((item) => item.id !== entry.id),
    );
    if (saved) {
      setPendingDeleteId(null);
      if (editingEntry?.id === entry.id) {
        resetForm();
      }
      setStatusMessage(t("priceBook.status.deleted", { name: entry.name }));
    }
  }

  function handleExportJson(entriesToExport: PriceBookEntry[] = activeEntries) {
    setErrorMessage(null);
    const book: PriceBook = { schema_version: 1, entries: entriesToExport };
    downloadTextFile(
      `shrinkflation-price-book-${today}.json`,
      serializePriceBook(book),
      "application/json;charset=utf-8",
    );
    setStatusMessage(t("priceBook.status.exported", { count: formatNumber(entriesToExport.length) }));
  }

  function handleDownloadRawRecovery() {
    if (storageState.status !== "corrupted") return;
    downloadTextFile(
      `shrinkflation-price-book-raw-${today}.txt`,
      storageState.raw,
      "text/plain;charset=utf-8",
    );
  }

  function handleConfirmClearCorrupted() {
    const storage = safeBrowserStorage();
    if (!storage) {
      setStorageState({ status: "unavailable" });
      setConfirmingClearCorrupted(false);
      return;
    }
    try {
      const empty = replacePriceBook(storage, today, { schema_version: 1, entries: [] });
      setStorageState({ status: "ready", book: empty });
      setConfirmingClearCorrupted(false);
      setStatusMessage(t("priceBook.status.clearedCorrupted"));
      setErrorMessage(null);
    } catch {
      setWriteFailed(true);
      setErrorMessage(t("priceBook.writeErrorTitle"));
    }
  }

  async function handleImportFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setStatusMessage(null);
    setErrorMessage(null);
    setPendingFullReplace(null);

    if (file.size > PRICE_BOOK_FILE_LIMIT) {
      setErrorMessage(t("priceBook.error.file_too_large"));
      return;
    }

    let raw = "";
    try {
      raw = await file.text();
    } catch {
      setErrorMessage(t("priceBook.error.generic"));
      return;
    }

    let incoming: PriceBook;
    try {
      incoming = parsePriceBook(raw, today);
    } catch (err) {
      setErrorMessage(t(importErrorKey(err) as Parameters<typeof t>[0]));
      return;
    }

    if (storageState.status === "corrupted") {
      setErrorMessage(t("priceBook.corruptedTitle"));
      return;
    }

    if (storageState.status === "unavailable") {
      try {
        const merged = mergeImportBook(
          { schema_version: 1, entries: sessionEntries },
          incoming,
        );
        setSessionEntries(merged.book.entries);
        setStatusMessage(
          t("priceBook.status.imported", {
            added: formatNumber(merged.added),
            skipped: formatNumber(merged.skippedDuplicates),
          }),
        );
      } catch (err) {
        if (err instanceof PriceBookError && err.code === "conflict") {
          setPendingFullReplace(incoming);
        }
        setErrorMessage(t(importErrorKey(err) as Parameters<typeof t>[0]));
      }
      return;
    }

    const storage = safeBrowserStorage();
    if (!storage) {
      setStorageState({ status: "unavailable" });
      setWriteFailed(true);
      return;
    }

    try {
      let mergeStats = { added: 0, skippedDuplicates: 0 };
      const updated = updatePriceBook(storage, today, (current) => {
        const result = mergeImportBook(current, incoming);
        mergeStats = { added: result.added, skippedDuplicates: result.skippedDuplicates };
        return result.book;
      });
      setStorageState({ status: "ready", book: updated });
      setStatusMessage(
        t("priceBook.status.imported", {
          added: formatNumber(mergeStats.added),
          skipped: formatNumber(mergeStats.skippedDuplicates),
        }),
      );
    } catch (err) {
      if (err instanceof PriceBookError && err.code === "conflict") {
        setPendingFullReplace(incoming);
        setErrorMessage(t("priceBook.error.conflict"));
      } else if (err instanceof PriceBookError) {
        setErrorMessage(t(importErrorKey(err) as Parameters<typeof t>[0]));
      } else {
        setWriteFailed(true);
        setErrorMessage(t("priceBook.writeErrorTitle"));
      }
    }
  }

  function handleConfirmFullReplace() {
    if (!pendingFullReplace) return;
    setStatusMessage(null);
    setErrorMessage(null);
    const incoming = pendingFullReplace;

    if (storageState.status === "unavailable") {
      setSessionEntries(incoming.entries);
      setPendingFullReplace(null);
      setStatusMessage(t("priceBook.status.replacedBook", { count: formatNumber(incoming.entries.length) }));
      return;
    }

    const storage = safeBrowserStorage();
    if (!storage) {
      setWriteFailed(true);
      setErrorMessage(t("priceBook.writeErrorTitle"));
      return;
    }
    try {
      const replaced = replacePriceBook(storage, today, incoming);
      setStorageState({ status: "ready", book: replaced });
      setPendingFullReplace(null);
      setStatusMessage(t("priceBook.status.replacedBook", { count: formatNumber(replaced.entries.length) }));
    } catch {
      setWriteFailed(true);
      setErrorMessage(t("priceBook.writeErrorTitle"));
    }
  }

  return (
    <section
      id="price-book"
      className="space-y-6 border-t border-[var(--hairline)] pt-8"
      aria-labelledby="price-book-title"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="price-book-title" className="font-serif text-2xl font-semibold">
              {t("priceBook.title")}
            </h2>
            <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
              {t("priceBook.userBadge")}
            </span>
          </div>
          <p className="max-w-[70ch] text-sm leading-6 text-[var(--muted)]">
            {t("priceBook.intro")}
          </p>
        </div>
        <p className="num shrink-0 rounded-full border border-[var(--hairline)] bg-[var(--surface)] px-3 py-1 text-xs text-[var(--muted)]">
          {t("priceBook.countBadge", {
            count: formatNumber(activeEntries.length),
            limit: formatNumber(PRICE_BOOK_LIMIT),
          })}
        </p>
      </div>

      <aside className="rounded-2xl border border-[var(--hairline)] bg-[var(--surface-2)] p-4 text-sm leading-6">
        <div className="flex items-start gap-2.5">
          <Icon name="info" size={18} className="mt-0.5 shrink-0 text-[var(--aqua-deep)]" />
          <div className="min-w-0">
            <p className="font-semibold text-[var(--ink)]">{t("priceBook.localNoticeTitle")}</p>
            <p className="mt-1 text-xs leading-5 text-[var(--muted)]">
              {t("priceBook.localNoticeBody")}
            </p>
          </div>
        </div>
      </aside>

      {hydrated && storageState.status === "unavailable" && (
        <div
          role="alert"
          className="space-y-3 rounded-2xl border border-[var(--warn)]/50 bg-[var(--surface)] p-4"
        >
          <div className="flex items-start gap-2.5">
            <Icon name="alert" size={18} className="mt-0.5 shrink-0 text-[var(--warn)]" />
            <div className="min-w-0">
              <p className="text-sm font-semibold text-[var(--ink)]">
                {t("priceBook.storageUnavailableTitle")}
              </p>
              <p className="mt-1 text-xs leading-5 text-[var(--muted)]">
                {t("priceBook.storageUnavailableBody")}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-flat btn-accent"
              onClick={() => handleExportJson(activeEntries)}
            >
              <Icon name="download" size={16} />
              <span>{t("priceBook.exportRecoveryBtn")}</span>
            </button>
          </div>
        </div>
      )}

      {hydrated && storageState.status === "corrupted" && (
        <div
          role="alert"
          className="space-y-3 rounded-2xl border border-[var(--alert)]/60 bg-[var(--surface)] p-4"
        >
          <div className="flex items-start gap-2.5">
            <Icon name="shieldAlert" size={18} className="mt-0.5 shrink-0 text-[var(--alert)]" />
            <div className="min-w-0 space-y-1">
              <p className="text-sm font-semibold text-[var(--ink)]">
                {t("priceBook.corruptedTitle")}
              </p>
              <p className="text-xs leading-5 text-[var(--muted)]">
                {t("priceBook.corruptedBody")}
              </p>
              {storageState.recovered.length > 0 && (
                <p className="text-xs font-medium text-[var(--aqua-deep)]">
                  {t("priceBook.corruptedRecoverable", {
                    valid: formatNumber(storageState.recovered.length),
                    skipped: formatNumber(storageState.skippedCount),
                  })}
                </p>
              )}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-flat btn-accent" onClick={handleDownloadRawRecovery}>
              <Icon name="download" size={16} />
              <span>{t("priceBook.downloadRawBackup")}</span>
            </button>
            {storageState.recovered.length > 0 && (
              <button
                type="button"
                className="btn-flat"
                onClick={() => handleExportJson(storageState.recovered)}
              >
                <Icon name="download" size={16} />
                <span>
                  {t("priceBook.downloadRecovered", {
                    count: formatNumber(storageState.recovered.length),
                  })}
                </span>
              </button>
            )}
            {!confirmingClearCorrupted && (
              <button
                type="button"
                className="btn-flat"
                onClick={() => setConfirmingClearCorrupted(true)}
              >
                {t("priceBook.startFreshBtn")}
              </button>
            )}
          </div>
          {confirmingClearCorrupted && (
            <div className="rounded-xl border border-[var(--alert)]/50 bg-[var(--surface-2)] p-3">
              <p className="text-xs font-medium text-[var(--ink)]">
                {t("priceBook.confirmClearCorrupted")}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-flat btn-accent"
                  onClick={handleConfirmClearCorrupted}
                >
                  {t("priceBook.confirmClearBtn")}
                </button>
                <button
                  type="button"
                  className="btn-flat"
                  onClick={() => setConfirmingClearCorrupted(false)}
                >
                  {t("priceBook.cancelBtn")}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {writeFailed && (
        <div
          role="alert"
          className="space-y-3 rounded-2xl border border-[var(--alert)]/60 bg-[var(--surface)] p-4"
        >
          <div className="flex items-start gap-2.5">
            <Icon name="alert" size={18} className="mt-0.5 shrink-0 text-[var(--alert)]" />
            <div className="min-w-0">
              <p className="text-sm font-semibold text-[var(--ink)]">
                {t("priceBook.writeErrorTitle")}
              </p>
              <p className="mt-1 text-xs leading-5 text-[var(--muted)]">
                {t("priceBook.writeErrorBody")}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-flat btn-accent"
              onClick={() => handleExportJson(activeEntries)}
            >
              <Icon name="download" size={16} />
              <span>{t("priceBook.exportRecoveryBtn")}</span>
            </button>
          </div>
        </div>
      )}

      <form
        onSubmit={handleFormSubmit}
        noValidate
        className="space-y-4 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4 sm:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 ref={formHeadingRef} className="font-serif text-lg font-semibold">
            {editingEntry
              ? t("priceBook.editHeading", { name: editingEntry.name })
              : t("priceBook.addHeading")}
          </h3>
          <span className="text-xs text-[var(--muted)]">{t("priceBook.userBadge")}</span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div className="min-w-0 sm:col-span-2 lg:col-span-1">
            <label htmlFor="pb-name" className="block text-sm">
              {t("priceBook.field.name")}
            </label>
            <input
              id="pb-name"
              className={fieldClass}
              type="text"
              maxLength={120}
              required
              placeholder={t("priceBook.field.namePlaceholder")}
              value={draft.name}
              aria-invalid={Boolean(fieldErrors.name)}
              aria-describedby={fieldErrors.name ? "pb-name-err" : undefined}
              onChange={(e) => updateDraftField("name", e.target.value)}
            />
            {fieldErrors.name && (
              <p id="pb-name-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.name}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-barcode" className="block text-sm">
              {t("priceBook.field.barcode")}
            </label>
            <input
              id="pb-barcode"
              className={fieldClass}
              type="text"
              inputMode="numeric"
              maxLength={32}
              value={draft.barcode}
              aria-invalid={Boolean(fieldErrors.barcode)}
              aria-describedby={fieldErrors.barcode ? "pb-barcode-err" : undefined}
              onChange={(e) => updateDraftField("barcode", e.target.value)}
            />
            {fieldErrors.barcode && (
              <p id="pb-barcode-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.barcode}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-store" className="block text-sm">
              {t("priceBook.field.store")}
            </label>
            <input
              id="pb-store"
              className={fieldClass}
              type="text"
              maxLength={120}
              value={draft.store}
              aria-invalid={Boolean(fieldErrors.store)}
              aria-describedby={fieldErrors.store ? "pb-store-err" : undefined}
              onChange={(e) => updateDraftField("store", e.target.value)}
            />
            {fieldErrors.store && (
              <p id="pb-store-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.store}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-date" className="block text-sm">
              {t("priceBook.field.date")}
            </label>
            <input
              id="pb-date"
              className={fieldClass}
              type="date"
              max={today}
              required
              value={draft.purchased_on}
              aria-invalid={Boolean(fieldErrors.purchased_on)}
              aria-describedby={fieldErrors.purchased_on ? "pb-date-err" : undefined}
              onChange={(e) => updateDraftField("purchased_on", e.target.value)}
            />
            {fieldErrors.purchased_on && (
              <p id="pb-date-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.purchased_on}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-price" className="block text-sm">
              {t("priceBook.field.price")}
            </label>
            <input
              id="pb-price"
              className={fieldClass}
              type="number"
              inputMode="decimal"
              min="0"
              step="any"
              required
              value={draft.price}
              aria-invalid={Boolean(fieldErrors.price)}
              aria-describedby={fieldErrors.price ? "pb-price-err" : undefined}
              onChange={(e) => updateDraftField("price", e.target.value)}
            />
            {fieldErrors.price && (
              <p id="pb-price-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.price}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-currency" className="block text-sm">
              {t("priceBook.field.currency")}
            </label>
            <input
              id="pb-currency"
              className={fieldClass}
              type="text"
              maxLength={3}
              autoCapitalize="characters"
              required
              value={draft.currency}
              aria-invalid={Boolean(fieldErrors.currency)}
              aria-describedby={fieldErrors.currency ? "pb-currency-err" : undefined}
              onChange={(e) => updateDraftField("currency", e.target.value.toUpperCase())}
            />
            {fieldErrors.currency && (
              <p id="pb-currency-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.currency}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-quantity" className="block text-sm">
              {t("priceBook.field.quantity")}
            </label>
            <input
              id="pb-quantity"
              className={fieldClass}
              type="number"
              inputMode="decimal"
              min="0"
              step="any"
              required
              value={draft.quantity}
              aria-invalid={Boolean(fieldErrors.quantity)}
              aria-describedby={fieldErrors.quantity ? "pb-quantity-err" : undefined}
              onChange={(e) => updateDraftField("quantity", e.target.value)}
            />
            {fieldErrors.quantity && (
              <p id="pb-quantity-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.quantity}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-unit" className="block text-sm">
              {t("priceBook.field.unit")}
            </label>
            <select
              id="pb-unit"
              className={fieldClass}
              value={draft.unit}
              aria-invalid={Boolean(fieldErrors.unit)}
              onChange={(e) => updateDraftField("unit", e.target.value as ShoppingUnit)}
            >
              {SHOPPING_UNITS.map((unit) => (
                <option key={unit} value={unit}>
                  {t(`shop.unit.${unit}`)}
                </option>
              ))}
            </select>
            {fieldErrors.unit && (
              <p className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.unit}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="pb-packs" className="block text-sm">
              {t("priceBook.field.packs")}
            </label>
            <input
              id="pb-packs"
              className={fieldClass}
              type="number"
              inputMode="numeric"
              min="1"
              step="1"
              required
              value={draft.packs}
              aria-invalid={Boolean(fieldErrors.packs)}
              aria-describedby={fieldErrors.packs ? "pb-packs-err" : undefined}
              onChange={(e) => updateDraftField("packs", e.target.value)}
            />
            {fieldErrors.packs && (
              <p id="pb-packs-err" className="mt-1 text-xs text-[var(--alert)]">
                {t(`priceBook.error.${fieldErrors.packs}` as Parameters<typeof t>[0])}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="submit" className="btn-flat btn-accent">
            {editingEntry ? t("priceBook.saveEdit") : t("priceBook.saveNew")}
          </button>
          {editingEntry ? (
            <button type="button" className="btn-flat" onClick={() => resetForm()}>
              {t("priceBook.cancelEdit")}
            </button>
          ) : (
            <button type="button" className="btn-flat" onClick={() => resetForm()}>
              {t("priceBook.resetForm")}
            </button>
          )}
        </div>

        {editingEntry && pendingReplacement && (
          <div
            role="region"
            aria-label={t("priceBook.confirmReplaceTitle")}
            className="rounded-xl border border-[var(--aqua-deep)]/50 bg-[var(--surface-2)] p-4"
          >
            <p className="text-sm font-semibold text-[var(--ink)]">
              {t("priceBook.confirmReplaceTitle")}
            </p>
            <p className="mt-1 text-xs leading-5 text-[var(--muted)]">
              {t("priceBook.confirmReplaceBody", {
                name: editingEntry.name,
                oldDate: formatDate(editingEntry.purchased_on),
                oldPrice: formatMoney(editingEntry.price, editingEntry.currency),
                newDate: formatDate(pendingReplacement.purchased_on),
                newPrice: formatMoney(pendingReplacement.price, pendingReplacement.currency),
              })}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-flat btn-accent"
                onClick={handleConfirmReplacement}
              >
                {t("priceBook.confirmReplaceBtn")}
              </button>
              <button
                type="button"
                className="btn-flat"
                onClick={() => setPendingReplacement(null)}
              >
                {t("priceBook.cancelBtn")}
              </button>
            </div>
          </div>
        )}
      </form>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <label htmlFor="pb-filter" className="block text-sm">
            {t("priceBook.searchLabel")}
          </label>
          <input
            id="pb-filter"
            className={fieldClass}
            type="search"
            maxLength={100}
            placeholder={t("priceBook.searchPlaceholder")}
            value={filterQuery}
            onChange={(e) => setFilterQuery(e.target.value)}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-flat"
            onClick={() => handleExportJson(activeEntries)}
          >
            <Icon name="download" size={16} />
            <span>{t("priceBook.exportJson")}</span>
          </button>
          <button
            type="button"
            className="btn-flat"
            onClick={() => fileInputRef.current?.click()}
          >
            <span>{t("priceBook.importJson")}</span>
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            className="sr-only"
            aria-label={t("priceBook.importJson")}
            onChange={handleImportFile}
          />
        </div>
      </div>

      {statusMessage && (
        <p
          role="status"
          aria-live="polite"
          className="rounded-xl border border-[var(--aqua-deep)]/40 bg-[var(--surface-2)] px-4 py-3 text-sm text-[var(--ink)]"
        >
          {statusMessage}
        </p>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="space-y-3 rounded-xl border border-[var(--alert)]/50 bg-[var(--surface)] px-4 py-3 text-sm text-[var(--alert)]"
        >
          <p>{errorMessage}</p>
          {pendingFullReplace && (
            <div className="rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3 text-[var(--ink)]">
              <p className="text-sm font-semibold">{t("priceBook.confirmReplaceBookTitle")}</p>
              <p className="mt-1 text-xs leading-5 text-[var(--muted)]">
                {t("priceBook.confirmReplaceBookBody", {
                  incoming: formatNumber(pendingFullReplace.entries.length),
                  existing: formatNumber(activeEntries.length),
                })}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-flat btn-accent"
                  onClick={handleConfirmFullReplace}
                >
                  {t("priceBook.confirmReplaceBookBtn")}
                </button>
                <button
                  type="button"
                  className="btn-flat"
                  onClick={() => setPendingFullReplace(null)}
                >
                  {t("priceBook.cancelBtn")}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {activeEntries.length === 0 ? (
        <div className="rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-5">
          <p className="font-semibold">{t("priceBook.emptyTitle")}</p>
          <p className="mt-1 text-sm text-[var(--muted)]">{t("priceBook.emptyBody")}</p>
        </div>
      ) : filteredEntries.length === 0 ? (
        <p className="rounded-xl border border-[var(--hairline)] p-5 text-sm">
          {t("priceBook.noFilterMatches")}
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filteredEntries.map((entry) => {
            const unit = entryUnitPrice(entry);
            const isDeleting = pendingDeleteId === entry.id;
            const packLabel =
              entry.packs > 1
                ? t("priceBook.packSummary", {
                    packs: formatNumber(entry.packs),
                    quantity: formatNumber(entry.quantity, { maximumFractionDigits: 4 }),
                    unit: t(`shop.measure.${unit?.dimension ?? entry.unit}` as Parameters<typeof t>[0]),
                  })
                : t("priceBook.singlePackSummary", {
                    quantity: formatNumber(entry.quantity, { maximumFractionDigits: 4 }),
                    unit: entry.unit === "fl_oz" ? "fl oz" : entry.unit,
                  });

            return (
              <article
                key={entry.id}
                className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
                    {t("priceBook.userBadge")}
                  </span>
                  <span className="text-xs text-[var(--muted)]">{entry.currency}</span>
                </div>

                <div className="min-w-0">
                  <h4 className="break-words font-semibold">{entry.name}</h4>
                  <p className="mt-1 break-words text-xs text-[var(--muted)]">
                    {entry.store || t("shop.unknownStore")}
                  </p>
                </div>

                <div className="space-y-1">
                  <p className="num text-xl font-semibold">
                    {formatMoney(entry.price, entry.currency)}
                    <span className="ml-1.5 font-sans text-xs font-normal text-[var(--muted)]">
                      ({entry.packs > 1 ? `${formatNumber(entry.packs)} x ` : ""}
                      {formatNumber(entry.quantity, { maximumFractionDigits: 4 })}{" "}
                      {entry.unit === "fl_oz" ? "fl oz" : entry.unit})
                    </span>
                  </p>
                  {unit && (
                    <p className="num text-xs text-[var(--muted)]">
                      {formatMoney(unit.unitPrice, entry.currency)} / {unit.per}{" "}
                      {t(`shop.measure.${unit.dimension}`)}
                    </p>
                  )}
                  <p className="sr-only">{packLabel}</p>
                </div>

                <p className="text-xs leading-5 text-[var(--muted)]">
                  {t("priceBook.purchasedOn", { date: formatDate(entry.purchased_on) })}
                  {entry.barcode && (
                    <>
                      <br />
                      <span className="num break-all">{entry.barcode}</span>
                    </>
                  )}
                </p>

                {isDeleting ? (
                  <div
                    role="region"
                    aria-label={t("priceBook.confirmDeletePrompt", { name: entry.name })}
                    className="mt-auto rounded-xl border border-[var(--alert)]/50 bg-[var(--surface-2)] p-3"
                  >
                    <p className="text-xs font-medium text-[var(--ink)]">
                      {t("priceBook.confirmDeletePrompt", { name: entry.name })}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        type="button"
                        className="btn-flat btn-accent"
                        onClick={() => handleConfirmDelete(entry)}
                      >
                        {t("priceBook.confirmDeleteBtn")}
                      </button>
                      <button
                        type="button"
                        className="btn-flat"
                        onClick={() => setPendingDeleteId(null)}
                      >
                        {t("priceBook.cancelBtn")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="mt-auto flex flex-wrap gap-2">
                    {([0, 1] as const).map((slot) => (
                      <button
                        key={slot}
                        type="button"
                        className="btn-flat btn-accent"
                        onClick={() => onUseEntry(entry, slot)}
                        aria-label={`${t("shop.use", { slot: slot === 0 ? "A" : "B" })}: ${entry.name}`}
                      >
                        {t("shop.use", { slot: slot === 0 ? "A" : "B" })}
                      </button>
                    ))}
                    <button
                      type="button"
                      className="btn-flat"
                      onClick={() => handleStartEdit(entry)}
                      aria-label={`${t("priceBook.editBtn")}: ${entry.name}`}
                    >
                      {t("priceBook.editBtn")}
                    </button>
                    <button
                      type="button"
                      className="btn-flat"
                      onClick={() => setPendingDeleteId(entry.id)}
                      aria-label={`${t("priceBook.deleteBtn")}: ${entry.name}`}
                    >
                      {t("priceBook.deleteBtn")}
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
