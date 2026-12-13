"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { useI18n } from "@/i18n/context";
import {
  CHECKOUT_OPTIMIZER_SCHEMA_VERSION,
  EXACT_UNIT_FACTORS,
  demandFromPriceBookEntry,
  offerFromPriceBookEntry,
  offerFromPublicObservation,
  solveCheckoutPlanAsync,
  type CheckoutDemandItem,
  type CheckoutOfferInput,
  type CheckoutScenarioResult,
} from "@/lib/checkoutOptimizer";
import {
  localTodayIso,
  normalizeStoreKey,
  observationQuantity,
  SHOPPING_UNITS,
  type PriceBookEntry,
  type RealPrice,
  type ShoppingUnit,
} from "@/lib/shopping";

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

const FALLBACK_MESSAGES: Record<"en" | "vi", Record<string, string>> = {
  en: {
    "checkout.jump": "Checkout planner",
    "checkout.title": "Whole-package checkout planner",
    "checkout.intro":
      "Plan how many whole packages to buy across recorded offers to meet your required contents at the lowest cash bill, keeping store trip costs and leftover amounts separate.",
    "checkout.userBadge": "Dated scenario",
    "checkout.disclaimerTitle": "Dated recorded offers only",
    "checkout.disclaimerBody":
      "This plan uses the dated offers you selected or entered. It does not guarantee live store stock, today's shelf prices, or identical product formulation across brands.",
    "checkout.settingsHeading": "Scenario settings",
    "checkout.currencyLabel": "Currency",
    "checkout.referenceDateLabel": "Reference date",
    "checkout.maxAgeLabel": "Max price age (days)",
    "checkout.maxAgePlaceholder": "Any age",
    "checkout.maxStoresLabel": "Max stores to visit (optional)",
    "checkout.maxStoresPlaceholder": "No store limit",
    "checkout.demandsHeading": "What you need to buy",
    "checkout.importDemandFromBook": "Add from price book",
    "checkout.addManualDemand": "Add custom item",
    "checkout.demandNameLabel": "Item name",
    "checkout.demandTargetLabel": "Amount needed",
    "checkout.demandUnitLabel": "Unit",
    "checkout.removeItemBtn": "Remove",
    "checkout.offersHeading": "Available store offers",
    "checkout.importPriceBookOffers": "Import matching price book entries",
    "checkout.importPublicOffers": "Add from public records",
    "checkout.addManualOffer": "Add store offer",
    "checkout.publicPickerHeading": "Select a public record to add",
    "checkout.publicPickerEmpty": "No public records match the active currency and date limit.",
    "checkout.publicPackageWarning":
      "Package record without confirmed weight or volume. Enter and confirm the package contents before using it.",
    "checkout.confirmContentsLabel": "I confirmed these package contents",
    "checkout.approveMatchLabel": "Comparable match approved",
    "checkout.offerItemLabel": "For item",
    "checkout.offerStoreLabel": "Store",
    "checkout.offerPriceLabel": "Offer price",
    "checkout.offerQuantityLabel": "Size per pack",
    "checkout.offerPacksLabel": "Packs in offer",
    "checkout.offerDateLabel": "Observed date",
    "checkout.offerStockCapLabel": "Stock limit (optional)",
    "checkout.offerStockCapPlaceholder": "No limit",
    "checkout.provenance.user_price_book": "Personal price book",
    "checkout.provenance.public_observation": "Public record",
    "checkout.provenance.manual_offer": "Manual offer",
    "checkout.visitCostsHeading": "Optional trip cost per store",
    "checkout.visitCostsHint":
      "Enter your own trip cost estimate for visiting a store. Trip costs are tracked separately and are never added to your cash register bill.",
    "checkout.visitCostForStore": "Trip cost for {store}",
    "checkout.runBtn": "Calculate checkout plan",
    "checkout.recalculateBtn": "Recalculate plan",
    "checkout.cancelBtn": "Cancel search",
    "checkout.searchingStatus": "Checking whole-package combinations...",
    "checkout.staleInputsNotice":
      "Scenario inputs changed after this plan was calculated. Select Recalculate plan to update.",
    "checkout.status.proven_optimum": "Lowest whole-package cash plan found",
    "checkout.status.feasible_incumbent": "Best whole-package plan found within search limit",
    "checkout.status.infeasible": "Cannot satisfy all items under current limits",
    "checkout.status.unknown_timeout": "Search stopped before finding a valid plan",
    "checkout.status.unavailable": "More scenario details needed",
    "checkout.summary.cashTotal": "Cash total at checkout",
    "checkout.summary.visitCost": "Separate store trip cost",
    "checkout.summary.visitCostNote": "User estimate across {stores} store(s), kept separate from cash",
    "checkout.summary.fractionalB1": "Theoretical fractional cost (B1)",
    "checkout.summary.fractionalB1Note": "If partial packages could be bought ({gap} extra from whole packs)",
    "checkout.summary.singleOfferBaseline": "Single-offer baseline",
    "checkout.summary.singleOfferNote": "Cheapest single offer repeated ({savings} saved by combining)",
    "checkout.summary.singleOfferUnavailable": "No single offer covers stock alone",
    "checkout.granularityHeading": "Why whole packages change the bill",
    "checkout.trapItemBody":
      "{offer} ({store}) has a lower unit cost ({offerUnit}), yet buying whole packages costs {wholeBill} with {surplus} leftover compared with {chosenBill} for your selected plan.",
    "checkout.boughtHeading": "Shopping list by item",
    "checkout.itemBoughtSummary": "Target {target}, bought {acquired}, leftover {surplus}, item cash {cash}",
    "checkout.offerLineSummary": "{count} x {offer} at {store} ({packs} x {qty} {unit}, {date}) = {subtotal}",
    "checkout.excludedHeading": "Excluded offers ({count})",
    "checkout.excludeReason.incompatible_dimension": "unit type does not match item",
    "checkout.excludeReason.same_day_conflict": "conflicting prices recorded on the same day",
    "checkout.excludeReason.different_currency": "different currency from scenario",
    "checkout.excludeReason.stale_offer": "outside allowed price age or date window",
    "checkout.excludeReason.unapproved_match": "product match not confirmed",
    "checkout.excludeReason.invalid_offer": "incomplete or invalid offer details",
    "checkout.excludeReason.zero_stock": "zero stock available",
    "checkout.unavailable.empty_demands": "Add at least one required item above to plan a checkout.",
    "checkout.unavailable.no_eligible_offers":
      "No confirmed comparable offers remain for one or more items. Add or confirm offers above.",
    "checkout.unavailable.instance_cap_exceeded":
      "Too many items or offers in one scenario. Narrow the list to compare cleanly.",
    "checkout.unavailable.generic": "Check your currency, dates, quantities, and trip costs.",
    "checkout.emptyBookHint":
      "Add entries in your Personal Price Book above or add manual items and store offers here.",
    "checkout.granularity.trap":
      "A lower unit price can still raise your checkout bill when whole packages force buying extra unused contents.",
    "checkout.granularity.excess":
      "Whole packages cost more at the register than the theoretical fractional B1 cost because leftover contents must be paid for in full.",
    "checkout.granularity.aligned":
      "Selected whole packages align cleanly with your target contents without package-rounding excess.",
    "checkout.infeasible.withStoreCap":
      "No combination of eligible offers meets all target contents within {maxStores} store(s) and current stock limits.",
    "checkout.infeasible.stockOnly":
      "Available stock limits on eligible offers cannot meet all required contents.",
    "checkout.defaultItemName": "Item",
    "checkout.unknownStore": "Store",
  },
  vi: {
    "checkout.jump": "Kế hoạch mua nguyên gói",
    "checkout.title": "Kế hoạch mua nguyên gói tại quầy",
    "checkout.intro":
      "Tính số gói nguyên cần mua từ các lựa chọn đã ghi nhận để đủ lượng hàng bạn cần với tổng tiền mặt thấp nhất, tách riêng chi phí đi lại và phần hàng dư.",
    "checkout.userBadge": "Kịch bản theo ngày",
    "checkout.disclaimerTitle": "Chỉ dựa trên giá đã ghi theo ngày",
    "checkout.disclaimerBody":
      "Kế hoạch này chỉ tính theo các mức giá có ngày bạn đã chọn hoặc nhập. Không bảo đảm hàng còn sẵn ở cửa hàng, giá bán hôm nay hay sự giống nhau hoàn toàn về công thức.",
    "checkout.settingsHeading": "Thiết lập kịch bản",
    "checkout.currencyLabel": "Tiền tệ",
    "checkout.referenceDateLabel": "Ngày tham chiếu",
    "checkout.maxAgeLabel": "Tuổi giá tối đa (ngày)",
    "checkout.maxAgePlaceholder": "Không giới hạn ngày",
    "checkout.maxStoresLabel": "Số cửa hàng tối đa (không bắt buộc)",
    "checkout.maxStoresPlaceholder": "Không giới hạn cửa hàng",
    "checkout.demandsHeading": "Lượng hàng bạn cần mua",
    "checkout.importDemandFromBook": "Thêm từ sổ giá",
    "checkout.addManualDemand": "Thêm món tự nhập",
    "checkout.demandNameLabel": "Tên sản phẩm",
    "checkout.demandTargetLabel": "Lượng cần mua",
    "checkout.demandUnitLabel": "Đơn vị",
    "checkout.removeItemBtn": "Xóa",
    "checkout.offersHeading": "Các lựa chọn ở cửa hàng",
    "checkout.importPriceBookOffers": "Nhập các mục phù hợp từ sổ giá",
    "checkout.importPublicOffers": "Thêm từ dữ liệu công khai",
    "checkout.addManualOffer": "Thêm lựa chọn cửa hàng",
    "checkout.publicPickerHeading": "Chọn một bản ghi công khai để thêm",
    "checkout.publicPickerEmpty": "Chưa có bản ghi công khai nào khớp tiền tệ và giới hạn ngày đang chọn.",
    "checkout.publicPackageWarning":
      "Bản ghi bán theo gói chưa có khối lượng hoặc thể tích xác nhận. Hãy nhập và xác nhận lượng hàng bên trong trước khi dùng.",
    "checkout.confirmContentsLabel": "Tôi đã xác nhận lượng hàng trong gói",
    "checkout.approveMatchLabel": "Xác nhận sản phẩm tương đương",
    "checkout.offerItemLabel": "Cho món",
    "checkout.offerStoreLabel": "Cửa hàng",
    "checkout.offerPriceLabel": "Giá gói",
    "checkout.offerQuantityLabel": "Lượng mỗi gói",
    "checkout.offerPacksLabel": "Số gói nhỏ",
    "checkout.offerDateLabel": "Ngày ghi giá",
    "checkout.offerStockCapLabel": "Giới hạn tồn (nếu có)",
    "checkout.offerStockCapPlaceholder": "Không giới hạn",
    "checkout.provenance.user_price_book": "Sổ giá cá nhân",
    "checkout.provenance.public_observation": "Dữ liệu công khai",
    "checkout.provenance.manual_offer": "Tự nhập",
    "checkout.visitCostsHeading": "Chi phí đi lại theo cửa hàng (không bắt buộc)",
    "checkout.visitCostsHint":
      "Nhập ước tính chi phí đi lại của riêng bạn cho từng cửa hàng. Khoản này được theo dõi riêng và không cộng vào hóa đơn tiền mặt tại quầy.",
    "checkout.visitCostForStore": "Chi phí ghé {store}",
    "checkout.runBtn": "Tính kế hoạch mua sắm",
    "checkout.recalculateBtn": "Tính lại kế hoạch",
    "checkout.cancelBtn": "Dừng tìm kiếm",
    "checkout.searchingStatus": "Đang kiểm tra các cách kết hợp gói nguyên...",
    "checkout.staleInputsNotice":
      "Thông tin kịch bản đã thay đổi sau khi tính phương án này. Hãy nhấn Tính lại kế hoạch để cập nhật.",
    "checkout.status.proven_optimum": "Đã tìm thấy kế hoạch tiền mặt nguyên gói thấp nhất",
    "checkout.status.feasible_incumbent": "Đã tìm thấy kế hoạch tốt nhất trong giới hạn tìm kiếm",
    "checkout.status.infeasible": "Không thể đáp ứng đủ mọi món trong giới hạn hiện tại",
    "checkout.status.unknown_timeout": "Đã dừng tìm kiếm trước khi tìm được phương án hợp lệ",
    "checkout.status.unavailable": "Cần bổ sung thông tin kịch bản",
    "checkout.summary.cashTotal": "Tổng tiền mặt tại quầy",
    "checkout.summary.visitCost": "Chi phí đi lại tách riêng",
    "checkout.summary.visitCostNote": "Ước tính của bạn cho {stores} cửa hàng, tách riêng khỏi tiền mặt",
    "checkout.summary.fractionalB1": "Chi phí chia lẻ lý thuyết (B1)",
    "checkout.summary.fractionalB1Note": "Nếu được mua phần lẻ (mua nguyên gói tăng thêm {gap})",
    "checkout.summary.singleOfferBaseline": "Phương án một loại gói",
    "checkout.summary.singleOfferNote": "Lặp lại một lựa chọn rẻ nhất (kết hợp giúp tiết kiệm {savings})",
    "checkout.summary.singleOfferUnavailable": "Không có lựa chọn đơn lẻ nào đủ lượng tồn",
    "checkout.granularityHeading": "Vì sao mua nguyên gói làm đổi hóa đơn",
    "checkout.trapItemBody":
      "{offer} ({store}) có đơn giá thấp hơn ({offerUnit}), nhưng mua nguyên gói tốn {wholeBill} và dư {surplus}, cao hơn mức {chosenBill} của phương án đã chọn.",
    "checkout.boughtHeading": "Danh sách mua theo từng món",
    "checkout.itemBoughtSummary": "Cần {target}, đã mua {acquired}, dư {surplus}, tiền hàng {cash}",
    "checkout.offerLineSummary": "{count} x {offer} tại {store} ({packs} x {qty} {unit}, {date}) = {subtotal}",
    "checkout.excludedHeading": "Các lựa chọn bị loại ({count})",
    "checkout.excludeReason.incompatible_dimension": "hệ đơn vị không khớp với món cần mua",
    "checkout.excludeReason.same_day_conflict": "có nhiều mức giá mâu thuẫn trong cùng ngày",
    "checkout.excludeReason.different_currency": "khác loại tiền tệ với kịch bản",
    "checkout.excludeReason.stale_offer": "vượt quá giới hạn tuổi giá hoặc khung ngày",
    "checkout.excludeReason.unapproved_match": "chưa xác nhận tương đương sản phẩm",
    "checkout.excludeReason.invalid_offer": "thông tin lựa chọn chưa đầy đủ hoặc không hợp lệ",
    "checkout.excludeReason.zero_stock": "hết hàng (tồn kho bằng 0)",
    "checkout.unavailable.empty_demands": "Hãy thêm ít nhất một món cần mua ở trên để lập kế hoạch.",
    "checkout.unavailable.no_eligible_offers":
      "Không còn lựa chọn tương đương hợp lệ cho một hoặc nhiều món. Hãy thêm hoặc xác nhận lựa chọn ở trên.",
    "checkout.unavailable.instance_cap_exceeded":
      "Có quá nhiều món hoặc lựa chọn trong một kịch bản. Hãy thu gọn danh sách để tính rõ ràng.",
    "checkout.unavailable.generic": "Kiểm tra lại tiền tệ, ngày, lượng hàng và chi phí đi lại.",
    "checkout.emptyBookHint":
      "Hãy thêm lần mua ở Sổ giá cá nhân bên trên hoặc tự nhập món và lựa chọn cửa hàng tại đây.",
    "checkout.granularity.trap":
      "Đơn giá thấp hơn vẫn có thể làm tổng tiền tại quầy cao hơn nếu mua nguyên gói buộc bạn phải trả thêm phần hàng dư không dùng hết.",
    "checkout.granularity.excess":
      "Mua nguyên gói tại quầy tốn nhiều tiền hơn mức chia lẻ lý thuyết B1 vì phần hàng dư vẫn phải trả đủ tiền cả gói.",
    "checkout.granularity.aligned":
      "Các gói nguyên được chọn khớp gọn với lượng hàng bạn cần, không phát sinh phần dư do làm tròn gói.",
    "checkout.infeasible.withStoreCap":
      "Không có cách kết hợp lựa chọn hợp lệ nào đáp ứng đủ lượng hàng cần mua trong giới hạn {maxStores} cửa hàng và tồn kho hiện tại.",
    "checkout.infeasible.stockOnly":
      "Giới hạn tồn kho của các lựa chọn hợp lệ hiện không đủ đáp ứng lượng hàng cần mua.",
    "checkout.defaultItemName": "Sản phẩm",
    "checkout.unknownStore": "Cửa hàng",
  },
};

function interpolate(template: string, params?: Record<string, string | number>): string {
  if (!params) return template;
  return template.replace(/\{([a-zA-Z0-9_]+)\}/g, (token, name: string) =>
    name in params && params[name] !== undefined ? String(params[name]) : token,
  );
}

interface EditableOffer extends CheckoutOfferInput {
  uiKey: string;
}

export interface CheckoutPlannerProps {
  priceBookEntries: readonly PriceBookEntry[];
  publicObservations: readonly RealPrice[];
  formatMoney: (amount: number, code: string) => string;
}

export function CheckoutPlanner({
  priceBookEntries,
  publicObservations,
  formatMoney,
}: CheckoutPlannerProps) {
  const { t, locale, formatNumber, formatDate } = useI18n();

  const tr = (key: string, params?: Record<string, string | number>): string => {
    try {
      const resolved = t(key as Parameters<typeof t>[0], params);
      if (typeof resolved === "string" && resolved.length > 0) {
        return resolved;
      }
    } catch {
      // Fallback handles keys before shared dictionaries are merged.
    }
    const dict = FALLBACK_MESSAGES[locale] ?? FALLBACK_MESSAGES.en;
    const template = dict[key] ?? FALLBACK_MESSAGES.en[key] ?? key;
    return interpolate(template, params);
  };

  const defaultCurrency = useMemo(() => {
    const firstValid = priceBookEntries.find((e) => /^[A-Z]{3}$/.test(e.currency))?.currency;
    if (firstValid) return firstValid;
    const firstPub = publicObservations.find((r) => /^[A-Z]{3}$/.test(r.currency))?.currency;
    return firstPub ?? "USD";
  }, [priceBookEntries, publicObservations]);

  const [currency, setCurrency] = useState<string>(defaultCurrency);
  const [referenceDate, setReferenceDate] = useState<string>(() => localTodayIso());
  const [maxAgeDaysText, setMaxAgeDaysText] = useState<string>("90");
  const [maxStoresText, setMaxStoresText] = useState<string>("");
  const [demands, setDemands] = useState<CheckoutDemandItem[]>([]);
  const [offers, setOffers] = useState<EditableOffer[]>([]);
  const [visitCostInputs, setVisitCostInputs] = useState<Record<string, string>>({});
  const [selectedBookId, setSelectedBookId] = useState<string>("");
  const [showPublicPicker, setShowPublicPicker] = useState<boolean>(false);
  const [result, setResult] = useState<CheckoutScenarioResult | null>(null);
  const [solvedSignature, setSolvedSignature] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState<boolean>(false);

  const abortRef = useRef<AbortController | null>(null);
  const seqRef = useRef<number>(1);

  const scenarioSignature = useMemo(
    () =>
      JSON.stringify({
        currency,
        referenceDate,
        maxAgeDaysText,
        maxStoresText,
        demands,
        offers,
        visitCostInputs,
      }),
    [currency, referenceDate, maxAgeDaysText, maxStoresText, demands, offers, visitCostInputs],
  );
  const isResultStale =
    result !== null && solvedSignature !== null && solvedSignature !== scenarioSignature;

  useEffect(() => {
    if (demands.length === 0 && result !== null) {
      setResult(null);
      setSolvedSignature(null);
    }
  }, [demands.length, result]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const availableCurrencies = useMemo(() => {
    const set = new Set<string>([currency]);
    for (const e of priceBookEntries) {
      if (/^[A-Z]{3}$/.test(e.currency)) set.add(e.currency);
    }
    for (const r of publicObservations) {
      if (/^[A-Z]{3}$/.test(r.currency)) set.add(r.currency);
    }
    return [...set].filter((c) => /^[A-Z]{3}$/.test(c)).sort();
  }, [currency, priceBookEntries, publicObservations]);

  const distinctStores = useMemo(() => {
    const map = new Map<string, string>();
    for (const offer of offers) {
      const key = normalizeStoreKey(offer.store);
      if (key && !map.has(key)) {
        map.set(key, offer.store.trim());
      }
    }
    return [...map.entries()]
      .map(([key, name]) => ({ key, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [offers]);

  const matchingPublicRows = useMemo(() => {
    const maxAgeNum = maxAgeDaysText.trim() === "" ? null : Number(maxAgeDaysText.trim());
    const refMs = Date.parse(`${referenceDate}T00:00:00Z`);
    return publicObservations
      .filter((row) => {
        if (row.currency !== currency) return false;
        const obsDate = row.observed_at.slice(0, 10);
        if (obsDate > referenceDate) return false;
        if (maxAgeNum !== null && Number.isFinite(maxAgeNum) && maxAgeNum >= 0 && Number.isFinite(refMs)) {
          const obsMs = Date.parse(`${obsDate}T00:00:00Z`);
          if (Number.isFinite(obsMs) && (refMs - obsMs) / 86_400_000 > maxAgeNum) {
            return false;
          }
        }
        return true;
      })
      .slice(0, 16);
  }, [publicObservations, currency, referenceDate, maxAgeDaysText]);

  function nextId(prefix: string): string {
    const n = seqRef.current;
    seqRef.current += 1;
    return `${prefix}-${n}`;
  }

  function addDemandFromBook() {
    const entry =
      priceBookEntries.find((e) => e.id === selectedBookId) ?? priceBookEntries[0];
    if (!entry) return;
    const itemId = nextId("item");
    const demand = demandFromPriceBookEntry(entry, itemId, 1);
    if (!demand) return;
    setDemands((prev) => [...prev, demand]);
    const linkedOffer = offerFromPriceBookEntry(entry, itemId, {
      status: entry.barcode ? "exact_identity" : "user_confirmed",
    });
    setOffers((prev) => [...prev, { ...linkedOffer, uiKey: nextId("uo") }]);
  }

  function addManualDemand() {
    const itemId = nextId("item");
    setDemands((prev) => [
      ...prev,
      {
        itemId,
        name: tr("checkout.defaultItemName"),
        dimension: "g",
        targetQuantity: "400",
        targetUnit: "g",
      },
    ]);
  }

  function importMatchingBookOffers() {
    if (demands.length === 0) return;
    const newOffers: EditableOffer[] = [];
    const existingIds = new Set(offers.map((o) => o.id));
    for (const demand of demands) {
      for (const entry of priceBookEntries) {
        if (entry.currency !== currency) continue;
        const spec = EXACT_UNIT_FACTORS[entry.unit];
        if (!spec || spec.dimension !== demand.dimension) continue;
        const barcodeMatches =
          Boolean(demand.barcode && entry.barcode && demand.barcode === entry.barcode);
        const nameMatches =
          entry.name.trim().toLowerCase() === demand.name.trim().toLowerCase();
        if (!barcodeMatches && !nameMatches) continue;
        const candidateId = `pb-${entry.id}-${demand.itemId}`;
        if (existingIds.has(candidateId)) continue;
        existingIds.add(candidateId);
        const built = offerFromPriceBookEntry(entry, demand.itemId, {
          status: barcodeMatches ? "exact_identity" : "unapproved",
        });
        newOffers.push({ ...built, id: candidateId, uiKey: nextId("uo") });
      }
    }
    if (newOffers.length > 0) {
      setOffers((prev) => [...prev, ...newOffers]);
    }
  }

  function addPublicRowAsOffer(row: RealPrice) {
    const targetItem = demands[0];
    if (!targetItem) return;
    const auto = observationQuantity(row);
    const hasExplicitBasis =
      row.price_basis === "kg" || row.price_basis === "l" || row.price_basis === "unit";
    const built = offerFromPublicObservation(
      row,
      targetItem.itemId,
      { status: "unapproved", sourceId: row.id },
      hasExplicitBasis
        ? { quantity: auto.quantity, unit: auto.unit, packs: 1 }
        : null,
    );
    setOffers((prev) => [
      ...prev,
      {
        ...built,
        id: `${built.id}-${nextId("pub")}`,
        uiKey: nextId("uo"),
      },
    ]);
    setShowPublicPicker(false);
  }

  function addManualOffer() {
    const target = demands[0];
    if (!target) return;
    const id = nextId("offer");
    setOffers((prev) => [
      ...prev,
      {
        uiKey: id,
        id,
        itemId: target.itemId,
        name: target.name,
        store: "",
        currency,
        price: "",
        quantity: "",
        unit: target.targetUnit,
        packs: 1,
        observedOn: referenceDate,
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
        maxCount: null,
        contentsConfirmed: true,
      },
    ]);
  }

  async function handleRunSearch() {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setIsSearching(true);

    const maxAgeParsed =
      maxAgeDaysText.trim() === "" ? null : Number(maxAgeDaysText.trim());
    const maxStoresParsed =
      maxStoresText.trim() === "" ? null : Number(maxStoresText.trim());

    const visitCostByStore: Record<string, string> = {};
    for (const s of distinctStores) {
      const raw = visitCostInputs[s.key]?.trim() ?? "";
      if (raw !== "") {
        visitCostByStore[s.name] = raw;
      }
    }

    const request = {
      schema_version: CHECKOUT_OPTIMIZER_SCHEMA_VERSION,
      currency,
      referenceDate,
      maxAgeDays: maxAgeParsed,
      demands,
      offers: offers.map(({ uiKey: _ignored, ...rest }) => rest),
      constraints: {
        maxStores: maxStoresParsed,
        visitCostByStore,
      },
      limits: {
        signal: controller.signal,
      },
    };

    const runSignature = scenarioSignature;
    const solved = await solveCheckoutPlanAsync(request);
    if (abortRef.current === controller) {
      setResult(solved);
      setSolvedSignature(runSignature);
      setIsSearching(false);
    }
  }

  function handleCancelSearch() {
    abortRef.current?.abort();
    setIsSearching(false);
  }

  return (
    <section
      id="checkout-planner"
      className="space-y-5 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4 sm:p-6"
      aria-labelledby="checkout-planner-title"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="checkout-planner-title" className="font-serif text-xl font-semibold sm:text-2xl">
              {tr("checkout.title")}
            </h3>
            <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
              {tr("checkout.userBadge")}
            </span>
          </div>
          <p className="max-w-[72ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {tr("checkout.intro")}
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5 text-xs leading-5 text-[var(--muted)] space-y-1">
        <p className="font-semibold text-[var(--ink)]">{tr("checkout.disclaimerTitle")}</p>
        <p>{tr("checkout.disclaimerBody")}</p>
      </div>

      <div className="space-y-3">
        <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
          {tr("checkout.settingsHeading")}
        </h4>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="min-w-0">
            <label htmlFor="checkout-currency" className="block text-sm">
              {tr("checkout.currencyLabel")}
            </label>
            <select
              id="checkout-currency"
              className={fieldClass}
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
            >
              {availableCurrencies.map((code) => (
                <option key={code} value={code}>
                  {code}
                </option>
              ))}
            </select>
          </div>
          <div className="min-w-0">
            <label htmlFor="checkout-ref-date" className="block text-sm">
              {tr("checkout.referenceDateLabel")}
            </label>
            <input
              id="checkout-ref-date"
              className={fieldClass}
              type="date"
              value={referenceDate}
              onChange={(e) => setReferenceDate(e.target.value)}
            />
          </div>
          <div className="min-w-0">
            <label htmlFor="checkout-max-age" className="block text-sm">
              {tr("checkout.maxAgeLabel")}
            </label>
            <input
              id="checkout-max-age"
              className={fieldClass}
              type="number"
              inputMode="numeric"
              min="0"
              step="1"
              placeholder={tr("checkout.maxAgePlaceholder")}
              value={maxAgeDaysText}
              onChange={(e) => setMaxAgeDaysText(e.target.value)}
            />
          </div>
          <div className="min-w-0">
            <label htmlFor="checkout-max-stores" className="block text-sm">
              {tr("checkout.maxStoresLabel")}
            </label>
            <input
              id="checkout-max-stores"
              className={fieldClass}
              type="number"
              inputMode="numeric"
              min="1"
              step="1"
              placeholder={tr("checkout.maxStoresPlaceholder")}
              value={maxStoresText}
              onChange={(e) => setMaxStoresText(e.target.value)}
            />
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
            {tr("checkout.demandsHeading")}
          </h4>
          <div className="flex flex-wrap items-center gap-2">
            {priceBookEntries.length > 0 && (
              <>
                <select
                  aria-label={tr("checkout.importDemandFromBook")}
                  className="min-h-[44px] max-w-[220px] rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)]"
                  value={selectedBookId || priceBookEntries[0]?.id || ""}
                  onChange={(e) => setSelectedBookId(e.target.value)}
                >
                  {priceBookEntries.map((entry) => (
                    <option key={entry.id} value={entry.id}>
                      {entry.name} ({entry.quantity * entry.packs} {entry.unit})
                    </option>
                  ))}
                </select>
                <button type="button" className="btn-flat" onClick={addDemandFromBook}>
                  {tr("checkout.importDemandFromBook")}
                </button>
              </>
            )}
            <button type="button" className="btn-flat" onClick={addManualDemand}>
              {tr("checkout.addManualDemand")}
            </button>
          </div>
        </div>

        {demands.length === 0 ? (
          <p className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5 text-xs text-[var(--muted)]">
            {priceBookEntries.length === 0
              ? tr("checkout.emptyBookHint")
              : tr("checkout.unavailable.empty_demands")}
          </p>
        ) : (
          <div className="space-y-2.5">
            {demands.map((demand, idx) => (
              <div
                key={demand.itemId}
                className="grid grid-cols-1 gap-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 sm:grid-cols-12"
              >
                <div className="min-w-0 sm:col-span-5">
                  <label htmlFor={`demand-name-${idx}`} className="block text-xs text-[var(--muted)]">
                    {tr("checkout.demandNameLabel")}
                  </label>
                  <input
                    id={`demand-name-${idx}`}
                    className={fieldClass}
                    value={demand.name}
                    onChange={(e) =>
                      setDemands((prev) =>
                        prev.map((d) => (d.itemId === demand.itemId ? { ...d, name: e.target.value } : d)),
                      )
                    }
                  />
                </div>
                <div className="min-w-0 sm:col-span-2">
                  <label htmlFor={`demand-qty-${idx}`} className="block text-xs text-[var(--muted)]">
                    {tr("checkout.demandTargetLabel")}
                  </label>
                  <input
                    id={`demand-qty-${idx}`}
                    className={fieldClass}
                    type="number"
                    inputMode="decimal"
                    min="0"
                    step="any"
                    value={String(demand.targetQuantity)}
                    onChange={(e) =>
                      setDemands((prev) =>
                        prev.map((d) =>
                          d.itemId === demand.itemId ? { ...d, targetQuantity: e.target.value } : d,
                        ),
                      )
                    }
                  />
                </div>
                <div className="flex flex-wrap items-end gap-2 sm:col-span-5 sm:flex-nowrap">
                  <div className="min-w-[9rem] flex-1">
                    <label htmlFor={`demand-unit-${idx}`} className="block text-xs text-[var(--muted)]">
                      {tr("checkout.demandUnitLabel")}
                    </label>
                    <select
                      id={`demand-unit-${idx}`}
                      className={`${fieldClass} whitespace-nowrap`}
                      value={demand.targetUnit}
                      onChange={(e) => {
                        const unit = e.target.value as ShoppingUnit;
                        const spec = EXACT_UNIT_FACTORS[unit];
                        setDemands((prev) =>
                          prev.map((d) =>
                            d.itemId === demand.itemId
                              ? { ...d, targetUnit: unit, dimension: spec.dimension }
                              : d,
                          ),
                        );
                      }}
                    >
                      {SHOPPING_UNITS.map((unit) => (
                        <option key={unit} value={unit}>
                          {t(`shop.unit.${unit}` as Parameters<typeof t>[0])}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button
                    type="button"
                    className="btn-flat shrink-0"
                    onClick={() => {
                      setDemands((prev) => prev.filter((d) => d.itemId !== demand.itemId));
                      setOffers((prev) => prev.filter((o) => o.itemId !== demand.itemId));
                    }}
                  >
                    {tr("checkout.removeItemBtn")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
            {tr("checkout.offersHeading")}
          </h4>
          <div className="flex flex-wrap items-center gap-2">
            {priceBookEntries.length > 0 && demands.length > 0 && (
              <button type="button" className="btn-flat" onClick={importMatchingBookOffers}>
                {tr("checkout.importPriceBookOffers")}
              </button>
            )}
            {publicObservations.length > 0 && demands.length > 0 && (
              <button
                type="button"
                className="btn-flat"
                onClick={() => setShowPublicPicker((prev) => !prev)}
              >
                {tr("checkout.importPublicOffers")}
              </button>
            )}
            {demands.length > 0 && (
              <button type="button" className="btn-flat" onClick={addManualOffer}>
                {tr("checkout.addManualOffer")}
              </button>
            )}
          </div>
        </div>

        {showPublicPicker && (
          <div className="space-y-2 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3.5">
            <p className="text-xs font-semibold text-[var(--ink)]">
              {tr("checkout.publicPickerHeading")}
            </p>
            {matchingPublicRows.length === 0 ? (
              <p className="text-xs text-[var(--muted)]">{tr("checkout.publicPickerEmpty")}</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {matchingPublicRows.map((row) => (
                  <button
                    key={row.id}
                    type="button"
                    className="min-h-[44px] rounded-xl border border-[var(--hairline)] bg-[var(--surface)] p-2.5 text-left text-xs hover:border-[var(--aqua-deep)]"
                    onClick={() => addPublicRowAsOffer(row)}
                  >
                    <span className="block break-words font-semibold text-[var(--ink)]">
                      {row.name}
                    </span>
                    <span className="block break-words text-[var(--muted)]">
                      {row.store ?? tr("checkout.unknownStore")} ({row.price_basis}), {formatMoney(Number(row.price), row.currency)},{" "}
                      {formatDate(row.observed_at.slice(0, 10))}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {offers.length > 0 && (
          <div className="space-y-3">
            {offers.map((offer, idx) => {
              const needsManualPkgConfirm =
                offer.provenance === "public_observation" &&
                (offer.priceBasis === "package" || offer.priceBasis === "unknown");
              const isApproved =
                offer.comparability.status === "exact_identity" ||
                offer.comparability.status === "user_confirmed" ||
                offer.comparability.status === "reviewer_approved";

              return (
                <article
                  key={offer.uiKey}
                  className="space-y-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-[var(--aqua-deep)]">
                        {tr(`checkout.provenance.${offer.provenance}`)}
                      </span>
                      <span className="text-xs text-[var(--muted)]">{offer.name}</span>
                    </div>
                    <button
                      type="button"
                      className="btn-flat text-xs"
                      onClick={() =>
                        setOffers((prev) => prev.filter((o) => o.uiKey !== offer.uiKey))
                      }
                    >
                      {tr("checkout.removeItemBtn")}
                    </button>
                  </div>

                  {needsManualPkgConfirm && (
                    <p className="rounded-lg border border-[var(--warn)]/40 bg-[var(--surface)] px-3 py-2 text-xs text-[var(--ink)]">
                      {tr("checkout.publicPackageWarning")}
                    </p>
                  )}

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    <div className="min-w-0">
                      <label htmlFor={`offer-item-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerItemLabel")}
                      </label>
                      <select
                        id={`offer-item-${idx}`}
                        className={fieldClass}
                        value={offer.itemId}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey ? { ...o, itemId: e.target.value } : o,
                            ),
                          )
                        }
                      >
                        {demands.map((d) => (
                          <option key={d.itemId} value={d.itemId}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-store-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerStoreLabel")}
                      </label>
                      <input
                        id={`offer-store-${idx}`}
                        className={fieldClass}
                        value={offer.store}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey ? { ...o, store: e.target.value } : o,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-price-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerPriceLabel")} ({offer.currency})
                      </label>
                      <input
                        id={`offer-price-${idx}`}
                        className={fieldClass}
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="any"
                        value={String(offer.price)}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey ? { ...o, price: e.target.value } : o,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-date-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerDateLabel")}
                      </label>
                      <input
                        id={`offer-date-${idx}`}
                        className={fieldClass}
                        type="date"
                        value={offer.observedOn}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey ? { ...o, observedOn: e.target.value } : o,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-qty-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerQuantityLabel")}
                      </label>
                      <input
                        id={`offer-qty-${idx}`}
                        className={fieldClass}
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="any"
                        value={String(offer.quantity)}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey ? { ...o, quantity: e.target.value } : o,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-unit-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.demandUnitLabel")}
                      </label>
                      <select
                        id={`offer-unit-${idx}`}
                        className={fieldClass}
                        value={offer.unit}
                        onChange={(e) =>
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey
                                ? { ...o, unit: e.target.value as ShoppingUnit }
                                : o,
                            ),
                          )
                        }
                      >
                        {SHOPPING_UNITS.map((unit) => (
                          <option key={unit} value={unit}>
                            {t(`shop.unit.${unit}` as Parameters<typeof t>[0])}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-packs-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerPacksLabel")}
                      </label>
                      <input
                        id={`offer-packs-${idx}`}
                        className={fieldClass}
                        type="number"
                        inputMode="numeric"
                        min="1"
                        step="1"
                        value={String(offer.packs)}
                        onChange={(e) => {
                          const n = Number(e.target.value);
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey
                                ? { ...o, packs: Number.isInteger(n) && n >= 1 ? n : 1 }
                                : o,
                            ),
                          );
                        }}
                      />
                    </div>
                    <div className="min-w-0">
                      <label htmlFor={`offer-cap-${idx}`} className="block text-xs text-[var(--muted)]">
                        {tr("checkout.offerStockCapLabel")}
                      </label>
                      <input
                        id={`offer-cap-${idx}`}
                        className={fieldClass}
                        type="number"
                        inputMode="numeric"
                        min="0"
                        step="1"
                        placeholder={tr("checkout.offerStockCapPlaceholder")}
                        value={offer.maxCount === null || offer.maxCount === undefined ? "" : String(offer.maxCount)}
                        onChange={(e) => {
                          const raw = e.target.value.trim();
                          const parsed = raw === "" ? null : Number(raw);
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey
                                ? {
                                    ...o,
                                    maxCount:
                                      parsed !== null && Number.isInteger(parsed) && parsed >= 0
                                        ? parsed
                                        : null,
                                  }
                                : o,
                            ),
                          );
                        }}
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4 text-xs">
                    <label className="inline-flex min-h-[44px] items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        className="h-4 w-4 accent-[var(--aqua-deep)]"
                        checked={isApproved}
                        onChange={(e) => {
                          const checked = e.target.checked;
                          setOffers((prev) =>
                            prev.map((o) =>
                              o.uiKey === offer.uiKey
                                ? {
                                    ...o,
                                    comparability: {
                                      ...o.comparability,
                                      status: checked ? "user_confirmed" : "unapproved",
                                    },
                                  }
                                : o,
                            ),
                          );
                        }}
                      />
                      <span>{tr("checkout.approveMatchLabel")}</span>
                    </label>

                    {needsManualPkgConfirm && (
                      <label className="inline-flex min-h-[44px] items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          className="h-4 w-4 accent-[var(--aqua-deep)]"
                          checked={offer.contentsConfirmed === true}
                          onChange={(e) =>
                            setOffers((prev) =>
                              prev.map((o) =>
                                o.uiKey === offer.uiKey
                                  ? { ...o, contentsConfirmed: e.target.checked }
                                  : o,
                              ),
                            )
                          }
                        />
                        <span>{tr("checkout.confirmContentsLabel")}</span>
                      </label>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {distinctStores.length > 0 && (
        <div className="space-y-2.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
          <h4 className="text-sm font-semibold text-[var(--ink)]">
            {tr("checkout.visitCostsHeading")}
          </h4>
          <p className="text-xs text-[var(--muted)]">{tr("checkout.visitCostsHint")}</p>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {distinctStores.map((store) => (
              <div key={store.key} className="min-w-0">
                <label htmlFor={`visit-cost-${store.key}`} className="block text-xs text-[var(--muted)]">
                  {tr("checkout.visitCostForStore", { store: store.name })} ({currency})
                </label>
                <input
                  id={`visit-cost-${store.key}`}
                  className={fieldClass}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="any"
                  placeholder="0"
                  value={visitCostInputs[store.key] ?? ""}
                  onChange={(e) =>
                    setVisitCostInputs((prev) => ({
                      ...prev,
                      [store.key]: e.target.value,
                    }))
                  }
                />
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn-flat min-h-[44px] border-[var(--aqua-deep)] font-semibold text-[var(--aqua-deep)]"
          onClick={handleRunSearch}
        >
          <Icon name="play" size={16} />
          <span>{result ? tr("checkout.recalculateBtn") : tr("checkout.runBtn")}</span>
        </button>
        {isSearching && (
          <button type="button" className="btn-flat min-h-[44px]" onClick={handleCancelSearch}>
            <Icon name="close" size={16} />
            <span>{tr("checkout.cancelBtn")}</span>
          </button>
        )}
      </div>

      <div role="status" aria-live="polite" className="space-y-4">
        {isSearching && (
          <p className="text-xs font-medium text-[var(--aqua-deep)]">
            {tr("checkout.searchingStatus")}
          </p>
        )}

        {result && (
          <div className="space-y-4">
            {isResultStale && (
              <p className="rounded-xl border border-[var(--warn)]/60 bg-[var(--surface-2)] px-3.5 py-2 text-xs font-medium text-[var(--ink)]">
                {tr("checkout.staleInputsNotice")}
              </p>
            )}
            <div className="rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3.5 space-y-1">
              <p className="text-sm font-semibold text-[var(--ink)]">
                {tr(`checkout.status.${result.status}`)}
              </p>
              {result.status === "unavailable" && (
                <p className="text-xs text-[var(--muted)]">
                  {tr(
                    result.unavailableReason === "empty_demands" ||
                      result.unavailableReason === "no_eligible_offers" ||
                      result.unavailableReason === "instance_cap_exceeded"
                      ? `checkout.unavailable.${result.unavailableReason}`
                      : "checkout.unavailable.generic",
                  )}
                </p>
              )}
              {result.status === "infeasible" && (
                <p className="text-xs text-[var(--muted)]">
                  {maxStoresText.trim() !== ""
                    ? tr("checkout.infeasible.withStoreCap", {
                        maxStores: formatNumber(Number(maxStoresText.trim())),
                      })
                    : tr("checkout.infeasible.stockOnly")}
                </p>
              )}
            </div>

            {result.solution && result.comparison && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                    <p className="text-xs text-[var(--muted)]">{tr("checkout.summary.cashTotal")}</p>
                    <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                      {formatMoney(result.solution.cashTotal, result.currency)}
                    </p>
                    <p className="mt-1 text-[11px] text-[var(--muted)]">
                      {result.solution.storesUsed.join(", ")}
                    </p>
                  </div>

                  <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                    <p className="text-xs text-[var(--muted)]">{tr("checkout.summary.visitCost")}</p>
                    <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                      {formatMoney(result.solution.visitCostTotal, result.currency)}
                    </p>
                    <p className="mt-1 text-[11px] text-[var(--muted)]">
                      {tr("checkout.summary.visitCostNote", {
                        stores: formatNumber(result.solution.storeCount),
                      })}
                    </p>
                  </div>

                  <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                    <p className="text-xs text-[var(--muted)]">
                      {tr("checkout.summary.fractionalB1")}
                    </p>
                    <p className="num mt-1 text-xl font-semibold text-[var(--aqua-deep)]">
                      {formatMoney(result.comparison.fractionalB1Cost, result.currency)}
                    </p>
                    <p className="mt-1 text-[11px] text-[var(--muted)]">
                      {tr("checkout.summary.fractionalB1Note", {
                        gap: formatMoney(
                          result.comparison.discretenessGapOverFractional,
                          result.currency,
                        ),
                      })}
                    </p>
                  </div>

                  <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                    <p className="text-xs text-[var(--muted)]">
                      {tr("checkout.summary.singleOfferBaseline")}
                    </p>
                    <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                      {result.comparison.singleOfferBaseline.feasible &&
                      result.comparison.singleOfferBaseline.cashTotal !== null
                        ? formatMoney(result.comparison.singleOfferBaseline.cashTotal, result.currency)
                        : tr("case.forecast.na")}
                    </p>
                    <p className="mt-1 text-[11px] text-[var(--muted)]">
                      {result.comparison.singleOfferBaseline.feasible &&
                      result.comparison.singleOfferBaseline.savingsOverSingleOffer !== null
                        ? tr("checkout.summary.singleOfferNote", {
                            savings: formatMoney(
                              result.comparison.singleOfferBaseline.savingsOverSingleOffer,
                              result.currency,
                            ),
                          })
                        : tr("checkout.summary.singleOfferUnavailable")}
                    </p>
                  </div>
                </div>

                <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5 space-y-1.5 text-xs">
                  <p className="font-semibold text-[var(--ink)]">
                    {tr("checkout.granularityHeading")}
                  </p>
                  <p className="text-[var(--muted)]">
                    {result.comparison.lowerUnitPriceTraps.length > 0
                      ? tr("checkout.granularity.trap")
                      : result.comparison.discretenessGapOverFractional > 0
                        ? tr("checkout.granularity.excess")
                        : tr("checkout.granularity.aligned")}
                  </p>
                  {result.comparison.lowerUnitPriceTraps.map((trap) => (
                    <p key={`${trap.itemId}-${trap.offerId}`} className="text-[var(--muted)]">
                      {tr("checkout.trapItemBody", {
                        offer: trap.offerName,
                        store: trap.store,
                        offerUnit: formatMoney(trap.offerUnitPricePerBase, result.currency),
                        wholeBill: formatMoney(trap.offerWholePackageBill, result.currency),
                        surplus: `${formatNumber(trap.surplusNormalized, { maximumFractionDigits: 2 })} ${trap.dimension}`,
                        chosenBill: formatMoney(trap.chosenItemCashCost, result.currency),
                      })}
                    </p>
                  ))}
                </div>

                <div className="space-y-2.5">
                  <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
                    {tr("checkout.boughtHeading")}
                  </h4>
                  {result.solution.items.map((item) => (
                    <article
                      key={item.itemId}
                      className="space-y-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h5 className="font-semibold text-[var(--ink)] break-words">{item.name}</h5>
                        <p className="text-xs text-[var(--muted)]">
                          {tr("checkout.itemBoughtSummary", {
                            target: `${formatNumber(item.targetNormalized, { maximumFractionDigits: 2 })} ${item.dimension}`,
                            acquired: `${formatNumber(item.acquiredNormalized, { maximumFractionDigits: 2 })} ${item.dimension}`,
                            surplus: `${formatNumber(item.surplusNormalized, { maximumFractionDigits: 2 })} ${item.dimension}`,
                            cash: formatMoney(item.cashCost, result.currency),
                          })}
                        </p>
                      </div>
                      <ul className="space-y-1 text-xs text-[var(--muted)]">
                        {item.boughtOffers.map((b) => (
                          <li key={b.offerId} className="break-words">
                            {tr("checkout.offerLineSummary", {
                              count: formatNumber(b.count),
                              offer: b.name,
                              store: b.store,
                              packs: formatNumber(b.packs),
                              qty: formatNumber(b.quantity, { maximumFractionDigits: 3 }),
                              unit: b.unit,
                              date: formatDate(b.observedOn),
                              subtotal: formatMoney(b.subtotalCash, result.currency),
                            })}
                          </li>
                        ))}
                      </ul>
                    </article>
                  ))}
                </div>
              </div>
            )}

            {result.excludedOffers.length > 0 && (
              <div className="space-y-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs font-semibold text-[var(--ink)]">
                  {tr("checkout.excludedHeading", {
                    count: formatNumber(result.excludedOffers.length),
                  })}
                </p>
                <ul className="space-y-1 text-xs text-[var(--muted)]">
                  {result.excludedOffers.map((ex) => (
                    <li key={`${ex.id}-${ex.reason}`} className="break-words">
                      <span className="font-semibold text-[var(--ink)]">{ex.name}</span>
                      {ex.store ? ` (${ex.store})` : ""}: {tr(`checkout.excludeReason.${ex.reason}`)}
                      {ex.observedOn ? ` [${formatDate(ex.observedOn)}]` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
