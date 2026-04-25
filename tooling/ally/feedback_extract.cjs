#!/usr/bin/env node
// Purpose: extract stable Ally feedback state from accessibility snapshots or DOM text for tooling/ally/playwright_runner.cjs.

function normalizeWhitespace(value) {
  return String(value || "")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function normalizeComparisonText(value) {
  return normalizeWhitespace(value).toLowerCase();
}

function clonePositions(positions) {
  return Array.isArray(positions) ? positions.map((position) => ({ ...position })) : [];
}

function cloneHighlights(highlights) {
  return Array.isArray(highlights) ? highlights.map((highlight) => ({ ...highlight })) : [];
}

function extractScorePercent(text) {
  const normalized = normalizeWhitespace(text);
  const match = normalized.match(/Accessibility score:\s*(\d+)\s*percent/i) || normalized.match(/(\d+)\s*%/i);
  return match ? Number(match[1]) : null;
}

function extractIssueSummary(text) {
  const normalized = normalizeWhitespace(text);
  const patterns = [
    /\b(This (?:presentation|document|HTML content)[^.]*?with insufficient contrast)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?without (?:a )?description)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?does not have any headings)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?does not have a language set)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?does not have an appropriate heading structure)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?does not begin at one)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?don't have any headers)\b/i,
    /\b(This (?:presentation|document|HTML content)[^.]*?still contains[^.]*)\b/i,
    /(此(?:演示文稿|文档)(?:仍然)?包含没有描述的图像)/i,
    /(此(?:演示文稿|文档)(?:仍然)?包含对比度不足的文本)/i,
    /(此(?:演示文稿|文档)(?:仍然)?包含[^。]*没有描述[^。]*)/i,
    /(此(?:演示文稿|文档)(?:仍然)?包含[^。]*对比度不足[^。]*)/i,
    /\b(Text fragments with insufficient contrast)\b/i,
    /\b(Oops![^.]*?)\b/i,
    /(糟糕！)/i,
  ];
  for (const pattern of patterns) {
    const match = normalized.match(pattern);
    if (match) {
      return normalizeWhitespace(match[1]);
    }
  }
  return null;
}

function extractPageProgress(text) {
  const normalized = normalizeWhitespace(text);
  const explicit = normalized.match(/CURRENT_PAGE\s*(\d+)\D+(?:of|\/)\D*(\d+)/i);
  if (explicit) {
    return {
      pageNumber: Number(explicit[1]),
      pageCount: Number(explicit[2]),
    };
  }
  const fallback = normalized.match(/\b(?:Page|页面)\s+(\d+)\s*(?:of|\/)\s*(\d+)\b/i);
  if (fallback) {
    return {
      pageNumber: Number(fallback[1]),
      pageCount: Number(fallback[2]),
    };
  }
  return {
    pageNumber: null,
    pageCount: null,
  };
}

function extractHighlightProgress(text) {
  const normalized = normalizeWhitespace(text);
  const ratioMatches = Array.from(normalized.matchAll(/\b(\d+)\s*\/\s*(\d+)\b/g));
  const pageProgress = extractPageProgress(normalized);
  const candidateRatios = ratioMatches
    .map((match) => ({
      index: Number(match[1]),
      count: Number(match[2]),
    }))
    .filter((match) => match.index <= match.count)
    .filter(
      (match) =>
        !(
          pageProgress.pageNumber !== null &&
          pageProgress.pageCount !== null &&
          match.index === pageProgress.pageNumber &&
          match.count === pageProgress.pageCount
        )
    );
  const ratioMatch =
    candidateRatios.length > 0 ? candidateRatios[candidateRatios.length - 1] : null;
  const issueCountMatch = normalized.match(/\b(\d+)\s+(?:Text fragments|Images?|Tables?|Headings?)\b/i);
  return {
    highlightIndex: ratioMatch ? ratioMatch.index : null,
    highlightCount: ratioMatch ? ratioMatch.count : issueCountMatch ? Number(issueCountMatch[1]) : null,
  };
}

function extractPositions(text) {
  const normalized = normalizeWhitespace(text);
  const positions = [];
  const slideRegex = /\bslide\s+(\d+)\b/gi;
  const pageRegex = /\bpage\s+(\d+)\b/gi;
  const tableRegex = /\btable\s+(\d+)\b/gi;
  const imageRegex = /\b(image|figure)\s+(\d+)\b/gi;
  const objectRegex = /\b(?:object|shape|picture|textbox)\s+["“]?([^"\n”]+)["”]?/gi;
  for (const match of normalized.matchAll(slideRegex)) {
    positions.push({ kind: "slide", slide_number: Number(match[1]) });
  }
  for (const match of normalized.matchAll(pageRegex)) {
    positions.push({ kind: "page", page_number: Number(match[1]) });
  }
  for (const match of normalized.matchAll(tableRegex)) {
    positions.push({ kind: "table", table_number: Number(match[1]) });
  }
  for (const match of normalized.matchAll(imageRegex)) {
    positions.push({ kind: match[1].toLowerCase(), ordinal: Number(match[2]) });
  }
  for (const match of normalized.matchAll(objectRegex)) {
    positions.push({ kind: "object", object_name: match[1].trim() });
  }
  return positions;
}

function inferRule(summary) {
  const lower = normalizeComparisonText(summary);
  if (lower.includes("without description") || lower.includes("without a description")) {
    return "AlternativeText";
  }
  if (lower.includes("没有描述")) {
    return "AlternativeText";
  }
  if (lower.includes("contrast")) {
    return "Contrast";
  }
  if (lower.includes("对比度不足")) {
    return "Contrast";
  }
  if (lower.includes("header")) {
    return "TableHeaders";
  }
  if (lower.includes("heading")) {
    return "HeadingsPresence";
  }
  if (lower.includes("language")) {
    return "LanguagePresence";
  }
  return "Unknown";
}

function renderFeedbackStateText(state) {
  const lines = [];
  if (state.scorePercent !== null) {
    lines.push(`Accessibility score: ${state.scorePercent} percent`);
  }
  if (Array.isArray(state?.issues) && state.issues.length > 0) {
    for (const issue of state.issues) {
      const label = normalizeWhitespace(issue.label || issue.raw_text || "");
      if (label) {
        lines.push(label);
      }
    }
  } else if (state.issueSummary) {
    lines.push(state.issueSummary);
  }
  if (state.pageNumber !== null && state.pageCount !== null) {
    lines.push(`Page CURRENT_PAGE ${state.pageNumber} of ${state.pageCount}`);
  }
  if (state.highlightIndex !== null && state.highlightCount !== null) {
    lines.push(`${state.highlightIndex} / ${state.highlightCount}`);
  }
  return lines.join("\n");
}

function extractFeedbackStateFromText(text) {
  const normalized = normalizeWhitespace(text);
  const { pageNumber, pageCount } = extractPageProgress(normalized);
  const { highlightIndex, highlightCount } = extractHighlightProgress(normalized);
  const issueSummary = extractIssueSummary(normalized);
  return {
    scorePercent: extractScorePercent(normalized),
    issueSummary,
    pageNumber,
    pageCount,
    highlightIndex,
    highlightCount,
    highlightRegion: null,
    isBusy: /Uploading new file|Verifying new file|Loading Instructor Feedback|Loading preview/i.test(normalized),
    rawText: normalized,
  };
}

function buildIssuesFromFeedbackState(state) {
  if (Array.isArray(state?.issues) && state.issues.length > 0) {
    return state.issues.map((issue) => ({
      rule: issue.rule || inferRule(issue.label || issue.raw_text || ""),
      label: normalizeWhitespace(issue.label || issue.raw_text || ""),
      severity: "Unknown",
      positions: clonePositions(issue.positions),
      highlights: cloneHighlights(issue.highlights),
      raw_text: normalizeWhitespace(issue.raw_text || issue.label || ""),
    }));
  }
  if (!state || !state.issueSummary) {
    return [];
  }
  const positions = extractPositions(state.issueSummary);
  if (state.pageNumber !== null && state.pageCount !== null) {
    positions.push({
      kind: "page",
      page_number: state.pageNumber,
      page_count: state.pageCount,
    });
  }
  if (state.highlightIndex !== null && state.highlightCount !== null) {
    positions.push({
      kind: "highlight",
      highlight_index: state.highlightIndex,
      highlight_count: state.highlightCount,
    });
  }
  if (state.highlightRegion) {
    positions.push({
      kind: "highlight_region",
      page_number: state.highlightRegion.pageNumber,
      highlight_id: state.highlightRegion.highlightId,
      coordinate_space: state.highlightRegion.coordinateSpace,
      unit: state.highlightRegion.unit,
      top: state.highlightRegion.top,
      left: state.highlightRegion.left,
      width: state.highlightRegion.width,
      height: state.highlightRegion.height,
      page_width: state.highlightRegion.pageWidth,
      page_height: state.highlightRegion.pageHeight,
    });
  }
  return [
    {
      rule: inferRule(state.issueSummary),
      label: state.issueSummary,
      severity: "Unknown",
      positions,
      highlights: [],
      raw_text: state.issueSummary,
    },
  ];
}

function isMeaningfulState(state) {
  return Boolean(
    state &&
      (state.scorePercent !== null ||
        (Array.isArray(state.issues) && state.issues.length > 0) ||
        state.issueSummary ||
        state.pageNumber !== null ||
        state.highlightCount !== null)
  );
}

function mergeFeedbackStates(primary, secondary) {
  if (!isMeaningfulState(primary)) {
    return secondary;
  }
  if (!isMeaningfulState(secondary)) {
    return primary;
  }
  const rawTextParts = [primary.rawText, secondary.rawText].filter(Boolean);
  return {
    scorePercent: primary.scorePercent ?? secondary.scorePercent,
    issues:
      Array.isArray(primary.issues) && primary.issues.length > 0
        ? primary.issues
        : Array.isArray(secondary.issues) && secondary.issues.length > 0
          ? secondary.issues
          : [],
    issueSummary: primary.issueSummary ?? secondary.issueSummary,
    pageNumber: primary.pageNumber ?? secondary.pageNumber,
    pageCount: primary.pageCount ?? secondary.pageCount,
    highlightIndex: primary.highlightIndex ?? secondary.highlightIndex,
    highlightCount: primary.highlightCount ?? secondary.highlightCount,
    highlightRegion: primary.highlightRegion ?? secondary.highlightRegion,
    isBusy: Boolean(primary.isBusy || secondary.isBusy),
    rawText: rawTextParts.join("\n").trim(),
  };
}

function sameFeedbackSummary(left, right) {
  return normalizeComparisonText(left || "") === normalizeComparisonText(right || "");
}

function looksLikeUploadPrompt(state) {
  const rawText = normalizeComparisonText(state?.rawText || "");
  return (
    rawText.includes("upload a version with") ||
    rawText.includes("drag a file to upload") ||
    rawText.includes("browse") ||
    rawText.includes("上传具有") ||
    rawText.includes("拖动文件以上传") ||
    rawText.includes("浏览")
  );
}

function shouldTreatFeedbackStateAsComplete({ state, preUploadState, responseCountAfterUpload }) {
  if (
    !isMeaningfulState(state) ||
    state.isBusy ||
    responseCountAfterUpload <= 0 ||
    state.scorePercent === null ||
    looksLikeUploadPrompt(state)
  ) {
    return false;
  }
  if ((Array.isArray(state.issues) && state.issues.length > 0) || state.issueSummary) {
    return true;
  }
  if (
    state.pageNumber !== null ||
    state.highlightCount !== null ||
    (preUploadState &&
      preUploadState.scorePercent === state.scorePercent &&
      sameFeedbackSummary(preUploadState.issueSummary, state.issueSummary))
  ) {
    return true;
  }
  return false;
}

async function snapshotFeedbackText(frame, snapshotKind) {
  if (snapshotKind === "aria") {
    if (typeof frame.ariaSnapshot !== "function") {
      return "";
    }
    return await frame.ariaSnapshot({ depth: 12, timeout: 5000 }).catch(() => "");
  }
  if (snapshotKind === "dom") {
    return await frame.locator("body").innerText({ timeout: 3000 }).catch(() => "");
  }
  return "";
}

async function readFeedbackState(frame) {
  const ariaText = await snapshotFeedbackText(frame, "aria");
  const ariaState = ariaText ? extractFeedbackStateFromText(ariaText) : null;
  if (isMeaningfulState(ariaState)) {
    return {
      ...ariaState,
      source: "aria",
      rawText: renderFeedbackStateText(ariaState) || ariaState.rawText,
    };
  }

  const domText = await snapshotFeedbackText(frame, "dom");
  const domState = domText ? extractFeedbackStateFromText(domText) : null;
  if (isMeaningfulState(domState)) {
    return {
      ...domState,
      source: "dom",
      rawText: renderFeedbackStateText(domState) || domState.rawText,
    };
  }

  const mergedState = mergeFeedbackStates(ariaState, domState);
  return mergedState
    ? {
        ...mergedState,
        source: "fallback",
        rawText: renderFeedbackStateText(mergedState) || mergedState.rawText,
      }
    : {
        scorePercent: null,
        issues: [],
        issueSummary: null,
        pageNumber: null,
        pageCount: null,
        highlightIndex: null,
        highlightCount: null,
        highlightRegion: null,
        isBusy: false,
        rawText: "",
        source: "empty",
      };
}

module.exports = {
  buildIssuesFromFeedbackState,
  extractFeedbackStateFromText,
  readFeedbackState,
  renderFeedbackStateText,
  shouldTreatFeedbackStateAsComplete,
};
