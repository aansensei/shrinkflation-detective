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
import type { MatchingQueueItem } from "@/lib/matchingQueue";
import {
  REVIEW_DECISIONS,
  appendReviewEvent,
  assessModelRuleDisagreement,
  createEmptyReviewLog,
  createLocalOperatorEvent,
  createReviewTimerState,
  exportReviewBundleJson,
  getActiveDurationMs,
  importReviewBundleJson,
  loadReviewLogFromStorage,
  pauseReviewTimer,
  recordReviewActivity,
  resolvePairDecision,
  resumeReviewTimer,
  saveReviewLogToStorage,
  summarizeReviewLog,
  switchReviewTimerPair,
  tickReviewTimer,
  type ReviewDecision,
  type ReviewLogState,
  type ReviewTimerState,
} from "@/lib/matchingReview";

export interface ReviewWorkbenchProps {
  queueItems: readonly MatchingQueueItem[];
  artifactSha256: string | null;
  sourceStateSha256: string | null;
  cohort: string;
  scoreKind?: string | null;
  unavailableReason?: string | null;
}

const FALLBACK_EN: Record<string, string> = {
  "matchingReview.title": "Local matching review workbench",
  "matchingReview.authorityBadge": "Local operator review only",
  "matchingReview.intro":
    "Inspect candidate pairs side by side and record append-only local decisions in your browser under sd-matching-review-v1. Entering multiple reviewer names here never creates independent second-human adjudication.",
  "matchingReview.unavailableTitle": "Review workbench waiting for a valid queue artifact",
  "matchingReview.unavailableBody":
    "Recording decisions requires a valid matching queue with artifact and source state SHA-256 hashes. Existing local annotations remain available for JSON export.",
  "matchingReview.storageDenied":
    "Browser storage is unavailable or denied. Decisions remain in memory for this session; export JSON to save your log.",
  "matchingReview.storageCorrupt":
    "Stored review log in browser storage failed schema validation and was isolated.",
  "matchingReview.pairProgress": "Pair {current} of {total}",
  "matchingReview.prevPair": "Previous pair",
  "matchingReview.nextPair": "Next pair",
  "matchingReview.timerLabel": "Active pair timer",
  "matchingReview.timerIdlePaused": "Idle paused (60 s inactivity)",
  "matchingReview.timerManualPaused": "Paused",
  "matchingReview.timerHiddenPaused": "Paused (tab hidden)",
  "matchingReview.timerActive": "Tracking active inspection",
  "matchingReview.pauseTimer": "Pause timer",
  "matchingReview.resumeTimer": "Resume timer",
  "matchingReview.leftSide": "Left product",
  "matchingReview.rightSide": "Right product",
  "matchingReview.unknownBrand": "Unknown brand",
  "matchingReview.missingQuantity": "Missing raw quantity",
  "matchingReview.rawQuantityLabel": "Raw quantity",
  "matchingReview.openSource": "Open Food Facts {code}",
  "matchingReview.scoreComparisonTitle": "Model vs baseline comparison",
  "matchingReview.modelScoreLabel": "Model score: {value}",
  "matchingReview.baselineScoreLabel": "Rule baseline: {value}",
  "matchingReview.calibratedProbLabel": "Calibrated probability: {value}%",
  "matchingReview.uncalibratedNotice": "Uncalibrated score only (calibration gate unmet)",
  "matchingReview.disagreementFlag": "Model and rule baseline diverge (delta {delta})",
  "matchingReview.alignedFlag": "Model and rule baseline aligned (delta {delta})",
  "matchingReview.metadataTitle": "Queue and abstention metadata",
  "matchingReview.familyLabel": "Family",
  "matchingReview.discoveryLabel": "Discovery source",
  "matchingReview.decisionStateLabel": "Queue state",
  "matchingReview.unresolvedReasonLabel": "Abstention reason",
  "matchingReview.pilotLabelLabel": "Pilot audit label",
  "matchingReview.pilotPairStatusLabel": "Candidate status",
  "matchingReview.scoreKindLabel": "Score scale",
  "matchingLab.pilotStatus.unreviewed_candidate": "Unreviewed candidate",
  "matchingLab.pilotStatus.inspected_pilot": "Inspected pilot pair",
  "matchingReview.reasonsLabel": "Feature signals",
  "matchingReview.currentStatusTitle": "Current local review state",
  "matchingReview.unreviewedStatus": "No local operator decision recorded yet",
  "matchingReview.staleWarning":
    "Stale decision: bound to an older artifact or source state hash ({reasons}). Record a superseding event below instead of editing history.",
  "matchingReview.shrinkageLimitNote":
    "Comparable variants and coexisting package sizes support unit-price comparison only. Neither establishes historical shrinkage.",
  "matchingReview.authorityLabel": "Review authority",
  "matchingReview.authority.local_operator": "Local operator",
  "matchingReview.authority.independent_adjudication": "Independent adjudication",
  "matchingReview.authority.agent_suggestion": "Agent suggestion",
  "matchingReview.decisionLegend": "Select outcome (keys 1 to 7)",
  "matchingReview.decision.comparable_variant": "Comparable variant",
  "matchingReview.decision.coexisting_package_size": "Coexisting package size",
  "matchingReview.decision.different_variant": "Different variant",
  "matchingReview.decision.confirmed_successor": "Confirmed successor",
  "matchingReview.decision.unknown": "Unknown",
  "matchingReview.decision.skip": "Skip",
  "matchingReview.decision.disagreement": "Disagreement",
  "matchingReview.reviewerIdLabel": "Operator handle",
  "matchingReview.rationaleLabel": "Rationale (minimum 5 characters)",
  "matchingReview.rationalePlaceholder":
    "Cite flavor, sweetener, size, or ambiguity evidence from the source fields.",
  "matchingReview.evidenceCaseIdLabel": "Quantity-evidence case ID",
  "matchingReview.evidenceCaseIdPlaceholder": "e.g. sunpat-2024",
  "matchingReview.evidenceConfirmedLabel":
    "I verified separate dated transition evidence confirming one GTIN replaced the other.",
  "matchingReview.recordDecision": "Record append-only decision",
  "matchingReview.recordCorrection": "Record superseding correction",
  "matchingReview.shortcutsLegend":
    "Shortcuts: Left/Right or k/j navigate pairs, 1 to 7 pick decision, p pauses timer.",
  "matchingReview.sessionMetricsTitle": "Local session metrics",
  "matchingReview.metricCompleted": "Reviewed pairs",
  "matchingReview.metricUnknown": "Unknown",
  "matchingReview.metricSkip": "Skipped",
  "matchingReview.metricDisagreement": "Disagreements",
  "matchingReview.metricCorrections": "Corrections",
  "matchingReview.metricActiveTime": "Active time",
  "matchingReview.exportJson": "Export review log JSON",
  "matchingReview.importJson": "Import review log JSON",
  "matchingReview.importSummary":
    "Imported {appended} new event(s) and replayed {replayed} identical event(s).",
  "matchingReview.privacyNotice":
    "Private local annotations stay in this browser and are never transmitted to any public endpoint.",
  "matchingReview.errorMissingHashes":
    "Artifact or source state SHA-256 is missing; cannot record new decisions.",
  "matchingReview.errorRationaleShort": "Enter a rationale of at least 5 characters.",
  "matchingReview.errorEvidenceRequired":
    "Confirmed successor requires a valid quantity-evidence case ID and confirmation.",
};

const FALLBACK_VI: Record<string, string> = {
  "matchingReview.title": "Bàn kiểm duyệt ghép cặp cục bộ",
  "matchingReview.authorityBadge": "Chỉ là kiểm duyệt vận hành cục bộ",
  "matchingReview.intro":
    "Đối chiếu từng cặp sản phẩm và ghi nhận quyết định bổ sung nối tiếp trong trình duyệt dưới khóa sd-matching-review-v1. Nhập nhiều tên người kiểm duyệt tại đây không tạo ra thẩm định độc lập từ người thứ hai.",
  "matchingReview.unavailableTitle": "Bàn kiểm duyệt đang chờ dữ liệu hàng đợi hợp lệ",
  "matchingReview.unavailableBody":
    "Việc ghi nhận quyết định yêu cầu hàng đợi có mã băm SHA-256 hợp lệ của dữ liệu và trạng thái nguồn. Bạn vẫn có thể xuất JSON cho các ghi chú cục bộ hiện có.",
  "matchingReview.storageDenied":
    "Bộ nhớ trình duyệt không khả dụng hoặc bị từ chối. Quyết định chỉ lưu tạm trong phiên này; hãy xuất JSON để lưu nhật ký.",
  "matchingReview.storageCorrupt":
    "Nhật ký kiểm duyệt trong trình duyệt không đạt kiểm tra cấu trúc và đã được tách riêng.",
  "matchingReview.pairProgress": "Cặp {current} / {total}",
  "matchingReview.prevPair": "Cặp trước",
  "matchingReview.nextPair": "Cặp tiếp theo",
  "matchingReview.timerLabel": "Đồng hồ thao tác cặp hiện tại",
  "matchingReview.timerIdlePaused": "Tạm dừng do nhàn rỗi (60 giây)",
  "matchingReview.timerManualPaused": "Đã tạm dừng",
  "matchingReview.timerHiddenPaused": "Tạm dừng (thẻ ẩn)",
  "matchingReview.timerActive": "Đang đo thời gian kiểm tra",
  "matchingReview.pauseTimer": "Tạm dừng đồng hồ",
  "matchingReview.resumeTimer": "Tiếp tục đồng hồ",
  "matchingReview.leftSide": "Sản phẩm bên trái",
  "matchingReview.rightSide": "Sản phẩm bên phải",
  "matchingReview.unknownBrand": "Chưa rõ thương hiệu",
  "matchingReview.missingQuantity": "Thiếu định lượng gốc",
  "matchingReview.rawQuantityLabel": "Định lượng gốc",
  "matchingReview.openSource": "Open Food Facts {code}",
  "matchingReview.scoreComparisonTitle": "Đối chiếu mô hình và quy tắc",
  "matchingReview.modelScoreLabel": "Điểm mô hình: {value}",
  "matchingReview.baselineScoreLabel": "Điểm quy tắc: {value}",
  "matchingReview.calibratedProbLabel": "Xác suất đã hiệu chuẩn: {value}%",
  "matchingReview.uncalibratedNotice":
    "Chỉ hiển thị điểm chưa hiệu chuẩn (chưa đạt ngưỡng hiệu chuẩn)",
  "matchingReview.disagreementFlag": "Mô hình và quy tắc lệch nhau (chênh lệch {delta})",
  "matchingReview.alignedFlag": "Mô hình và quy tắc đồng thuận (chênh lệch {delta})",
  "matchingReview.metadataTitle": "Thông tin hàng đợi và tạm hoãn",
  "matchingReview.familyLabel": "Nhóm họ",
  "matchingReview.discoveryLabel": "Nguồn phát hiện",
  "matchingReview.decisionStateLabel": "Trạng thái hàng đợi",
  "matchingReview.unresolvedReasonLabel": "Lý do tạm hoãn",
  "matchingReview.pilotLabelLabel": "Nhãn kiểm duyệt mẫu",
  "matchingReview.pilotPairStatusLabel": "Trạng thái ứng viên",
  "matchingReview.scoreKindLabel": "Thang điểm",
  "matchingLab.pilotStatus.unreviewed_candidate": "Ứng viên chưa kiểm duyệt",
  "matchingLab.pilotStatus.inspected_pilot": "Cặp trong tập mẫu đã xem xét",
  "matchingReview.reasonsLabel": "Tín hiệu đặc trưng",
  "matchingReview.currentStatusTitle": "Trạng thái kiểm duyệt cục bộ",
  "matchingReview.unreviewedStatus": "Chưa có quyết định vận hành cục bộ nào",
  "matchingReview.staleWarning":
    "Quyết định đã cũ: gắn với mã băm dữ liệu hoặc trạng thái nguồn trước đó ({reasons}). Hãy ghi một sự kiện thay thế bên dưới thay vì sửa lịch sử.",
  "matchingReview.shrinkageLimitNote":
    "Biến thể tương đương và quy cách đóng gói song hành chỉ dùng để so sánh đơn giá, không chứng minh giảm định lượng theo thời gian.",
  "matchingReview.authorityLabel": "Thẩm quyền kiểm duyệt",
  "matchingReview.authority.local_operator": "Vận hành cục bộ",
  "matchingReview.authority.independent_adjudication": "Thẩm định độc lập",
  "matchingReview.authority.agent_suggestion": "Gợi ý tự động",
  "matchingReview.decisionLegend": "Chọn kết quả (phím 1 đến 7)",
  "matchingReview.decision.comparable_variant": "Biến thể tương đương",
  "matchingReview.decision.coexisting_package_size": "Quy cách đóng gói song hành",
  "matchingReview.decision.different_variant": "Biến thể khác biệt",
  "matchingReview.decision.confirmed_successor": "Kế nhiệm đã xác nhận",
  "matchingReview.decision.unknown": "Chưa rõ",
  "matchingReview.decision.skip": "Bỏ qua",
  "matchingReview.decision.disagreement": "Bất đồng",
  "matchingReview.reviewerIdLabel": "Mã người vận hành",
  "matchingReview.rationaleLabel": "Lý do (tối thiểu 5 ký tự)",
  "matchingReview.rationalePlaceholder":
    "Nêu rõ bằng chứng về hương vị, chất tạo ngọt, dung tích hoặc điểm mơ hồ.",
  "matchingReview.evidenceCaseIdLabel": "Mã hồ sơ bằng chứng định lượng",
  "matchingReview.evidenceCaseIdPlaceholder": "ví dụ: sunpat-2024",
  "matchingReview.evidenceConfirmedLabel":
    "Tôi đã xác minh bằng chứng chuyển tiếp có ngày tháng riêng biệt cho thấy GTIN mới thay thế GTIN cũ.",
  "matchingReview.recordDecision": "Ghi nhận quyết định nối tiếp",
  "matchingReview.recordCorrection": "Ghi nhận sửa đổi thay thế",
  "matchingReview.shortcutsLegend":
    "Phím tắt: Trái/Phải hoặc k/j chuyển cặp, 1 đến 7 chọn kết quả, p tạm dừng đồng hồ.",
  "matchingReview.sessionMetricsTitle": "Số liệu phiên cục bộ",
  "matchingReview.metricCompleted": "Cặp đã kiểm duyệt",
  "matchingReview.metricUnknown": "Chưa rõ",
  "matchingReview.metricSkip": "Bỏ qua",
  "matchingReview.metricDisagreement": "Bất đồng",
  "matchingReview.metricCorrections": "Sửa đổi",
  "matchingReview.metricActiveTime": "Thời gian thao tác",
  "matchingReview.exportJson": "Xuất nhật ký JSON",
  "matchingReview.importJson": "Nhập nhật ký JSON",
  "matchingReview.importSummary":
    "Đã nhập {appended} sự kiện mới và phát lại {replayed} sự kiện trùng khớp.",
  "matchingReview.privacyNotice":
    "Ghi chú cá nhân cục bộ chỉ lưu trong trình duyệt này và không bao giờ gửi tới máy chủ công khai.",
  "matchingReview.errorMissingHashes":
    "Thiếu mã băm SHA-256 của dữ liệu hoặc trạng thái nguồn; không thể ghi quyết định mới.",
  "matchingReview.errorRationaleShort": "Hãy nhập lý do tối thiểu 5 ký tự.",
  "matchingReview.errorEvidenceRequired":
    "Kế nhiệm đã xác nhận yêu cầu mã hồ sơ bằng chứng định lượng hợp lệ và dấu xác nhận.",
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
    return `rev-${crypto.randomUUID()}`;
  }
  return `rev-${Date.now()}-${Math.floor(Math.random() * 1_000_000)}`;
}

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)]";

export function ReviewWorkbench({
  queueItems,
  artifactSha256,
  sourceStateSha256,
  cohort,
  scoreKind = null,
  unavailableReason = null,
}: ReviewWorkbenchProps) {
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

  const [reviewLog, setReviewLog] = useState<ReviewLogState>(() => createEmptyReviewLog());
  const [storageStatus, setStorageStatus] = useState<"ready" | "unavailable" | "corrupt">("ready");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [decision, setDecision] = useState<ReviewDecision>("comparable_variant");
  const [reviewerId, setReviewerId] = useState("local-operator");
  const [rationale, setRationale] = useState("");
  const [evidenceCaseId, setEvidenceCaseId] = useState("");
  const [evidenceConfirmed, setEvidenceConfirmed] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const currentItem = queueItems.length > 0 ? queueItems[Math.min(selectedIndex, queueItems.length - 1)] : null;
  const currentPairId = currentItem?.pair_id ?? "";

  const [timerState, setTimerState] = useState<ReviewTimerState>(() =>
    createReviewTimerState(Date.now(), currentPairId, true),
  );
  const [nowTickMs, setNowTickMs] = useState(() => Date.now());

  useEffect(() => {
    const loaded = loadReviewLogFromStorage();
    setReviewLog(loaded.log);
    setStorageStatus(loaded.storageStatus);
  }, []);

  useEffect(() => {
    setSelectedIndex((prev) => (queueItems.length === 0 ? 0 : Math.min(prev, queueItems.length - 1)));
  }, [queueItems.length]);

  useEffect(() => {
    const now = Date.now();
    const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
    setTimerState((prev) => switchReviewTimerPair(prev, now, currentPairId, visible));
    setNowTickMs(now);
  }, [currentPairId]);

  useEffect(() => {
    const interval = setInterval(() => {
      const now = Date.now();
      const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
      setTimerState((prev) => tickReviewTimer(prev, now, visible));
      setNowTickMs(now);
    }, 1000);
    const onVisibility = () => {
      const now = Date.now();
      const visible = document.visibilityState === "visible";
      setTimerState((prev) => tickReviewTimer(prev, now, visible));
      setNowTickMs(now);
    };
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", onVisibility);
    }
    return () => {
      clearInterval(interval);
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", onVisibility);
      }
    };
  }, []);

  const canRecord =
    !unavailableReason &&
    queueItems.length > 0 &&
    Boolean(artifactSha256) &&
    Boolean(sourceStateSha256);

  const resolvedCurrent = useMemo(() => {
    if (!currentItem) return null;
    return resolvePairDecision(reviewLog, currentItem.pair_id, artifactSha256, sourceStateSha256);
  }, [artifactSha256, currentItem, reviewLog, sourceStateSha256]);

  const disagreement = useMemo(
    () => (currentItem ? assessModelRuleDisagreement(currentItem) : null),
    [currentItem],
  );

  const sessionSummary = useMemo(
    () => summarizeReviewLog(reviewLog, artifactSha256, sourceStateSha256),
    [artifactSha256, reviewLog, sourceStateSha256],
  );

  const navigatePair = useCallback(
    (delta: number) => {
      if (queueItems.length === 0) return;
      setSelectedIndex((prev) => {
        const next = Math.max(0, Math.min(queueItems.length - 1, prev + delta));
        return next;
      });
      setErrorMessage(null);
      setStatusMessage(null);
    },
    [queueItems.length],
  );

  const handleToggleTimer = useCallback(() => {
    const now = Date.now();
    setTimerState((prev) =>
      prev.isManuallyPaused || prev.isIdlePaused
        ? resumeReviewTimer(prev, now)
        : pauseReviewTimer(prev, now),
    );
    setNowTickMs(now);
  }, []);

  const touchActivity = useCallback(() => {
    const now = Date.now();
    setTimerState((prev) => recordReviewActivity(prev, now));
    setNowTickMs(now);
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        return;
      }
      if (event.key === "ArrowLeft" || event.key === "k") {
        event.preventDefault();
        navigatePair(-1);
        return;
      }
      if (event.key === "ArrowRight" || event.key === "j") {
        event.preventDefault();
        navigatePair(1);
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
  }, [handleToggleTimer, navigatePair, touchActivity]);

  const handleSubmitDecision = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);
    if (!canRecord || !currentItem || !artifactSha256 || !sourceStateSha256) {
      setErrorMessage(tr("matchingReview.errorMissingHashes"));
      return;
    }
    if (rationale.trim().length < 5) {
      setErrorMessage(tr("matchingReview.errorRationaleShort"));
      return;
    }
    if (decision === "confirmed_successor" && (!evidenceCaseId.trim() || !evidenceConfirmed)) {
      setErrorMessage(tr("matchingReview.errorEvidenceRequired"));
      return;
    }

    const now = Date.now();
    const activeDurationMs = getActiveDurationMs(timerState, now, true);
    const activeOperatorEvent =
      resolvedCurrent?.active_event && resolvedCurrent.active_event.reviewer_role === "operator"
        ? resolvedCurrent.active_event
        : null;

    try {
      const nextEvent = createLocalOperatorEvent({
        eventId: makeEventId(),
        item: currentItem,
        cohort,
        artifactSha256,
        sourceStateSha256,
        decision,
        reviewerId: reviewerId.trim() || "local-operator",
        rationale: rationale.trim(),
        supersedesEventId: activeOperatorEvent ? activeOperatorEvent.event_id : null,
        activeDurationMs,
        evidenceCaseId: decision === "confirmed_successor" ? evidenceCaseId.trim() : null,
        evidenceConfirmed: decision === "confirmed_successor" ? evidenceConfirmed : null,
      });

      const appended = appendReviewEvent(reviewLog, nextEvent, {
        expectedArtifactSha256: artifactSha256,
        expectedStateSha256: sourceStateSha256,
        expectedCodes: [currentItem.left.code, currentItem.right.code],
      });
      setReviewLog(appended.log);
      const saved = saveReviewLogToStorage(appended.log);
      setStorageStatus(saved.storageStatus);
      setRationale("");
      setEvidenceCaseId("");
      setEvidenceConfirmed(false);
      setTimerState(createReviewTimerState(now, currentItem.pair_id, true));
      setStatusMessage(
        `${nextEvent.pair_id}: ${tr(`matchingReview.decision.${nextEvent.decision}`)}`,
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to record review event");
    }
  };

  const handleExportJson = () => {
    const content = exportReviewBundleJson(reviewLog);
    const blob = new Blob([content], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `matching-review-log-${cohort.replace(/[^a-zA-Z0-9_-]+/g, "-")}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const handleImportFile = async (event: ChangeEvent<HTMLInputElement>) => {
    setErrorMessage(null);
    setStatusMessage(null);
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const imported = importReviewBundleJson(text, reviewLog);
      setReviewLog(imported.log);
      const saved = saveReviewLogToStorage(imported.log);
      setStorageStatus(saved.storageStatus);
      setStatusMessage(
        tr("matchingReview.importSummary", {
          appended: formatNumber(imported.appendedCount),
          replayed: formatNumber(imported.replayedCount),
        }),
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Invalid review JSON import");
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const activeMs = getActiveDurationMs(
    timerState,
    nowTickMs,
    typeof document === "undefined" ? true : document.visibilityState === "visible",
  );

  const timerStatusText = !timerState.isVisible
    ? tr("matchingReview.timerHiddenPaused")
    : timerState.isIdlePaused
      ? tr("matchingReview.timerIdlePaused")
      : timerState.isManuallyPaused
        ? tr("matchingReview.timerManualPaused")
        : tr("matchingReview.timerActive");

  return (
    <section
      id="matching-review-workbench"
      aria-labelledby="matching-review-title"
      className="min-w-0 space-y-4 overflow-x-hidden rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-3 sm:p-6"
      onPointerDown={touchActivity}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="matching-review-title" className="font-serif text-xl font-semibold sm:text-2xl">
              {tr("matchingReview.title")}
            </h2>
            <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
              {tr("matchingReview.authorityBadge")}
            </span>
          </div>
          <p className="max-w-[74ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {tr("matchingReview.intro")}
          </p>
        </div>
      </div>

      {storageStatus === "unavailable" && (
        <p
          role="status"
          className="rounded-xl border border-[var(--warn)]/60 bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--ink)]"
        >
          {tr("matchingReview.storageDenied")}
        </p>
      )}

      {storageStatus === "corrupt" && (
        <p
          role="alert"
          className="rounded-xl border border-[var(--warn)]/60 bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--ink)]"
        >
          {tr("matchingReview.storageCorrupt")}
        </p>
      )}

      {!canRecord && (
        <div
          role="status"
          className="space-y-1.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5"
        >
          <p className="text-sm font-semibold text-[var(--ink)]">
            {tr("matchingReview.unavailableTitle")}
          </p>
          <p className="text-xs leading-5 text-[var(--muted)]">
            {unavailableReason || tr("matchingReview.unavailableBody")}
          </p>
        </div>
      )}

      {canRecord && currentItem && disagreement && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => navigatePair(-1)}
                disabled={selectedIndex === 0}
                className="btn-flat min-h-[44px] gap-1 px-3 py-2 text-xs font-semibold disabled:opacity-50"
              >
                <Icon name="chevronLeft" size={16} />
                <span>{tr("matchingReview.prevPair")}</span>
              </button>
              <span className="num text-xs font-semibold text-[var(--ink)]">
                {tr("matchingReview.pairProgress", {
                  current: formatNumber(selectedIndex + 1),
                  total: formatNumber(queueItems.length),
                })}
              </span>
              <button
                type="button"
                onClick={() => navigatePair(1)}
                disabled={selectedIndex >= queueItems.length - 1}
                className="btn-flat min-h-[44px] gap-1 px-3 py-2 text-xs font-semibold disabled:opacity-50"
              >
                <span>{tr("matchingReview.nextPair")}</span>
                <Icon name="chevronRight" size={16} />
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5 text-xs text-[var(--muted)]">
                <Icon name="clock" size={14} />
                <span>{tr("matchingReview.timerLabel")}:</span>
                <span className="num font-semibold text-[var(--ink)]">
                  {formatDurationSeconds(activeMs)}
                </span>
                <span>({timerStatusText})</span>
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
                    ? tr("matchingReview.resumeTimer")
                    : tr("matchingReview.pauseTimer")}
                </span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {[
              { label: tr("matchingReview.leftSide"), product: currentItem.left },
              { label: tr("matchingReview.rightSide"), product: currentItem.right },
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
                  {product.brand ?? tr("matchingReview.unknownBrand")}
                </p>
                <p className="text-xs text-[var(--ink)]">
                  <span className="text-[var(--muted)]">
                    {tr("matchingReview.rawQuantityLabel")}:{" "}
                  </span>
                  <span className="num font-medium">
                    {product.quantity ?? tr("matchingReview.missingQuantity")}
                  </span>
                </p>
                <a
                  href={product.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="num inline-flex min-h-[44px] items-center gap-1 text-xs font-semibold text-[var(--aqua-deep)] underline"
                >
                  <span>{tr("matchingReview.openSource", { code: product.code })}</span>
                  <Icon name="externalLink" size={14} />
                </a>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="min-w-0 space-y-1.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs">
              <p className="font-semibold text-[var(--ink)]">
                {tr("matchingReview.scoreComparisonTitle")}
              </p>
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                <span className="num text-[var(--ink)]">
                  {tr("matchingReview.modelScoreLabel", {
                    value: formatNumber(currentItem.model_score, { maximumFractionDigits: 3 }),
                  })}
                </span>
                <span className="num text-[var(--muted)]">
                  {tr("matchingReview.baselineScoreLabel", {
                    value: formatNumber(currentItem.baseline_score, { maximumFractionDigits: 3 }),
                  })}
                </span>
              </div>
              <p className="text-[var(--muted)]">
                {currentItem.calibrated_probability !== null
                  ? tr("matchingReview.calibratedProbLabel", {
                      value: formatNumber(currentItem.calibrated_probability * 100, {
                        maximumFractionDigits: 1,
                      }),
                    })
                  : tr("matchingReview.uncalibratedNotice")}
              </p>
              {scoreKind && (
                <p className="break-words text-[var(--muted)]">
                  <span className="font-semibold text-[var(--ink)]">
                    {tr("matchingReview.scoreKindLabel")}:{" "}
                  </span>
                  <span className="num">{scoreKind}</span>
                </p>
              )}
              <p
                className={
                  disagreement.hasDisagreement
                    ? "font-semibold text-[var(--warn)]"
                    : "text-[var(--aqua-deep)]"
                }
              >
                {disagreement.hasDisagreement
                  ? tr("matchingReview.disagreementFlag", {
                      delta: formatNumber(disagreement.scoreDelta, { maximumFractionDigits: 3 }),
                    })
                  : tr("matchingReview.alignedFlag", {
                      delta: formatNumber(disagreement.scoreDelta, { maximumFractionDigits: 3 }),
                    })}
              </p>
            </div>

            <div className="min-w-0 space-y-1.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs">
              <p className="font-semibold text-[var(--ink)]">
                {tr("matchingReview.metadataTitle")}
              </p>
              <p className="break-words text-[var(--muted)]">
                <span className="font-semibold text-[var(--ink)]">
                  {tr("matchingReview.decisionStateLabel")}:{" "}
                </span>
                <span className="num">{currentItem.decision_state}</span>
              </p>
              {currentItem.unresolved_reason && (
                <p className="break-words text-[var(--warn)]">
                  <span className="font-semibold">
                    {tr("matchingReview.unresolvedReasonLabel")}:{" "}
                  </span>
                  <span className="num">{currentItem.unresolved_reason}</span>
                </p>
              )}
              <p className="break-words text-[var(--muted)]">
                <span className="font-semibold text-[var(--ink)]">
                  {tr("matchingReview.discoveryLabel")}:{" "}
                </span>
                <span className="num">{currentItem.discovery_source}</span>
                {" / "}
                <span className="font-semibold text-[var(--ink)]">
                  {tr("matchingReview.familyLabel")}:{" "}
                </span>
                <span className="num">{currentItem.family_id}</span>
              </p>
              {currentItem.pilot_pair_status && (
                <p className="break-words text-[var(--muted)]">
                  <span className="font-semibold text-[var(--ink)]">
                    {tr("matchingReview.pilotPairStatusLabel")}:{" "}
                  </span>
                  <span className="num">
                    {tr(`matchingLab.pilotStatus.${currentItem.pilot_pair_status}`)}
                  </span>
                </p>
              )}
              {currentItem.reviewed_label && (
                <p className="break-words text-[var(--muted)]">
                  <span className="font-semibold text-[var(--ink)]">
                    {tr("matchingReview.pilotLabelLabel")}:{" "}
                  </span>
                  <span className="num">{currentItem.reviewed_label}</span>
                </p>
              )}
              <p className="break-words text-[var(--muted)]">
                <span className="font-semibold text-[var(--ink)]">
                  {tr("matchingReview.reasonsLabel")}:{" "}
                </span>
                <span className="num">{currentItem.reasons.join(", ")}</span>
              </p>
            </div>
          </div>

          <div className="space-y-1.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs">
            <p className="font-semibold text-[var(--ink)]">
              {tr("matchingReview.currentStatusTitle")}
            </p>
            {resolvedCurrent?.active_event ? (
              <div className="space-y-1">
                <p className="text-[var(--ink)]">
                  <span className="font-semibold">
                    {tr(`matchingReview.decision.${resolvedCurrent.active_event.decision}`)}
                  </span>
                  {" ("}
                  {tr("matchingReview.authorityLabel")}:{" "}
                  {tr(`matchingReview.authority.${resolvedCurrent.review_authority ?? "local_operator"}`)}
                  {", "}
                  <span className="num">{resolvedCurrent.active_event.reviewer_id}</span>
                  {")"}
                </p>
                <p className="break-words text-[var(--muted)]">
                  {resolvedCurrent.active_event.rationale}
                </p>
                {resolvedCurrent.is_stale && (
                  <p role="status" className="font-semibold text-[var(--warn)]">
                    {tr("matchingReview.staleWarning", {
                      reasons: resolvedCurrent.stale_reasons.join(", "),
                    })}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-[var(--muted)]">{tr("matchingReview.unreviewedStatus")}</p>
            )}
            <p className="text-[var(--muted)]">{tr("matchingReview.shrinkageLimitNote")}</p>
          </div>

          <form
            onSubmit={handleSubmitDecision}
            className="space-y-3 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3.5"
          >
            <fieldset className="space-y-2">
              <legend className="text-xs font-semibold text-[var(--ink)]">
                {tr("matchingReview.decisionLegend")}
              </legend>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {REVIEW_DECISIONS.map((choice, idx) => {
                  const active = decision === choice;
                  return (
                    <button
                      key={choice}
                      type="button"
                      disabled={choice === "confirmed_successor"}
                      title={choice === "confirmed_successor" ? tr("matchingReview.successorUnavailable") : undefined}
                      onClick={() => {
                        setDecision(choice);
                        touchActivity();
                      }}
                      aria-pressed={active}
                      className={`min-h-[44px] rounded-xl border px-3 py-2 text-left text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                        active
                          ? "border-[var(--aqua-deep)] bg-[var(--aqua-deep)] text-[var(--surface)]"
                          : "border-[var(--hairline-strong)] bg-[var(--surface)] text-[var(--ink)] hover:bg-[var(--surface-2)]"
                      }`}
                    >
                      <span className="num mr-1.5 opacity-75">{idx + 1}.</span>
                      <span>{tr(`matchingReview.decision.${choice}`)}</span>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            <p className="text-xs text-[var(--muted)]">{tr("matchingReview.successorUnavailable")}</p>

            {decision === "confirmed_successor" && (
              <div className="space-y-2 rounded-xl border border-[var(--warn)]/60 bg-[var(--surface)] p-3">
                <label className="block space-y-1 text-xs font-semibold text-[var(--ink)]">
                  <span>{tr("matchingReview.evidenceCaseIdLabel")}</span>
                  <input
                    type="text"
                    value={evidenceCaseId}
                    onChange={(e) => {
                      setEvidenceCaseId(e.target.value);
                      touchActivity();
                    }}
                    placeholder={tr("matchingReview.evidenceCaseIdPlaceholder")}
                    className={fieldClass}
                  />
                </label>
                <label className="flex min-h-[44px] items-center gap-2 text-xs text-[var(--ink)]">
                  <input
                    type="checkbox"
                    checked={evidenceConfirmed}
                    onChange={(e) => {
                      setEvidenceConfirmed(e.target.checked);
                      touchActivity();
                    }}
                    className="h-5 w-5 shrink-0 accent-[var(--aqua-deep)]"
                  />
                  <span>{tr("matchingReview.evidenceConfirmedLabel")}</span>
                </label>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="block space-y-1 text-xs font-semibold text-[var(--ink)]">
                <span>{tr("matchingReview.reviewerIdLabel")}</span>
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
                <span>{tr("matchingReview.rationaleLabel")}</span>
                <input
                  type="text"
                  value={rationale}
                  onChange={(e) => {
                    setRationale(e.target.value);
                    touchActivity();
                  }}
                  placeholder={tr("matchingReview.rationalePlaceholder")}
                  maxLength={1000}
                  className={fieldClass}
                />
              </label>
            </div>

            {errorMessage && (
              <p role="alert" className="text-xs font-semibold text-[var(--warn)]">
                {errorMessage}
              </p>
            )}
            {statusMessage && (
              <p role="status" className="text-xs font-semibold text-[var(--aqua-deep)]">
                {statusMessage}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="submit"
                className="btn-flat btn-accent min-h-[44px] px-4 py-2 text-xs font-semibold"
              >
                {resolvedCurrent?.active_event &&
                resolvedCurrent.active_event.reviewer_role === "operator"
                  ? tr("matchingReview.recordCorrection")
                  : tr("matchingReview.recordDecision")}
              </button>
              <p className="text-[11px] text-[var(--muted)]">
                {tr("matchingReview.shortcutsLegend")}
              </p>
            </div>
          </form>
        </div>
      )}

      <div className="space-y-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
        <p className="text-xs font-semibold text-[var(--ink)]">
          {tr("matchingReview.sessionMetricsTitle")}
        </p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: tr("matchingReview.metricCompleted"), value: formatNumber(sessionSummary.human_reviewed_pairs) },
            { label: tr("matchingReview.metricUnknown"), value: formatNumber(sessionSummary.unknown_pairs) },
            { label: tr("matchingReview.metricSkip"), value: formatNumber(sessionSummary.skip_pairs) },
            { label: tr("matchingReview.metricDisagreement"), value: formatNumber(sessionSummary.disagreement_pairs) },
            { label: tr("matchingReview.metricCorrections"), value: formatNumber(sessionSummary.correction_events) },
            {
              label: tr("matchingReview.metricActiveTime"),
              value: formatDurationSeconds(sessionSummary.total_active_duration_ms),
            },
          ].map((stat) => (
            <div
              key={stat.label}
              className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-2.5"
            >
              <p className="text-[11px] text-[var(--muted)]">{stat.label}</p>
              <p className="num mt-0.5 text-sm font-semibold text-[var(--ink)]">{stat.value}</p>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleExportJson}
            className="btn-flat min-h-[44px] gap-1.5 px-3 py-2 text-xs font-semibold"
          >
            <Icon name="download" size={14} />
            <span>{tr("matchingReview.exportJson")}</span>
          </button>
          <label className="btn-flat min-h-[44px] cursor-pointer gap-1.5 px-3 py-2 text-xs font-semibold">
            <span>{tr("matchingReview.importJson")}</span>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/json,.json"
              onChange={handleImportFile}
              className="sr-only"
            />
          </label>
        </div>
        <p className="text-[11px] text-[var(--muted)]">{tr("matchingReview.privacyNotice")}</p>
      </div>
    </section>
  );
}
