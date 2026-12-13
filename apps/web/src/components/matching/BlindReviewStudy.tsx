"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { Icon } from "@/components/Icon";
import { useI18n } from "@/i18n/context";
import {
  BLIND_REVIEW_STUDY_STORAGE_KEY,
  BlindStudyError,
  REVIEW_DECISIONS,
  clearBlindStudyStorage,
  computeBlindStudyProgress,
  createBlindStudySession,
  createReviewTimerState,
  exportBlindStudySessionJson,
  getActiveDurationMs,
  getMaxNavigableStudyIndex,
  importBlindStudySessionJson,
  loadBlindStudyFromStorage,
  parseBlindReviewPackJson,
  pauseReviewTimer,
  recordBlindStudyDecision,
  recordReviewActivity,
  resolvePairDecision,
  resumeReviewTimer,
  saveBlindStudyToStorage,
  tickReviewTimer,
  updateBlindStudyUiState,
  type BlindReviewPack,
  type BlindStudyState,
  type ReviewDecision,
  type ReviewTimerState,
} from "@/lib/reviewStudy";

export interface BlindReviewStudyProps {
  id?: string;
}

const FALLBACK_EN: Record<string, string> = {
  "matchingStudy.title": "Blinded matching review study",
  "matchingStudy.authorityBadge": "Local operator review only",
  "matchingStudy.intro":
    "Load a pre-assigned blinded study pack JSON to inspect pairs one at a time without scores, method labels, or family metadata. Annotations stay in your browser under sd-matching-blind-study-v1.",
  "matchingStudy.localAuthorityNotice":
    "Browser annotations always record provenance as local_operator_review. Independent second-human adjudication and unblinded statistical analysis happen outside the browser.",
  "matchingStudy.modePracticeBadge": "Practice mode (not prospective)",
  "matchingStudy.modePracticeNotice":
    "Practice mode is for workflow dry runs and operator timing calibration only. Exports from practice packs are permanently marked practice and cannot support prospective inference.",
  "matchingStudy.modeProspectiveBadge": "Prospective blinded study",
  "matchingStudy.modeProspectiveNotice":
    "Prospective study mode binds every local annotation to the immutable pack and source state SHA-256 digests.",
  "matchingStudy.storageDenied":
    "Browser storage is unavailable or denied. Study annotations remain in memory for this tab; export session JSON before closing.",
  "matchingStudy.storageCorrupt":
    "Stored blind study data in browser storage failed integrity validation and was isolated.",
  "matchingStudy.loadPackTitle": "Load blind review pack JSON",
  "matchingStudy.loadPackBody":
    "Select a BlindReviewPack JSON file or paste its JSON contents below. Queue artifacts, evaluator manifests, leaked fields, and hash-tampered packs are rejected.",
  "matchingStudy.uploadPackFile": "Choose blind pack JSON file",
  "matchingStudy.pastePackLabel": "Or paste blind pack JSON",
  "matchingStudy.pastePackPlaceholder": "Paste the contents of blind_review_pack.json here...",
  "matchingStudy.loadPastedPack": "Load pasted pack JSON",
  "matchingStudy.packLoaded": "Loaded blind study pack {studyId} ({total} assigned items).",
  "matchingStudy.studyIdLabel": "Study ID",
  "matchingStudy.cohortLabel": "Cohort",
  "matchingStudy.captureLabel": "Capture",
  "matchingStudy.packHashLabel": "Pack digest",
  "matchingStudy.progressLabel": "Unique study progress",
  "matchingStudy.progressSummary": "{completed} of {total} unique pairs completed ({percent}%)",
  "matchingStudy.metricActiveTime": "Active time",
  "matchingStudy.metricRevisions": "Revisions",
  "matchingStudy.itemHeader": "Item {order} of {total} ({itemId})",
  "matchingStudy.pairIdLabel": "Pair ID",
  "matchingStudy.prevItem": "Previous item",
  "matchingStudy.nextItem": "Next item",
  "matchingStudy.timerLabel": "Active pair timer",
  "matchingStudy.timerIdlePaused": "Idle paused (60 s inactivity)",
  "matchingStudy.timerManualPaused": "Paused",
  "matchingStudy.timerHiddenPaused": "Paused (tab hidden)",
  "matchingStudy.timerActive": "Tracking active inspection",
  "matchingStudy.pauseTimer": "Pause timer",
  "matchingStudy.resumeTimer": "Resume timer",
  "matchingStudy.leftSide": "Left product",
  "matchingStudy.rightSide": "Right product",
  "matchingStudy.unknownBrand": "Unknown brand",
  "matchingStudy.missingQuantity": "Missing raw quantity",
  "matchingStudy.rawQuantityLabel": "Raw quantity",
  "matchingStudy.openSource": "Open Food Facts {code}",
  "matchingStudy.currentStatusTitle": "Current local study decision",
  "matchingStudy.unreviewedStatus": "No decision recorded for this pair yet.",
  "matchingStudy.recordedStatus": "Recorded: {decision} (by {reviewer})",
  "matchingStudy.decisionLegend": "Select blinded outcome (keys 1 to 7)",
  "matchingStudy.decision.comparable_variant": "Comparable variant",
  "matchingStudy.decision.coexisting_package_size": "Coexisting package size",
  "matchingStudy.decision.different_variant": "Different variant",
  "matchingStudy.decision.confirmed_successor": "Confirmed successor",
  "matchingStudy.decision.unknown": "Unknown",
  "matchingStudy.decision.skip": "Skip",
  "matchingStudy.decision.disagreement": "Disagreement",
  "matchingStudy.successorUnavailable":
    "Confirmed successor is disabled in the browser study because it requires externally verified dated transition evidence.",
  "matchingStudy.reviewerIdLabel": "Operator handle",
  "matchingStudy.rationaleLabel": "Rationale (minimum 5 characters)",
  "matchingStudy.rationalePlaceholder":
    "Cite flavor, sweetener, package size, or ambiguity evidence from the two source records.",
  "matchingStudy.recordDecision": "Record blinded decision",
  "matchingStudy.recordRevision": "Record superseding revision",
  "matchingStudy.decisionSaved": "Recorded {decision} for {pairId}.",
  "matchingStudy.shortcutsLegend":
    "Shortcuts: Left/Right or k/j navigate items, 1 to 7 pick outcome (4 disabled), p pauses timer.",
  "matchingStudy.sessionControlsTitle": "Session export, restore, and reset",
  "matchingStudy.completedReadyNotice":
    "All assigned pairs have a resolved local decision. Export the completed study session JSON for offline evaluation.",
  "matchingStudy.incompleteNotice":
    "Finish all pairs for a completed export, or use early export to emit an explicit incomplete_export session JSON.",
  "matchingStudy.exportCompletedJson": "Export completed session JSON",
  "matchingStudy.exportIncompleteJson": "Export incomplete session early",
  "matchingStudy.importSessionJson": "Import prior session JSON",
  "matchingStudy.importSessionSuccess":
    "Restored {appended} new event(s) and replayed {replayed} identical event(s).",
  "matchingStudy.clearSession": "Clear local study session",
  "matchingStudy.confirmClearPrompt":
    "Clear the loaded pack and all local study annotations in this browser?",
  "matchingStudy.confirmClearAction": "Confirm clear session",
  "matchingStudy.cancelClearAction": "Cancel",
  "matchingStudy.sessionCleared": "Cleared local blind study session.",
  "matchingStudy.privacyNotice":
    "Stored locally under sd-matching-blind-study-v1. Never transmitted to any public endpoint.",
  "matchingStudy.errorSelectDecision": "Select an outcome (keys 1 to 7) before recording a decision.",
  "matchingStudy.decisionRequiredHint":
    "Select one blinded outcome explicitly before submitting; no default outcome is preselected.",
  "matchingStudy.nextLockedHint":
    "Record a decision for the current pair before advancing to the next pair.",
  "matchingStudy.errorRationaleShort": "Enter a rationale of at least 5 characters.",
  "matchingStudy.errorEmptyPaste": "Paste a BlindReviewPack JSON object before loading.",
};

const FALLBACK_VI: Record<string, string> = {
  "matchingStudy.title": "Nghiên cứu kiểm duyệt ghép cặp làm mù",
  "matchingStudy.authorityBadge": "Chỉ là kiểm duyệt vận hành cục bộ",
  "matchingStudy.intro":
    "Tải tệp JSON gói kiểm duyệt làm mù đã phân công sẵn để đối chiếu từng cặp mà không hiển thị điểm số, nhãn nhánh hay thông tin họ sản phẩm. Ghi chú lưu tại trình duyệt dưới khóa sd-matching-blind-study-v1.",
  "matchingStudy.localAuthorityNotice":
    "Thao tác trên trình duyệt luôn ghi nhận nguồn là local_operator_review. Thẩm định độc lập từ người thứ hai và phân tích thống kê mở mù được thực hiện ngoài trình duyệt.",
  "matchingStudy.modePracticeBadge": "Chế độ thực hành (không phải tiền cứu)",
  "matchingStudy.modePracticeNotice":
    "Chế độ thực hành chỉ dùng để diễn tập quy trình và đo thời gian thao tác. Tệp xuất từ gói thực hành luôn mang nhãn practice và không dùng làm bằng chứng tiền cứu.",
  "matchingStudy.modeProspectiveBadge": "Nghiên cứu làm mù tiền cứu",
  "matchingStudy.modeProspectiveNotice":
    "Chế độ tiền cứu ràng buộc mọi ghi chú cục bộ với mã băm SHA-256 bất biến của gói kiểm duyệt và trạng thái nguồn.",
  "matchingStudy.storageDenied":
    "Bộ nhớ trình duyệt không khả dụng hoặc bị từ chối. Dữ liệu chỉ lưu tạm trong thẻ này; hãy xuất JSON trước khi đóng.",
  "matchingStudy.storageCorrupt":
    "Dữ liệu phiên làm mù trong bộ nhớ trình duyệt không đạt kiểm tra toàn vẹn và đã được tách riêng.",
  "matchingStudy.loadPackTitle": "Tải gói kiểm duyệt làm mù (JSON)",
  "matchingStudy.loadPackBody":
    "Chọn tệp BlindReviewPack JSON hoặc dán nội dung JSON bên dưới. Tệp hàng đợi, tệp điều phối đánh giá, trường rò rỉ thông tin và gói sai mã băm đều bị từ chối.",
  "matchingStudy.uploadPackFile": "Chọn tệp gói làm mù JSON",
  "matchingStudy.pastePackLabel": "Hoặc dán nội dung gói làm mù JSON",
  "matchingStudy.pastePackPlaceholder": "Dán nội dung tệp blind_review_pack.json tại đây...",
  "matchingStudy.loadPastedPack": "Tải JSON đã dán",
  "matchingStudy.packLoaded": "Đã tải gói nghiên cứu {studyId} ({total} cặp được giao).",
  "matchingStudy.studyIdLabel": "Mã nghiên cứu",
  "matchingStudy.cohortLabel": "Tập sản phẩm",
  "matchingStudy.captureLabel": "Bản chụp",
  "matchingStudy.packHashLabel": "Mã băm gói",
  "matchingStudy.progressLabel": "Tiến độ cặp duy nhất",
  "matchingStudy.progressSummary": "Đã hoàn thành {completed} / {total} cặp duy nhất ({percent}%)",
  "matchingStudy.metricActiveTime": "Thời gian thao tác",
  "matchingStudy.metricRevisions": "Lượt chỉnh sửa",
  "matchingStudy.itemHeader": "Mục {order} / {total} ({itemId})",
  "matchingStudy.pairIdLabel": "Mã cặp",
  "matchingStudy.prevItem": "Mục trước",
  "matchingStudy.nextItem": "Mục tiếp theo",
  "matchingStudy.timerLabel": "Đồng hồ thao tác cặp hiện tại",
  "matchingStudy.timerIdlePaused": "Tạm dừng do nhàn rỗi (60 giây)",
  "matchingStudy.timerManualPaused": "Đã tạm dừng",
  "matchingStudy.timerHiddenPaused": "Tạm dừng (thẻ ẩn)",
  "matchingStudy.timerActive": "Đang đo thời gian kiểm tra",
  "matchingStudy.pauseTimer": "Tạm dừng đồng hồ",
  "matchingStudy.resumeTimer": "Tiếp tục đồng hồ",
  "matchingStudy.leftSide": "Sản phẩm bên trái",
  "matchingStudy.rightSide": "Sản phẩm bên phải",
  "matchingStudy.unknownBrand": "Chưa rõ thương hiệu",
  "matchingStudy.missingQuantity": "Thiếu định lượng gốc",
  "matchingStudy.rawQuantityLabel": "Định lượng gốc",
  "matchingStudy.openSource": "Open Food Facts {code}",
  "matchingStudy.currentStatusTitle": "Quyết định cục bộ hiện tại",
  "matchingStudy.unreviewedStatus": "Chưa ghi nhận quyết định cho cặp này.",
  "matchingStudy.recordedStatus": "Đã ghi: {decision} (bởi {reviewer})",
  "matchingStudy.decisionLegend": "Chọn kết quả làm mù (phím 1 đến 7)",
  "matchingStudy.decision.comparable_variant": "Biến thể tương đương",
  "matchingStudy.decision.coexisting_package_size": "Quy cách đóng gói song hành",
  "matchingStudy.decision.different_variant": "Biến thể khác biệt",
  "matchingStudy.decision.confirmed_successor": "Kế nhiệm đã xác nhận",
  "matchingStudy.decision.unknown": "Chưa rõ",
  "matchingStudy.decision.skip": "Bỏ qua",
  "matchingStudy.decision.disagreement": "Bất đồng",
  "matchingStudy.successorUnavailable":
    "Tùy chọn kế nhiệm đã xác nhận bị khóa trong trình duyệt vì cần bằng chứng chuyển tiếp có ngày tháng được xác minh độc lập.",
  "matchingStudy.reviewerIdLabel": "Mã người vận hành",
  "matchingStudy.rationaleLabel": "Lý do (tối thiểu 5 ký tự)",
  "matchingStudy.rationalePlaceholder":
    "Nêu bằng chứng về hương vị, chất tạo ngọt, dung tích hoặc điểm chưa rõ từ hai bản ghi nguồn.",
  "matchingStudy.recordDecision": "Ghi nhận quyết định làm mù",
  "matchingStudy.recordRevision": "Ghi nhận chỉnh sửa thay thế",
  "matchingStudy.decisionSaved": "Đã ghi {decision} cho cặp {pairId}.",
  "matchingStudy.shortcutsLegend":
    "Phím tắt: Trái/Phải hoặc k/j chuyển mục, 1 đến 7 chọn kết quả (4 bị khóa), p tạm dừng đồng hồ.",
  "matchingStudy.sessionControlsTitle": "Xuất phiên, khôi phục và đặt lại",
  "matchingStudy.completedReadyNotice":
    "Tất cả cặp được giao đã có quyết định cục bộ. Hãy xuất tệp JSON phiên hoàn chỉnh để phân tích ngoại tuyến.",
  "matchingStudy.incompleteNotice":
    "Hoàn thành toàn bộ cặp để xuất phiên đầy đủ, hoặc dùng xuất sớm để tạo tệp JSON mang trạng thái incomplete_export.",
  "matchingStudy.exportCompletedJson": "Xuất JSON phiên hoàn chỉnh",
  "matchingStudy.exportIncompleteJson": "Xuất sớm phiên chưa hoàn tất",
  "matchingStudy.importSessionJson": "Nhập JSON phiên trước đó",
  "matchingStudy.importSessionSuccess":
    "Đã khôi phục {appended} sự kiện mới và phát lại {replayed} sự kiện trùng khớp.",
  "matchingStudy.clearSession": "Xóa phiên nghiên cứu cục bộ",
  "matchingStudy.confirmClearPrompt":
    "Xóa gói đang tải và toàn bộ ghi chú nghiên cứu cục bộ trong trình duyệt này?",
  "matchingStudy.confirmClearAction": "Xác nhận xóa phiên",
  "matchingStudy.cancelClearAction": "Hủy",
  "matchingStudy.sessionCleared": "Đã xóa phiên nghiên cứu làm mù cục bộ.",
  "matchingStudy.privacyNotice":
    "Lưu cục bộ dưới khóa sd-matching-blind-study-v1. Không bao giờ gửi tới máy chủ công khai.",
  "matchingStudy.errorSelectDecision":
    "Hãy chọn một kết quả (phím 1 đến 7) trước khi ghi nhận quyết định.",
  "matchingStudy.decisionRequiredHint":
    "Hãy chọn tường minh một kết quả làm mù trước khi gửi; giao diện không chọn sẵn đáp án mặc định.",
  "matchingStudy.nextLockedHint":
    "Hãy ghi nhận quyết định cho cặp hiện tại trước khi chuyển sang cặp tiếp theo.",
  "matchingStudy.errorRationaleShort": "Hãy nhập lý do tối thiểu 5 ký tự.",
  "matchingStudy.errorEmptyPaste": "Hãy dán nội dung JSON BlindReviewPack trước khi tải.",
};

function interpolate(template: string, params?: Record<string, string | number>): string {
  if (!params) return template;
  return template.replace(/\{([a-zA-Z0-9_]+)\}/g, (token, name: string) =>
    name in params && params[name] !== undefined ? String(params[name]) : token,
  );
}

function formatDurationSeconds(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}m ${String(secs).padStart(2, "0")}s`;
}

function makeEventId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `study-${crypto.randomUUID()}`;
  }
  return `study-${Date.now()}-${Math.floor(Math.random() * 1_000_000)}`;
}

function buildTimerState(
  pairId: string,
  accumulatedMs: number,
  isManuallyPaused: boolean,
  isVisible: boolean,
  nowMs: number,
): ReviewTimerState {
  return {
    pairId,
    accumulatedMs,
    lastTickMs: nowMs,
    lastActivityMs: nowMs,
    isManuallyPaused,
    isIdlePaused: false,
    isVisible,
  };
}

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)]";

export function BlindReviewStudy({ id = "blind-review-study" }: BlindReviewStudyProps) {
  const { locale, t, formatNumber } = useI18n();
  const tr = useCallback(
    (key: string, params?: Record<string, string | number>) => {
      const template = t(key as Parameters<typeof t>[0]);
      if (typeof template === "string" && template.length > 0) {
        return t(key as Parameters<typeof t>[0], params);
      }
      const dict = locale === "vi" ? FALLBACK_VI : FALLBACK_EN;
      return interpolate(dict[key] ?? FALLBACK_EN[key] ?? key, params);
    },
    [locale, t],
  );

  const [studyState, setStudyState] = useState<BlindStudyState | null>(null);
  const [storageStatus, setStorageStatus] = useState<"ready" | "unavailable" | "corrupt">("ready");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [decision, setDecision] = useState<ReviewDecision | null>(null);
  const [reviewerId, setReviewerId] = useState("local-operator");
  const [rationale, setRationale] = useState("");
  const [pastedPackJson, setPastedPackJson] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const packFileInputRef = useRef<HTMLInputElement | null>(null);
  const sessionFileInputRef = useRef<HTMLInputElement | null>(null);

  const activePack = studyState?.pack ?? null;
  const items = activePack?.items ?? [];
  const maxNavigableIndex = useMemo(
    () => (studyState ? getMaxNavigableStudyIndex(studyState.pack, studyState.log) : 0),
    [studyState],
  );
  const effectiveIndex = items.length === 0 ? 0 : Math.min(selectedIndex, items.length - 1);
  const currentItem = items.length > 0 ? items[effectiveIndex] : null;
  const currentPairId = currentItem?.pair_id ?? "";

  const [timerState, setTimerState] = useState<ReviewTimerState>(() =>
    createReviewTimerState(Date.now(), currentPairId, true),
  );
  const [nowTickMs, setNowTickMs] = useState(() => Date.now());

  const studyStateRef = useRef<BlindStudyState | null>(studyState);
  studyStateRef.current = studyState;
  const timerStateRef = useRef<ReviewTimerState>(timerState);
  timerStateRef.current = timerState;
  const selectedIndexRef = useRef<number>(effectiveIndex);
  selectedIndexRef.current = effectiveIndex;

  const commitUiCheckpoint = useCallback(
    (overrideTimer?: ReviewTimerState, overrideIndex?: number) => {
      const state = studyStateRef.current;
      if (!state) return;
      const tState = overrideTimer ?? timerStateRef.current;
      const now = Date.now();
      const visible =
        typeof document === "undefined" ? true : document.visibilityState === "visible";
      const nextTimers = { ...state.ui_state.in_flight_pair_timers };
      if (tState.pairId) {
        const flushed = getActiveDurationMs(tState, now, visible);
        if (flushed > 0) {
          nextTimers[tState.pairId] = flushed;
        } else {
          delete nextTimers[tState.pairId];
        }
      }
      const nextState = updateBlindStudyUiState(state, {
        currentItemIndex: overrideIndex ?? selectedIndexRef.current,
        isManuallyPaused: tState.isManuallyPaused,
        inFlightPairTimers: nextTimers,
      });
      studyStateRef.current = nextState;
      setStudyState(nextState);
      const saved = saveBlindStudyToStorage(nextState);
      setStorageStatus(saved.storageStatus);
    },
    [],
  );

  useEffect(() => {
    const loaded = loadBlindStudyFromStorage();
    studyStateRef.current = loaded.state;
    setStudyState(loaded.state);
    setStorageStatus(loaded.storageStatus);
    if (loaded.state) {
      const idx = loaded.state.ui_state.current_item_index;
      const pairId = loaded.state.pack.items[idx]?.pair_id ?? "";
      const seedMs = loaded.state.ui_state.in_flight_pair_timers[pairId] ?? 0;
      const now = Date.now();
      const visible =
        typeof document === "undefined" ? true : document.visibilityState === "visible";
      const restoredTimer = buildTimerState(
        pairId,
        seedMs,
        loaded.state.ui_state.is_manually_paused,
        visible,
        now,
      );
      selectedIndexRef.current = idx;
      setSelectedIndex(idx);
      setDecision(null);
      timerStateRef.current = restoredTimer;
      setTimerState(restoredTimer);
      setNowTickMs(now);
    }
  }, []);

  useEffect(() => {
    if (items.length > 0) {
      setSelectedIndex((prev) => Math.min(prev, maxNavigableIndex));
    }
  }, [items.length, maxNavigableIndex]);

  useEffect(() => {
    const interval = setInterval(() => {
      const now = Date.now();
      const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
      const nextTimer = tickReviewTimer(timerStateRef.current, now, visible);
      timerStateRef.current = nextTimer;
      setTimerState(nextTimer);
      setNowTickMs(now);
      const state = studyStateRef.current;
      if (state && nextTimer.pairId && nextTimer.accumulatedMs > 0) {
        const prevStored = state.ui_state.in_flight_pair_timers[nextTimer.pairId] ?? 0;
        if (Math.abs(nextTimer.accumulatedMs - prevStored) >= 1000) {
          commitUiCheckpoint(nextTimer);
        }
      }
    }, 1000);
    const onVisibility = () => {
      const now = Date.now();
      const visible = document.visibilityState === "visible";
      const nextTimer = tickReviewTimer(timerStateRef.current, now, visible);
      timerStateRef.current = nextTimer;
      setTimerState(nextTimer);
      setNowTickMs(now);
      if (!visible) {
        commitUiCheckpoint(nextTimer);
      }
    };
    const onPageHide = () => {
      const now = Date.now();
      const visible = typeof document === "undefined" ? false : document.visibilityState === "visible";
      const nextTimer = tickReviewTimer(timerStateRef.current, now, visible);
      timerStateRef.current = nextTimer;
      commitUiCheckpoint(nextTimer);
    };
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", onVisibility);
    }
    if (typeof window !== "undefined") {
      window.addEventListener("pagehide", onPageHide);
      window.addEventListener("beforeunload", onPageHide);
    }
    return () => {
      clearInterval(interval);
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", onVisibility);
      }
      if (typeof window !== "undefined") {
        window.removeEventListener("pagehide", onPageHide);
        window.removeEventListener("beforeunload", onPageHide);
      }
    };
  }, [commitUiCheckpoint]);

  const progress = useMemo(
    () => (studyState ? computeBlindStudyProgress(studyState) : null),
    [studyState],
  );

  const resolvedCurrent = useMemo(() => {
    if (!studyState || !currentItem) return null;
    return resolvePairDecision(
      studyState.log,
      currentItem.pair_id,
      studyState.pack.pack_content_sha256,
      studyState.pack.source_state_sha256,
    );
  }, [currentItem, studyState]);

  const navigateItem = useCallback(
    (delta: number) => {
      const state = studyStateRef.current;
      if (!state || state.pack.items.length === 0) return;
      const maxIdx = getMaxNavigableStudyIndex(state.pack, state.log);
      const nextIndex = Math.max(0, Math.min(maxIdx, selectedIndexRef.current + delta));
      if (nextIndex === selectedIndexRef.current) return;

      const now = Date.now();
      const visible =
        typeof document === "undefined" ? true : document.visibilityState === "visible";
      const prevTimer = timerStateRef.current;
      const nextTimers = { ...state.ui_state.in_flight_pair_timers };
      if (prevTimer.pairId) {
        const flushed = getActiveDurationMs(prevTimer, now, visible);
        if (flushed > 0) {
          nextTimers[prevTimer.pairId] = flushed;
        } else {
          delete nextTimers[prevTimer.pairId];
        }
      }

      const nextState = updateBlindStudyUiState(state, {
        currentItemIndex: nextIndex,
        isManuallyPaused: prevTimer.isManuallyPaused,
        inFlightPairTimers: nextTimers,
      });
      studyStateRef.current = nextState;
      setStudyState(nextState);
      const saved = saveBlindStudyToStorage(nextState);
      setStorageStatus(saved.storageStatus);

      const nextPairId = state.pack.items[nextIndex]?.pair_id ?? "";
      const seedMs = nextTimers[nextPairId] ?? 0;
      const nextTimer = buildTimerState(
        nextPairId,
        seedMs,
        prevTimer.isManuallyPaused,
        visible,
        now,
      );
      selectedIndexRef.current = nextIndex;
      setSelectedIndex(nextIndex);
      setDecision(null);
      timerStateRef.current = nextTimer;
      setTimerState(nextTimer);
      setNowTickMs(now);
      setErrorMessage(null);
      setStatusMessage(null);
    },
    [],
  );

  const handleToggleTimer = useCallback(() => {
    const now = Date.now();
    const prev = timerStateRef.current;
    const nextTimer =
      prev.isManuallyPaused || prev.isIdlePaused
        ? resumeReviewTimer(prev, now)
        : pauseReviewTimer(prev, now);
    timerStateRef.current = nextTimer;
    setTimerState(nextTimer);
    setNowTickMs(now);
    commitUiCheckpoint(nextTimer);
  }, [commitUiCheckpoint]);

  const touchActivity = useCallback(() => {
    const now = Date.now();
    const nextTimer = recordReviewActivity(timerStateRef.current, now);
    timerStateRef.current = nextTimer;
    setTimerState(nextTimer);
    setNowTickMs(now);
  }, []);

  useEffect(() => {
    if (!activePack) return;
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        return;
      }
      if (event.key === "ArrowLeft" || event.key === "k") {
        event.preventDefault();
        navigateItem(-1);
        return;
      }
      if (event.key === "ArrowRight" || event.key === "j") {
        event.preventDefault();
        navigateItem(1);
        return;
      }
      if (event.key === "p") {
        event.preventDefault();
        handleToggleTimer();
        return;
      }
      const num = Number(event.key);
      if (Number.isInteger(num) && num >= 1 && num <= REVIEW_DECISIONS.length) {
        if (REVIEW_DECISIONS[num - 1] === "confirmed_successor") return;
        event.preventDefault();
        setDecision(REVIEW_DECISIONS[num - 1]);
        touchActivity();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activePack, handleToggleTimer, navigateItem, touchActivity]);

  const activateLoadedPack = (pack: BlindReviewPack) => {
    const nextState = createBlindStudySession(pack);
    const now = Date.now();
    const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
    const firstPairId = pack.items[0]?.pair_id ?? "";
    const freshTimer = buildTimerState(firstPairId, 0, false, visible, now);
    studyStateRef.current = nextState;
    setStudyState(nextState);
    selectedIndexRef.current = 0;
    setSelectedIndex(0);
    setDecision(null);
    setRationale("");
    setPastedPackJson("");
    setConfirmClear(false);
    timerStateRef.current = freshTimer;
    setTimerState(freshTimer);
    setNowTickMs(now);
    const saved = saveBlindStudyToStorage(nextState);
    setStorageStatus(saved.storageStatus);
    setErrorMessage(null);
    setStatusMessage(
      tr("matchingStudy.packLoaded", {
        studyId: pack.study_id,
        total: formatNumber(pack.total_assigned_items),
      }),
    );
  };

  const handleLoadPackFile = async (event: ChangeEvent<HTMLInputElement>) => {
    setErrorMessage(null);
    setStatusMessage(null);
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const pack = parseBlindReviewPackJson(text);
      activateLoadedPack(pack);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Invalid blind review pack JSON");
    } finally {
      if (packFileInputRef.current) packFileInputRef.current.value = "";
    }
  };

  const handleLoadPastedPack = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);
    if (!pastedPackJson.trim()) {
      setErrorMessage(tr("matchingStudy.errorEmptyPaste"));
      return;
    }
    try {
      const pack = parseBlindReviewPackJson(pastedPackJson);
      activateLoadedPack(pack);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Invalid blind review pack JSON");
    }
  };

  const handleSubmitDecision = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);
    if (!studyState || !currentItem) return;
    if (decision === null) {
      setErrorMessage(tr("matchingStudy.errorSelectDecision"));
      return;
    }
    if (decision === "confirmed_successor") {
      setErrorMessage(tr("matchingStudy.successorUnavailable"));
      return;
    }
    if (rationale.trim().length < 5) {
      setErrorMessage(tr("matchingStudy.errorRationaleShort"));
      return;
    }

    const now = Date.now();
    const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
    const activeDurationMs = getActiveDurationMs(timerStateRef.current, now, visible);

    try {
      const recorded = recordBlindStudyDecision(studyState, {
        eventId: makeEventId(),
        item: currentItem,
        decision,
        reviewerId: reviewerId.trim() || "local-operator",
        rationale: rationale.trim(),
        activeDurationMs,
      });
      const updatedState = updateBlindStudyUiState(recorded.state, {
        currentItemIndex: selectedIndex,
        isManuallyPaused: timerStateRef.current.isManuallyPaused,
        inFlightPairTimers: recorded.state.ui_state.in_flight_pair_timers,
      });
      studyStateRef.current = updatedState;
      setStudyState(updatedState);
      const saved = saveBlindStudyToStorage(updatedState);
      setStorageStatus(saved.storageStatus);
      setDecision(null);
      setRationale("");
      const nextTimer = buildTimerState(
        currentItem.pair_id,
        0,
        timerStateRef.current.isManuallyPaused,
        visible,
        now,
      );
      timerStateRef.current = nextTimer;
      setTimerState(nextTimer);
      setNowTickMs(now);
      setStatusMessage(
        tr("matchingStudy.decisionSaved", {
          decision: tr(`matchingStudy.decision.${recorded.event.decision}`),
          pairId: recorded.event.pair_id,
        }),
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to record blinded decision");
    }
  };

  const handleExportSession = (mode: "auto" | "incomplete_export") => {
    if (!studyState) return;
    const content = exportBlindStudySessionJson(studyState, { mode });
    const blob = new Blob([content], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    const slug = studyState.pack.study_id.replace(/[^a-zA-Z0-9_-]+/g, "-");
    link.download = `blind-study-session-${slug}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const handleImportSessionFile = async (event: ChangeEvent<HTMLInputElement>) => {
    setErrorMessage(null);
    setStatusMessage(null);
    const file = event.target.files?.[0];
    if (!file || !studyState) return;
    try {
      const text = await file.text();
      const imported = importBlindStudySessionJson(text, studyState.pack, studyState);
      studyStateRef.current = imported.state;
      setStudyState(imported.state);
      const nextIdx = imported.state.ui_state.current_item_index;
      selectedIndexRef.current = nextIdx;
      setSelectedIndex(nextIdx);
      setDecision(null);
      const nextPairId = imported.state.pack.items[nextIdx]?.pair_id ?? "";
      const seedMs = imported.state.ui_state.in_flight_pair_timers[nextPairId] ?? 0;
      const now = Date.now();
      const visible =
        typeof document === "undefined" ? true : document.visibilityState === "visible";
      const nextTimer = buildTimerState(
        nextPairId,
        seedMs,
        timerStateRef.current.isManuallyPaused,
        visible,
        now,
      );
      timerStateRef.current = nextTimer;
      setTimerState(nextTimer);
      const saved = saveBlindStudyToStorage(imported.state);
      setStorageStatus(saved.storageStatus);
      setStatusMessage(
        tr("matchingStudy.importSessionSuccess", {
          appended: formatNumber(imported.appendedCount),
          replayed: formatNumber(imported.replayedCount),
        }),
      );
    } catch (err) {
      setErrorMessage(
        err instanceof BlindStudyError || err instanceof Error
          ? err.message
          : "Invalid blind study session JSON",
      );
    } finally {
      if (sessionFileInputRef.current) sessionFileInputRef.current.value = "";
    }
  };

  const handleClearSession = () => {
    const cleared = clearBlindStudyStorage();
    const now = Date.now();
    const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
    const freshTimer = buildTimerState("", 0, false, visible, now);
    setStorageStatus(cleared.storageStatus);
    studyStateRef.current = null;
    setStudyState(null);
    selectedIndexRef.current = 0;
    setSelectedIndex(0);
    setDecision(null);
    setRationale("");
    timerStateRef.current = freshTimer;
    setTimerState(freshTimer);
    setConfirmClear(false);
    setErrorMessage(null);
    setStatusMessage(tr("matchingStudy.sessionCleared"));
  };

  const activeMs = getActiveDurationMs(
    timerState,
    nowTickMs,
    typeof document === "undefined" ? true : document.visibilityState === "visible",
  );

  const timerStatusText = !timerState.isVisible
    ? tr("matchingStudy.timerHiddenPaused")
    : timerState.isIdlePaused
      ? tr("matchingStudy.timerIdlePaused")
      : timerState.isManuallyPaused
        ? tr("matchingStudy.timerManualPaused")
        : tr("matchingStudy.timerActive");

  const progressPercent = progress ? Math.round(progress.completionRate * 100) : 0;

  return (
    <section
      id={id}
      aria-labelledby="blind-review-study-title"
      className="min-w-0 space-y-4 overflow-x-hidden rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-3 sm:p-6"
      onPointerDown={touchActivity}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="blind-review-study-title" className="font-serif text-xl font-semibold sm:text-2xl">
              {tr("matchingStudy.title")}
            </h2>
            <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
              {tr("matchingStudy.authorityBadge")}
            </span>
            {activePack && (
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                  activePack.study_mode === "practice"
                    ? "border-[var(--warn)]/60 bg-[var(--surface-2)] text-[var(--warn)]"
                    : "border-[var(--aqua-deep)]/60 bg-[var(--surface-2)] text-[var(--aqua-deep)]"
                }`}
              >
                {activePack.study_mode === "practice"
                  ? tr("matchingStudy.modePracticeBadge")
                  : tr("matchingStudy.modeProspectiveBadge")}
              </span>
            )}
          </div>
          <p className="max-w-[74ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {tr("matchingStudy.intro")}
          </p>
        </div>
      </div>

      <p className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] px-3 py-2 text-xs leading-5 text-[var(--muted)]">
        {tr("matchingStudy.localAuthorityNotice")}
      </p>

      {storageStatus === "unavailable" && (
        <p
          role="status"
          className="rounded-xl border border-[var(--warn)]/60 bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--ink)]"
        >
          {tr("matchingStudy.storageDenied")}
        </p>
      )}

      {storageStatus === "corrupt" && (
        <p
          role="alert"
          className="rounded-xl border border-[var(--warn)]/60 bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--ink)]"
        >
          {tr("matchingStudy.storageCorrupt")}
        </p>
      )}

      {errorMessage && (
        <p
          role="alert"
          className="rounded-xl border border-[var(--warn)]/70 bg-[var(--surface-2)] px-3 py-2 text-xs font-semibold text-[var(--warn)]"
        >
          {errorMessage}
        </p>
      )}

      {statusMessage && (
        <p
          role="status"
          className="rounded-xl border border-[var(--aqua-deep)]/50 bg-[var(--surface-2)] px-3 py-2 text-xs font-semibold text-[var(--aqua-deep)]"
        >
          {statusMessage}
        </p>
      )}

      {!activePack && (
        <div className="space-y-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
          <div className="space-y-1">
            <p className="text-sm font-semibold text-[var(--ink)]">
              {tr("matchingStudy.loadPackTitle")}
            </p>
            <p className="text-xs leading-5 text-[var(--muted)]">
              {tr("matchingStudy.loadPackBody")}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="btn-flat btn-accent min-h-[44px] cursor-pointer gap-1.5 px-3 py-2 text-xs font-semibold">
              <span>{tr("matchingStudy.uploadPackFile")}</span>
              <input
                ref={packFileInputRef}
                type="file"
                accept="application/json,.json"
                onChange={handleLoadPackFile}
                className="sr-only"
              />
            </label>
          </div>

          <form onSubmit={handleLoadPastedPack} className="space-y-2">
            <label className="block space-y-1 text-xs font-semibold text-[var(--ink)]">
              <span>{tr("matchingStudy.pastePackLabel")}</span>
              <textarea
                rows={4}
                value={pastedPackJson}
                onChange={(e) => setPastedPackJson(e.target.value)}
                placeholder={tr("matchingStudy.pastePackPlaceholder")}
                className="min-h-[96px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-3 font-mono text-xs text-[var(--ink)]"
              />
            </label>
            <button
              type="submit"
              className="btn-flat min-h-[44px] px-4 py-2 text-xs font-semibold"
            >
              {tr("matchingStudy.loadPastedPack")}
            </button>
          </form>
        </div>
      )}

      {activePack && studyState && progress && currentItem && (
        <div className="space-y-4">
          <p
            role="status"
            className={`rounded-xl border px-3 py-2 text-xs leading-5 ${
              activePack.study_mode === "practice"
                ? "border-[var(--warn)]/60 bg-[var(--surface-2)] font-semibold text-[var(--warn)]"
                : "border-[var(--aqua-deep)]/40 bg-[var(--surface-2)] text-[var(--ink)]"
            }`}
          >
            {activePack.study_mode === "practice"
              ? tr("matchingStudy.modePracticeNotice")
              : tr("matchingStudy.modeProspectiveNotice")}
          </p>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-2.5 text-xs">
              <p className="text-[11px] text-[var(--muted)]">{tr("matchingStudy.studyIdLabel")}</p>
              <p className="num truncate font-semibold text-[var(--ink)]">{activePack.study_id}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-2.5 text-xs">
              <p className="text-[11px] text-[var(--muted)]">{tr("matchingStudy.cohortLabel")}</p>
              <p className="num truncate font-semibold text-[var(--ink)]">{activePack.cohort}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-2.5 text-xs">
              <p className="text-[11px] text-[var(--muted)]">{tr("matchingStudy.captureLabel")}</p>
              <p className="num truncate font-semibold text-[var(--ink)]">{activePack.capture_id}</p>
            </div>
            <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-2.5 text-xs">
              <p className="text-[11px] text-[var(--muted)]">{tr("matchingStudy.packHashLabel")}</p>
              <p className="num truncate font-semibold text-[var(--ink)]">
                {activePack.pack_content_sha256.slice(0, 12)}
              </p>
            </div>
          </div>

          <div className="space-y-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-[var(--ink)]">
                {tr("matchingStudy.progressLabel")}
              </span>
              <span className="num font-semibold text-[var(--ink)]">
                {tr("matchingStudy.progressSummary", {
                  completed: formatNumber(progress.completedUniquePairs),
                  total: formatNumber(progress.assignedTotal),
                  percent: formatNumber(progressPercent),
                })}
              </span>
            </div>
            <div
              role="progressbar"
              aria-label={tr("matchingStudy.progressLabel")}
              aria-valuemin={0}
              aria-valuemax={progress.assignedTotal}
              aria-valuenow={progress.completedUniquePairs}
              className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface)]"
            >
              <div
                className="blind-progress-fill h-full w-full bg-[var(--aqua-deep)]"
                style={{ transform: `scaleX(${progressPercent / 100})` }}
              />
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[var(--muted)]">
              <span className="num">
                {tr("matchingStudy.metricActiveTime")}: {formatDurationSeconds(progress.totalActiveDurationMs)}
              </span>
              <span className="num">
                {tr("matchingStudy.metricRevisions")}: {formatNumber(progress.correctionCount)}
              </span>
            </div>
          </div>

          <div className="space-y-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => navigateItem(-1)}
                  disabled={effectiveIndex === 0}
                  className="btn-flat min-h-[44px] gap-1 px-3 py-2 text-xs font-semibold"
                >
                  <Icon name="chevronLeft" size={16} />
                  <span>{tr("matchingStudy.prevItem")}</span>
                </button>
                <div className="min-w-0 text-xs">
                  <p className="num font-semibold text-[var(--ink)]">
                    {tr("matchingStudy.itemHeader", {
                      order: formatNumber(currentItem.presentation_order),
                      total: formatNumber(activePack.total_assigned_items),
                      itemId: currentItem.assignment_item_id,
                    })}
                  </p>
                  <p className="num text-[11px] text-[var(--muted)]">
                    {tr("matchingStudy.pairIdLabel")}: {currentItem.pair_id}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => navigateItem(1)}
                  disabled={effectiveIndex >= maxNavigableIndex}
                  title={
                    effectiveIndex >= maxNavigableIndex && effectiveIndex < items.length - 1
                      ? tr("matchingStudy.nextLockedHint")
                      : undefined
                  }
                  aria-describedby={
                    effectiveIndex >= maxNavigableIndex && effectiveIndex < items.length - 1
                      ? "blind-next-locked-hint"
                      : undefined
                  }
                  className="btn-flat min-h-[44px] gap-1 px-3 py-2 text-xs font-semibold"
                >
                  <span>{tr("matchingStudy.nextItem")}</span>
                  <Icon name="chevronRight" size={16} />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--muted)]">
                  <Icon name="clock" size={14} />
                  <span>{tr("matchingStudy.timerLabel")}:</span>
                  <span className="num font-semibold text-[var(--ink)]">
                    {formatDurationSeconds(activeMs)}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                      timerState.isManuallyPaused || timerState.isIdlePaused || !timerState.isVisible
                        ? "border-[var(--warn)]/60 bg-[var(--surface)] text-[var(--warn)]"
                        : "border-[var(--hairline-strong)] bg-[var(--surface)] text-[var(--aqua-deep)]"
                    }`}
                  >
                    {timerStatusText}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleToggleTimer}
                  className="btn-flat min-h-[44px] gap-1.5 px-3 py-2 text-xs font-semibold"
                >
                  <Icon
                    name={timerState.isManuallyPaused || timerState.isIdlePaused ? "play" : "pause"}
                    size={14}
                  />
                  <span>
                    {timerState.isManuallyPaused || timerState.isIdlePaused
                      ? tr("matchingStudy.resumeTimer")
                      : tr("matchingStudy.pauseTimer")}
                  </span>
                </button>
              </div>
            </div>
            {effectiveIndex >= maxNavigableIndex && effectiveIndex < items.length - 1 && (
              <p id="blind-next-locked-hint" className="text-xs font-medium text-[var(--warn)]">
                {tr("matchingStudy.nextLockedHint")}
              </p>
            )}
          </div>

          <div
            key={currentItem.pair_id}
            data-blind-pair-cards="true"
            className="blind-pair-enter grid grid-cols-1 gap-3 sm:grid-cols-2"
          >
            {[
              { label: tr("matchingStudy.leftSide"), product: currentItem.left },
              { label: tr("matchingStudy.rightSide"), product: currentItem.right },
            ].map(({ label, product }) => (
              <div
                key={product.product_id}
                className="min-w-0 space-y-1.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3"
              >
                <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
                  {label}
                </p>
                <p className="break-words text-sm font-semibold text-[var(--ink)]">
                  {product.name}
                </p>
                <p className="break-words text-xs text-[var(--muted)]">
                  {product.brand ?? tr("matchingStudy.unknownBrand")}
                </p>
                <p className="text-xs text-[var(--ink)]">
                  <span className="text-[var(--muted)]">
                    {tr("matchingStudy.rawQuantityLabel")}:{" "}
                  </span>
                  <span className="num font-medium">
                    {product.quantity ?? tr("matchingStudy.missingQuantity")}
                  </span>
                </p>
                <a
                  href={product.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="num inline-flex min-h-[44px] items-center gap-1 text-xs font-semibold text-[var(--aqua-deep)] underline"
                >
                  <span>{tr("matchingStudy.openSource", { code: product.code })}</span>
                  <Icon name="externalLink" size={14} />
                </a>
              </div>
            ))}
          </div>

          <div className="space-y-1 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs">
            <p className="font-semibold text-[var(--ink)]">
              {tr("matchingStudy.currentStatusTitle")}
            </p>
            {resolvedCurrent?.active_event ? (
              <div className="space-y-1">
                <p className="font-semibold text-[var(--aqua-deep)]">
                  {tr("matchingStudy.recordedStatus", {
                    decision: tr(`matchingStudy.decision.${resolvedCurrent.active_event.decision}`),
                    reviewer: resolvedCurrent.active_event.reviewer_id,
                  })}
                </p>
                <p className="break-words text-[var(--muted)]">
                  {resolvedCurrent.active_event.rationale}
                </p>
              </div>
            ) : (
              <p className="text-[var(--muted)]">{tr("matchingStudy.unreviewedStatus")}</p>
            )}
          </div>

          <form
            onSubmit={handleSubmitDecision}
            className="space-y-3 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3.5"
          >
            <fieldset className="space-y-2">
              <legend className="text-xs font-semibold text-[var(--ink)]">
                {tr("matchingStudy.decisionLegend")}
              </legend>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {REVIEW_DECISIONS.map((choice, idx) => {
                  const active = decision === choice;
                  const isSuccessor = choice === "confirmed_successor";
                  return (
                    <button
                      key={choice}
                      type="button"
                      disabled={isSuccessor}
                      title={isSuccessor ? tr("matchingStudy.successorUnavailable") : undefined}
                      onClick={() => {
                        setDecision(choice);
                        touchActivity();
                      }}
                      aria-pressed={active}
                      className={`interactive-card min-h-[44px] rounded-xl border px-3 py-2 text-left text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-48 ${
                        active
                          ? "border-[var(--aqua-deep)] bg-[var(--aqua-deep)] text-[var(--surface)]"
                          : "border-[var(--hairline-strong)] bg-[var(--surface)] text-[var(--ink)] hover:bg-[var(--surface-2)]"
                      }`}
                    >
                      <span className="num mr-1.5 opacity-75">{idx + 1}.</span>
                      <span>{tr(`matchingStudy.decision.${choice}`)}</span>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            <p className="text-xs text-[var(--muted)]">{tr("matchingStudy.successorUnavailable")}</p>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="block space-y-1 text-xs font-semibold text-[var(--ink)]">
                <span>{tr("matchingStudy.reviewerIdLabel")}</span>
                <input
                  type="text"
                  value={reviewerId}
                  onChange={(e) => {
                    setReviewerId(e.target.value);
                    touchActivity();
                  }}
                  maxLength={120}
                  className={fieldClass}
                />
              </label>
              <label className="block space-y-1 text-xs font-semibold text-[var(--ink)] sm:col-span-2">
                <span>{tr("matchingStudy.rationaleLabel")}</span>
                <input
                  type="text"
                  value={rationale}
                  onChange={(e) => {
                    setRationale(e.target.value);
                    touchActivity();
                  }}
                  placeholder={tr("matchingStudy.rationalePlaceholder")}
                  maxLength={1000}
                  className={fieldClass}
                />
              </label>
            </div>

            {decision === null && (
              <p id="blind-decision-required-hint" className="text-xs font-medium text-[var(--warn)]">
                {tr("matchingStudy.decisionRequiredHint")}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="submit"
                disabled={decision === null}
                aria-describedby={decision === null ? "blind-decision-required-hint" : undefined}
                className="btn-flat btn-accent min-h-[44px] px-4 py-2 text-xs font-semibold"
              >
                {resolvedCurrent?.active_event
                  ? tr("matchingStudy.recordRevision")
                  : tr("matchingStudy.recordDecision")}
              </button>
              <p className="text-[11px] text-[var(--muted)]">
                {tr("matchingStudy.shortcutsLegend")}
              </p>
            </div>
          </form>

          <div className="space-y-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
            <p className="text-xs font-semibold text-[var(--ink)]">
              {tr("matchingStudy.sessionControlsTitle")}
            </p>
            <p className="text-xs leading-5 text-[var(--muted)]">
              {progress.completedUniquePairs >= progress.assignedTotal
                ? tr("matchingStudy.completedReadyNotice")
                : tr("matchingStudy.incompleteNotice")}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              {progress.completedUniquePairs >= progress.assignedTotal ? (
                <button
                  type="button"
                  onClick={() => handleExportSession("auto")}
                  className="btn-flat btn-accent min-h-[44px] gap-1.5 px-3 py-2 text-xs font-semibold"
                >
                  <Icon name="download" size={14} />
                  <span>{tr("matchingStudy.exportCompletedJson")}</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handleExportSession("incomplete_export")}
                  className="btn-flat min-h-[44px] gap-1.5 px-3 py-2 text-xs font-semibold"
                >
                  <Icon name="download" size={14} />
                  <span>{tr("matchingStudy.exportIncompleteJson")}</span>
                </button>
              )}

              <label className="btn-flat min-h-[44px] cursor-pointer gap-1.5 px-3 py-2 text-xs font-semibold">
                <span>{tr("matchingStudy.importSessionJson")}</span>
                <input
                  ref={sessionFileInputRef}
                  type="file"
                  accept="application/json,.json"
                  onChange={handleImportSessionFile}
                  className="sr-only"
                />
              </label>

              {!confirmClear ? (
                <button
                  type="button"
                  onClick={() => setConfirmClear(true)}
                  className="btn-flat min-h-[44px] gap-1.5 px-3 py-2 text-xs font-semibold"
                >
                  <Icon name="reset" size={14} />
                  <span>{tr("matchingStudy.clearSession")}</span>
                </button>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold text-[var(--warn)]">
                    {tr("matchingStudy.confirmClearPrompt")}
                  </span>
                  <button
                    type="button"
                    onClick={handleClearSession}
                    className="btn-flat min-h-[44px] border-[var(--warn)] px-3 py-2 text-xs font-semibold text-[var(--warn)]"
                  >
                    {tr("matchingStudy.confirmClearAction")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmClear(false)}
                    className="btn-flat min-h-[44px] px-3 py-2 text-xs font-semibold"
                  >
                    {tr("matchingStudy.cancelClearAction")}
                  </button>
                </div>
              )}
            </div>
            <p className="text-[11px] text-[var(--muted)]" data-storage-key={BLIND_REVIEW_STUDY_STORAGE_KEY}>
              {tr("matchingStudy.privacyNotice")}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
