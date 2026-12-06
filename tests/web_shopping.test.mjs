import test from "node:test";
import assert from "node:assert/strict";
import {
  compareOffers,
  deletePriceBookEntry,
  editPriceBookEntry,
  entryUnitPrice,
  filterPriceBookEntries,
  filterPrices,
  isRealCatalog,
  localTodayIso,
  mergeImportBook,
  mergePriceBooks,
  observationQuantity,
  parsePriceBook,
  PRICE_BOOK_FILE_LIMIT,
  PRICE_BOOK_KEY,
  PriceBookError,
  readPriceBookState,
  recoverPriceBookEntries,
  replacePriceBook,
  serializePriceBook,
  updatePriceBook,
  validatePriceBookDraft,
} from "../apps/web/src/lib/shopping.ts";

const offer = (price, quantity, unit = "g", packs = 1, currency = "VND") =>
  ({ price, quantity, unit, packs, currency });

test("compares actual user inputs per 100 g with savings relative to the dearer offer", () => {
  const result = compareOffers(offer(55000, 500), offer(50000, 400));
  assert.equal(result.status, "ready");
  assert.deepEqual(result.unitPrices, [11000, 12500]);
  assert.equal(result.cheaper, 0);
  assert.equal(result.savingPercent, 12);
});

test("multipacks and compatible physical units use the same basis", () => {
  assert.equal(compareOffers(offer(10, 250, "g", 4), offer(10, 1, "kg")).cheaper, null);
  assert.equal(compareOffers(offer(10, 16, "oz"), offer(10, 1, "lb")).cheaper, null);
  assert.equal(compareOffers(offer(10, 1, "l"), offer(10, 1000, "ml")).cheaper, null);
  assert.equal(compareOffers(offer(10, 1, "fl_oz"), offer(10, 29.5735295625, "ml")).cheaper, null);
});

test("imports only the observation's explicit basis without guessing package contents", () => {
  assert.deepEqual(observationQuantity({ price_basis: "package" }), { quantity: "", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "unknown" }), { quantity: "", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "kg" }), { quantity: "1000", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "l" }), { quantity: "1000", unit: "ml" });
  assert.deepEqual(observationQuantity({ price_basis: "unit" }), { quantity: "1", unit: "ct" });
});

test("currency, dimension and invalid quantity are rejected rather than guessed", () => {
  assert.equal(compareOffers(offer(10, 100), offer(10, 100, "ml")).reason, "different_dimension");
  assert.equal(compareOffers(offer(10, 100, "sheet"), offer(10, 12, "roll")).reason, "different_dimension");
  assert.equal(compareOffers(offer(10, 100), offer(10, 100, "g", 1, "USD")).reason, "different_currency");
  for (const entry of [offer(0, 100), offer(1, 0), offer(1, 2.5, "ct"), offer(1, 10, "g", 1.5)]) {
    assert.equal(compareOffers(entry, offer(1, 100)).reason, "invalid_input");
  }
});

test("real catalog filtering preserves dates, currencies and barcode zeros", () => {
  const row = { name: "Northvale Café", brand: "Northvale", barcode: "00123", country: "US",
    currency: "USD", observed_at: "2026-12-01" };
  const now = Date.parse("2026-12-04");
  assert.equal(filterPrices([row], "cafe", "US", "USD", 7, now).length, 1);
  assert.equal(filterPrices([row], "00123", "", "", 1, now).length, 0);
  assert.equal(filterPrices([row], "", "FR", "", 0, now).length, 0);
  assert.equal(filterPrices([row], "", "", "EUR", 0, now).length, 0);
  assert.equal(isRealCatalog({ is_sample: true }), false);
  assert.equal(isRealCatalog(null), false);
});

test("accepts the published contract and rejects cap, currency and price defects", () => {
  const row = { id: 1, name: "Northvale Oats", barcode: "00123", price: "2.50",
    country: "US", currency: "USD", observed_at: "2026-12-01", price_basis: "package" };
  const catalog = { schema_version: 1, is_sample: false, license: "ODbL-1.0",
    generated_at: "2026-12-04T00:00:00Z", source_observations: 3, eligible_observations: 2,
    total_limit: 1, per_country_limit: 1,
    countries: [{ code: "US", eligible: 2, published: 1 }], observations: [row] };
  assert.equal(isRealCatalog(catalog), true);
  assert.equal(isRealCatalog({ ...catalog, observations: [row, row] }), false);
  assert.equal(isRealCatalog({ ...catalog, observations: [{ ...row, currency: "usd" }] }), false);
  assert.equal(isRealCatalog({ ...catalog, observations: [{ ...row, price: "NaN" }] }), false);
  assert.equal(isRealCatalog({ ...catalog, countries: [{ code: "US", eligible: 0, published: 1 }] }), false);
});

const today = "2026-12-05";
const purchase = (patch = {}) => ({
  id: "purchase-1",
  source: "user",
  name: "Northvale Oats",
  barcode: "00123",
  store: "Pinecrest Market",
  purchased_on: "2026-12-04",
  price: 5.5,
  quantity: 500,
  unit: "g",
  packs: 1,
  currency: "USD",
  ...patch,
});
const bookDoc = (entries) => ({ schema_version: 1, entries });
const parseBook = (entries) => parsePriceBook(JSON.stringify(bookDoc(entries)), today);

test("price book preserves purchase evidence, round-trips JSON, and exports only user fields", () => {
  const result = parseBook([
    purchase({
      name: " Northvale Oats ",
      is_sample: false,
      contributor: "excluded",
      forecast: 0.8,
    }),
  ]);
  assert.equal(result.entries[0].barcode, "00123");
  assert.equal(result.entries[0].name, "Northvale Oats");
  assert.equal(result.entries[0].source, "user");
  assert.deepEqual(Object.keys(result.entries[0]).sort(), Object.keys(purchase()).sort());
  const exported = serializePriceBook(result);
  assert.deepEqual(parsePriceBook(exported, today), result);
  assert.equal(compareOffers(result.entries[0], offer(6, 500, "g", 1, "USD")).cheaper, 0);
  const unitInfo = entryUnitPrice(result.entries[0]);
  assert.equal(unitInfo?.dimension, "g");
  assert.equal(unitInfo?.per, 100);
  assert.ok(Math.abs((unitInfo?.unitPrice ?? 0) - 1.1) < 1e-12);
});

test("price book rejects invalid dates, amounts, dimensions, prototype units, and unverified sources", () => {
  for (const patch of [
    { purchased_on: "2026-02-30" },
    { purchased_on: "2026-12-06" },
    { purchased_on: "1899-12-31" },
    { name: " " },
    { price: 0 },
    { price: -3 },
    { price: "5.5" },
    { quantity: 0 },
    { unit: "unknown" },
    { unit: "toString" },
    { packs: 1.5 },
    { currency: "usd" },
    { currency: "US" },
    { source: "verified" },
    { barcode: "12e3" },
    { unit: "ct", quantity: 1.5 },
    { unit: "sheet", quantity: 2.5 },
    { unit: "roll", quantity: 1.2 },
    { name: "x".repeat(121) },
    { store: "x\nother" },
  ]) {
    assert.throws(() => parseBook([purchase(patch)]), PriceBookError);
  }
  assert.equal(parseBook([purchase({ purchased_on: "2024-02-29" })]).entries.length, 1);
  assert.throws(() => parseBook([purchase({ purchased_on: "2025-02-29" })]));
  assert.throws(() => parsePriceBook('{"schema_version":2,"entries":[]}', today));
  assert.throws(() => parsePriceBook("[]", today));
  assert.throws(() => parsePriceBook("not json", today));
  assert.throws(() => parseBook([purchase(), purchase()]));
  assert.throws(() => parsePriceBook(" ".repeat(PRICE_BOOK_FILE_LIMIT + 1), today));
  // Multi-byte UTF-8 string that fits in character count but exceeds 1 MiB byte bound.
  const multiBytePadding = "₫".repeat(Math.floor(PRICE_BOOK_FILE_LIMIT / 3) + 10);
  assert.throws(() => parsePriceBook(multiBytePadding, today), { code: "file_too_large" });
});

test("imports merge without duplicates (same ID or identical content) and reject conflicts and oversized books", () => {
  const first = parseBook([purchase()]);
  const second = parseBook([purchase(), purchase({ id: "purchase-2", price: 6 })]);
  const merged = mergePriceBooks(first, second);
  assert.equal(merged.entries.length, 2);
  assert.deepEqual(mergePriceBooks(merged, second), merged);

  // Different identifier with identical purchase content must not silently multiply records on import.
  const copyDifferentId = parseBook([purchase({ id: "purchase-reexported-copy" })]);
  const stats = mergeImportBook(first, copyDifferentId);
  assert.equal(stats.added, 0);
  assert.equal(stats.skippedDuplicates, 1);
  assert.equal(stats.book.entries.length, 1);

  const distinctImport = parseBook([purchase({ id: "purchase-distinct", price: 7.25 })]);
  const stats2 = mergeImportBook(first, distinctImport);
  assert.equal(stats2.added, 1);
  assert.equal(stats2.skippedDuplicates, 0);
  assert.equal(stats2.book.entries.length, 2);

  assert.throws(() => mergePriceBooks(first, parseBook([purchase({ price: 10 })])), {
    code: "conflict",
  });
  const full = parseBook(Array.from({ length: 500 }, (_, id) => purchase({ id: `entry-${id}` })));
  assert.throws(() => mergePriceBooks(full, first), { code: "book_full" });
  assert.throws(() => parseBook(Array.from({ length: 501 }, (_, id) => purchase({ id: `entry-${id}` }))), {
    code: "row_limit",
  });
});

test("editing, deleting, filtering, and draft validation enforce explicit user inputs", () => {
  const draftOk = validatePriceBookDraft(
    {
      name: "  Sữa yến mạch  ",
      barcode: " 00893001 ",
      store: "  Cửa hàng An Bình ",
      purchased_on: "2026-12-05",
      price: "42000",
      quantity: "1",
      unit: "l",
      packs: "2",
      currency: "vnd",
    },
    today,
    "pb-1",
  );
  assert.equal(draftOk.ok, true);
  if (draftOk.ok) {
    assert.equal(draftOk.entry.source, "user");
    assert.equal(draftOk.entry.barcode, "00893001");
    assert.equal(draftOk.entry.currency, "VND");
    assert.equal(draftOk.entry.name, "Sữa yến mạch");
  }

  const draftBad = validatePriceBookDraft(
    {
      name: " ",
      barcode: "abc",
      store: "a\tb",
      purchased_on: "2026-12-06",
      price: "0",
      quantity: "1.5",
      unit: "ct",
      packs: "1.5",
      currency: "US",
    },
    today,
    "pb-2",
  );
  assert.equal(draftBad.ok, false);
  if (!draftBad.ok) {
    assert.equal(draftBad.errors.name, "required_name");
    assert.equal(draftBad.errors.barcode, "invalid_barcode");
    assert.equal(draftBad.errors.store, "invalid_text");
    assert.equal(draftBad.errors.purchased_on, "invalid_date");
    assert.equal(draftBad.errors.price, "invalid_price");
    assert.equal(draftBad.errors.quantity, "invalid_quantity");
    assert.equal(draftBad.errors.packs, "invalid_packs");
    assert.equal(draftBad.errors.currency, "invalid_currency");
  }

  const book = parseBook([purchase({ id: "a", purchased_on: "2026-12-01" }), purchase({ id: "b", name: "Cà phê rang", purchased_on: "2026-12-04" })]);
  const edited = editPriceBookEntry(book, purchase({ id: "a", purchased_on: "2026-12-01", price: 6.25 }));
  assert.equal(edited.entries.find((e) => e.id === "a")?.price, 6.25);
  assert.throws(() => editPriceBookEntry(book, purchase({ id: "missing" })), { code: "not_found" });

  const afterDelete = deletePriceBookEntry(edited, "a");
  assert.equal(afterDelete.entries.length, 1);
  assert.throws(() => deletePriceBookEntry(afterDelete, "a"), { code: "not_found" });

  const filtered = filterPriceBookEntries(book.entries, "ca phe");
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0].id, "b");
  assert.match(localTodayIso(new Date("2026-12-05T12:00:00")), /^\d{4}-\d{2}-\d{2}$/);
});

test("browser mutations preserve other saved entries and never overwrite unreadable storage", () => {
  let stored = JSON.stringify(bookDoc([purchase({ id: "other-tab" })]));
  let writes = 0;
  const storage = {
    getItem: (key) => {
      assert.equal(key, PRICE_BOOK_KEY);
      return stored;
    },
    setItem: (key, raw) => {
      assert.equal(key, PRICE_BOOK_KEY);
      writes++;
      stored = raw;
    },
  };
  const updated = updatePriceBook(storage, today, (book) => mergePriceBooks(book, parseBook([purchase()])));
  assert.deepEqual(new Set(updated.entries.map((row) => row.id)), new Set(["other-tab", "purchase-1"]));
  assert.equal(writes, 1);

  stored = '{"schema_version":2,"entries":[]}';
  assert.throws(() => updatePriceBook(storage, today, () => bookDoc([])));
  assert.equal(writes, 1);
  assert.equal(JSON.parse(stored).schema_version, 2);

  // Corrupted storage recovery extracts salvageable valid entries without modifying stored string.
  stored = JSON.stringify({ schema_version: 1, entries: [purchase(), { bad: true }] });
  const corruptedState = readPriceBookState(storage, today);
  assert.equal(corruptedState.status, "corrupted");
  if (corruptedState.status === "corrupted") {
    assert.equal(corruptedState.recovered.length, 1);
    assert.equal(corruptedState.skippedCount, 1);
    assert.equal(corruptedState.raw, stored);
  }
  const recovered = recoverPriceBookEntries("not json", today);
  assert.deepEqual(recovered, { entries: [], skippedCount: 0 });

  // Explicit user-confirmed replacement resets corrupted storage cleanly.
  const replaced = replacePriceBook(storage, today, bookDoc([purchase()]));
  assert.equal(replaced.entries.length, 1);
  assert.equal(readPriceBookState(storage, today).status, "ready");
});

test("unavailable storage, validation failure, and write errors never report optimistic success", () => {
  assert.equal(readPriceBookState(null, today).status, "unavailable");
  assert.equal(
    readPriceBookState({
      getItem: () => {
        throw new Error("blocked");
      },
    }, today).status,
    "unavailable",
  );

  let raw = null;
  const storage = {
    getItem: () => raw,
    setItem: (_, value) => {
      raw = value;
    },
  };
  assert.throws(() => updatePriceBook(storage, today, () => bookDoc([purchase({ quantity: 0 })])));
  assert.equal(raw, null);
  assert.equal(updatePriceBook(storage, today, () => bookDoc([purchase()])).entries.length, 1);
  const before = raw;
  storage.setItem = () => {
    throw new Error("quota");
  };
  assert.throws(() => updatePriceBook(storage, today, () => bookDoc([])), /quota/);
  assert.equal(raw, before);
});
