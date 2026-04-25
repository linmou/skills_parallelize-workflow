#!/usr/bin/env node
// Purpose: drive an authenticated Chrome DevTools session through Ally and emit structured feedback JSON for tooling/ally/local_api.py.

const fs = require("fs");
const path = require("path");
const process = require("process");
const {
  normalizeName,
  pickContentItem,
} = require("./content_list_match.cjs");
const {
  buildFeedbackLaunchUrlFromContentItem,
  extractLaunchUrlFromCapture,
} = require("./feedback_launch.cjs");
const {
  buildIssuesFromFeedbackState,
  extractFeedbackStateFromText,
  shouldTreatFeedbackStateAsComplete,
} = require("./feedback_extract.cjs");

function now() {
  return new Date().toISOString();
}

function sleep(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function ensureDir(dirPath) {
  fs.mkdirSync(dirPath, { recursive: true });
}

function sameIssueSummary(left, right) {
  return normalizeName(left) === normalizeName(right);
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

function mergeFeedbackState(primary, fallback) {
  if (!isMeaningfulState(primary)) {
    return fallback || emptyFeedbackState();
  }
  if (!isMeaningfulState(fallback)) {
    return primary;
  }
  return {
    scorePercent: primary.scorePercent ?? fallback.scorePercent,
    issues:
      Array.isArray(primary.issues) && primary.issues.length > 0
        ? primary.issues
        : Array.isArray(fallback.issues) && fallback.issues.length > 0
          ? fallback.issues
          : [],
    issueSummary: primary.issueSummary ?? fallback.issueSummary,
    pageNumber: primary.pageNumber ?? fallback.pageNumber,
    pageCount: primary.pageCount ?? fallback.pageCount,
    highlightIndex: primary.highlightIndex ?? fallback.highlightIndex,
    highlightCount: primary.highlightCount ?? fallback.highlightCount,
    allHighlightRegions:
      Array.isArray(primary.allHighlightRegions) && primary.allHighlightRegions.length > 0
        ? primary.allHighlightRegions
        : Array.isArray(fallback.allHighlightRegions) && fallback.allHighlightRegions.length > 0
          ? fallback.allHighlightRegions
          : [],
    highlightRegion: primary.highlightRegion ?? fallback.highlightRegion,
    isBusy: Boolean(primary.isBusy || fallback.isBusy),
    rawText: [primary.rawText, fallback.rawText].filter(Boolean).join("\n").trim(),
    source: primary.source || fallback.source,
  };
}

function emptyFeedbackState() {
  return {
    scorePercent: null,
    issues: [],
    issueSummary: null,
    pageNumber: null,
    pageCount: null,
    highlightIndex: null,
    highlightCount: null,
    allHighlightRegions: [],
    highlightRegion: null,
    isBusy: false,
    rawText: "",
    source: "empty",
  };
}

function enrichResultState(resultState, preUploadState) {
  if (!resultState || !preUploadState) {
    return resultState;
  }
  if (
    !sameIssueSummary(resultState.issueSummary, preUploadState.issueSummary) &&
    resultState.scorePercent !== preUploadState.scorePercent
  ) {
    return resultState;
  }
  return {
    ...resultState,
    pageNumber: resultState.pageNumber ?? preUploadState.pageNumber,
    pageCount: resultState.pageCount ?? preUploadState.pageCount,
    highlightIndex: resultState.highlightIndex ?? preUploadState.highlightIndex,
    highlightCount: resultState.highlightCount ?? preUploadState.highlightCount,
    allHighlightRegions:
      Array.isArray(resultState.allHighlightRegions) && resultState.allHighlightRegions.length > 0
        ? resultState.allHighlightRegions
        : Array.isArray(preUploadState.allHighlightRegions)
          ? preUploadState.allHighlightRegions
          : [],
    highlightRegion: resultState.highlightRegion ?? preUploadState.highlightRegion,
    rawText: resultState.rawText || preUploadState.rawText,
  };
}

function isTerminalFeedbackError(state) {
  const rawText = String(state?.rawText || "");
  return /Oops!|Something went wrong|似乎发生问题|糟糕！/i.test(rawText);
}

function hasLocationMetadata(state) {
  return Boolean(state && (state.highlightCount !== null || state.highlightRegion));
}

function normalizeIssueLabel(value) {
  return normalizeName(value)
    .replace(/\bincrease score up to\b.*$/i, "")
    .replace(/\bchevron_right\b.*$/i, "")
    .trim();
}

function sameIssueLabel(left, right) {
  return normalizeIssueLabel(left) === normalizeIssueLabel(right);
}

function appendIssueLocationPositions(issue, state) {
  const positions = Array.isArray(issue?.positions) ? issue.positions.map((position) => ({ ...position })) : [];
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
  return {
    ...issue,
    positions,
  };
}

function mergeIssueDetail(issue, detailState) {
  if (!detailState || !hasLocationMetadata(detailState)) {
    return {
      ...issue,
      positions: Array.isArray(issue.positions) ? issue.positions.map((position) => ({ ...position })) : [],
      highlights: Array.isArray(issue.highlights) ? issue.highlights.map((highlight) => ({ ...highlight })) : [],
    };
  }
  return {
    ...appendIssueLocationPositions(issue, detailState),
    highlights: collectIssueHighlights(issue, detailState),
  };
}

function collectIssueHighlights(issue, detailState) {
  if (!detailState || !Array.isArray(detailState.allHighlightRegions) || detailState.allHighlightRegions.length === 0) {
    return Array.isArray(issue.highlights) ? issue.highlights.map((highlight) => ({ ...highlight })) : [];
  }
  return detailState.allHighlightRegions.map((highlight) => ({
    page_number: highlight.pageNumber,
    highlight_index: highlight.highlightIndex,
    highlight_count: highlight.highlightCount,
    highlight_id: highlight.highlightId,
    coordinate_space: highlight.coordinateSpace,
    unit: highlight.unit,
    top: highlight.top,
    left: highlight.left,
    width: highlight.width,
    height: highlight.height,
    page_width: highlight.pageWidth,
    page_height: highlight.pageHeight,
    is_active: Boolean(highlight.isActive),
  }));
}

function hasIssueSpecificDetail(state, issue) {
  if (!state) {
    return false;
  }
  if (state.highlightCount !== null || state.highlightRegion) {
    return true;
  }
  return Boolean(
    state.issueSummary &&
      sameIssueLabel(state.issueSummary, issue.label) &&
      state.pageNumber !== null &&
      state.pageCount !== null
  );
}

function latestServerError(requestLog) {
  const matches = requestLog.filter((entry) => Number(entry.status) >= 500);
  return matches.length > 0 ? matches[matches.length - 1] : null;
}

async function readStdin() {
  return await new Promise((resolve, reject) => {
    let chunks = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => {
      chunks += chunk;
    });
    process.stdin.on("end", () => resolve(chunks));
    process.stdin.on("error", reject);
  });
}

async function fetchJson(url, init) {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new Error(`CDP HTTP request failed: ${response.status} ${response.statusText} for ${url}`);
  }
  return await response.json();
}

async function fetchText(url, init) {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new Error(`CDP HTTP request failed: ${response.status} ${response.statusText} for ${url}`);
  }
  return await response.text();
}

function cdpHttpBase(endpoint) {
  const url = new URL(endpoint);
  if (url.protocol === "http:" || url.protocol === "https:") {
    return `${url.protocol}//${url.host}`;
  }
  if (url.protocol === "ws:" || url.protocol === "wss:") {
    const protocol = url.protocol === "wss:" ? "https:" : "http:";
    return `${protocol}//${url.host}`;
  }
  throw new Error(`Unsupported ALLY_CHROME_CDP_URL protocol: ${url.protocol}`);
}

async function listTargets(cdpBaseUrl) {
  const payload = await fetchJson(`${cdpBaseUrl}/json/list`);
  if (!Array.isArray(payload)) {
    throw new Error("CDP /json/list returned an unexpected payload.");
  }
  return payload;
}

async function closeTarget(cdpBaseUrl, targetId) {
  await fetchText(`${cdpBaseUrl}/json/close/${targetId}`);
}

async function activateTarget(cdpBaseUrl, targetId) {
  await fetchText(`${cdpBaseUrl}/json/activate/${targetId}`);
}

async function openNewPage(cdpBaseUrl, url) {
  const payload = await fetchJson(`${cdpBaseUrl}/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!payload || typeof payload !== "object" || !payload.id) {
    throw new Error("CDP /json/new returned an unexpected payload.");
  }
  return payload;
}

async function waitForTarget(cdpBaseUrl, predicate, timeoutMs, label) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const targets = await listTargets(cdpBaseUrl);
    const match = predicate(targets);
    if (match) {
      return match;
    }
    await sleep(500);
  }
  throw new Error(`Timed out waiting for ${label}.`);
}

class CdpSession {
  constructor(webSocketDebuggerUrl) {
    this._webSocketDebuggerUrl = webSocketDebuggerUrl;
    this._socket = null;
    this._nextId = 1;
    this._pending = new Map();
    this._eventHandlers = new Map();
  }

  async connect() {
    this._socket = new WebSocket(this._webSocketDebuggerUrl);
    this._socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this._pending.has(message.id)) {
        const pending = this._pending.get(message.id);
        this._pending.delete(message.id);
        clearTimeout(pending.timer);
        if (message.error) {
          pending.reject(new Error(message.error.message || JSON.stringify(message.error)));
        } else {
          pending.resolve(message.result);
        }
        return;
      }
      if (!message.method) {
        return;
      }
      const handlers = this._eventHandlers.get(message.method) || [];
      for (const handler of handlers) {
        handler(message.params || {});
      }
    };
    this._socket.onclose = () => {
      for (const pending of this._pending.values()) {
        clearTimeout(pending.timer);
        pending.reject(new Error("CDP socket closed."));
      }
      this._pending.clear();
    };
    await new Promise((resolve, reject) => {
      const openTimer = setTimeout(() => reject(new Error(`Timed out connecting to ${this._webSocketDebuggerUrl}.`)), 15000);
      this._socket.onopen = () => {
        clearTimeout(openTimer);
        resolve();
      };
      this._socket.onerror = () => {
        clearTimeout(openTimer);
        reject(new Error(`Failed to connect to ${this._webSocketDebuggerUrl}.`));
      };
    });
  }

  on(method, handler) {
    const handlers = this._eventHandlers.get(method) || [];
    handlers.push(handler);
    this._eventHandlers.set(method, handlers);
  }

  async send(method, params = {}, timeoutMs = 15000) {
    if (!this._socket || this._socket.readyState !== this._socket.OPEN) {
      throw new Error(`CDP socket is not open for ${method}.`);
    }
    const id = this._nextId;
    this._nextId += 1;
    return await new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this._pending.delete(id);
        reject(new Error(`Timed out waiting for CDP response to ${method}.`));
      }, timeoutMs);
      this._pending.set(id, { resolve, reject, timer });
      this._socket.send(JSON.stringify({ id, method, params }));
    });
  }

  async evaluate(expression, returnByValue = true, timeoutMs = 15000, userGesture = false) {
    const result = await this.send(
      "Runtime.evaluate",
      {
        expression,
        awaitPromise: true,
        returnByValue,
        userGesture,
      },
      timeoutMs
    );
    if (result.exceptionDetails) {
      throw new Error(result.exceptionDetails.text || "Runtime.evaluate failed.");
    }
    return result.result;
  }

  close() {
    if (this._socket && this._socket.readyState < this._socket.CLOSING) {
      this._socket.close();
    }
  }
}

function flattenAxNodes(nodes) {
  const parts = [];
  for (const node of nodes || []) {
    if (node.name && typeof node.name.value === "string") {
      parts.push(node.name.value);
    }
    if (node.value && typeof node.value.value === "string") {
      parts.push(node.value.value);
    }
  }
  return parts.join("\n");
}

async function readAxText(session) {
  await session.send("Accessibility.enable").catch(() => undefined);
  const result = await session.send("Accessibility.getFullAXTree", {}, 20000).catch(() => null);
  if (!result || !Array.isArray(result.nodes)) {
    return "";
  }
  return flattenAxNodes(result.nodes);
}

async function readFeedbackDomSnapshot(session) {
  const result = await session.evaluate(`(() => {
    const iframe = document.querySelector("iframe.ally-iframe");
    const doc = iframe && iframe.contentDocument;
    const panel = doc && doc.querySelector(".ally-if-right-panel");
    const input = doc && doc.querySelector("input[type=file]");
    const parsePixels = (value) => {
      const match = String(value || "").match(/-?\\d+(?:\\.\\d+)?/);
      return match ? Number(match[0]) : null;
    };
    const parseStyleDimension = (styleText, propertyName) => {
      const match = String(styleText || "").match(
        new RegExp("\\\\b" + propertyName + ":\\\\s*(-?\\\\d+(?:\\\\.\\\\d+)?)px", "i")
      );
      return match ? Number(match[1]) : null;
    };
    const pageNodes = Array.from(doc ? doc.querySelectorAll(".ally-pdf-preview-page[data-page]") : []);
    const issueList = Array.from(doc ? doc.querySelectorAll("#ally-if-all-issues-list [data-issue]") : []).map((element) => {
      const labelNode = element.querySelector(".ally-if-listed-issue span");
      const label = (labelNode ? labelNode.textContent : element.innerText || "").trim();
      return {
        rule: (element.getAttribute("data-issue") || "").trim(),
        label,
        raw_text: label,
      };
    }).filter((issue) => issue.label);
    const activeHighlightNode = Array.from(doc ? doc.querySelectorAll("[data-highlight-id]") : []).find((element) => {
      const numberNode = element.querySelector(".ally-pdf-preview-page-highlights-number");
      return Boolean(numberNode && numberNode.classList.contains("active"));
    });
    const activeHighlightNumberNode = activeHighlightNode
      ? activeHighlightNode.querySelector(".ally-pdf-preview-page-highlights-number")
      : null;
    const activeHighlightRatioMatch = String(activeHighlightNumberNode ? activeHighlightNumberNode.textContent || "" : "").match(
      /(\\d+)\\s*\\/\\s*(\\d+)/
    );
    const highlightsCountNode = doc ? doc.querySelector(".ally-highlights-count") : null;
    const allHighlightRegions = Array.from(doc ? doc.querySelectorAll("[data-highlight-id]") : []).map((element) => {
      const numberNode = element.querySelector(".ally-pdf-preview-page-highlights-number");
      const ratioMatch = String(numberNode ? numberNode.textContent || "" : "").match(/(\\d+)\\s*\\/\\s*(\\d+)/);
      const pageNode = element.closest(".ally-pdf-preview-page[data-page]");
      const pageStyle = pageNode ? pageNode.getAttribute("style") || "" : "";
      return {
        pageNumber: pageNode ? Number(pageNode.getAttribute("data-page")) : null,
        highlightId: Number(element.getAttribute("data-highlight-id")),
        highlightIndex: ratioMatch ? Number(ratioMatch[1]) : null,
        highlightCount: ratioMatch ? Number(ratioMatch[2]) : null,
        coordinateSpace: "pdf_preview_page",
        unit: "px",
        top: parsePixels(element.style.top),
        left: parsePixels(element.style.left),
        width: parsePixels(element.style.width),
        height: parsePixels(element.style.height),
        pageWidth: parseStyleDimension(pageStyle, "width"),
        pageHeight: parseStyleDimension(pageStyle, "height"),
        isActive: Boolean(numberNode && numberNode.classList.contains("active")),
      };
    }).filter((highlight) => highlight.highlightId || highlight.highlightIndex || highlight.pageNumber);
    const activeHighlightRegion = activeHighlightNode
      ? (() => {
          const pageNode = activeHighlightNode.closest(".ally-pdf-preview-page[data-page]");
          const pageStyle = pageNode ? pageNode.getAttribute("style") || "" : "";
          return {
            pageNumber: pageNode ? Number(pageNode.getAttribute("data-page")) : null,
            highlightId: Number(activeHighlightNode.getAttribute("data-highlight-id")),
            coordinateSpace: "pdf_preview_page",
            unit: "px",
            top: parsePixels(activeHighlightNode.style.top),
            left: parsePixels(activeHighlightNode.style.left),
            width: parsePixels(activeHighlightNode.style.width),
            height: parsePixels(activeHighlightNode.style.height),
            pageWidth: parseStyleDimension(pageStyle, "width"),
            pageHeight: parseStyleDimension(pageStyle, "height"),
          };
        })()
      : null;
    return {
      iframeReady: Boolean(doc && doc.body),
      panelText: panel ? panel.innerText : "",
      bodyText: doc && doc.body ? doc.body.innerText : "",
      hasFileInput: Boolean(input),
      issues: issueList,
      activeHighlightIndex: activeHighlightRatioMatch ? Number(activeHighlightRatioMatch[1]) : null,
      activeHighlightCount: highlightsCountNode ? parsePixels(highlightsCountNode.textContent || "") : null,
      allHighlightRegions,
      activeHighlightRegion,
      pageCountFromPreview: pageNodes.length > 0 ? pageNodes.length : null,
    };
  })()`);
  return (
    result.value || {
      iframeReady: false,
      panelText: "",
      bodyText: "",
      hasFileInput: false,
      issues: [],
      activeHighlightIndex: null,
      activeHighlightCount: null,
      allHighlightRegions: [],
      activeHighlightRegion: null,
      pageCountFromPreview: null,
    }
  );
}

async function readFeedbackHtml(session) {
  const result = await session.evaluate(`(() => {
    const iframe = document.querySelector("iframe.ally-iframe");
    const doc = iframe && iframe.contentDocument;
    if (doc && doc.documentElement) {
      return doc.documentElement.outerHTML;
    }
    return document.documentElement.outerHTML;
  })()`, true, 30000);
  return String(result.value || "");
}

async function writeArtifacts(session, artifactDir, prefix) {
  ensureDir(artifactDir);
  const screenshotPath = path.join(artifactDir, `${prefix}.png`);
  const htmlPath = path.join(artifactDir, `${prefix}.html`);
  await session.send("Page.enable").catch(() => undefined);
  const screenshot = await session.send("Page.captureScreenshot", { format: "png", fromSurface: true }, 30000);
  fs.writeFileSync(screenshotPath, Buffer.from(screenshot.data, "base64"));
  fs.writeFileSync(htmlPath, await readFeedbackHtml(session), "utf8");
  return { screenshot_path: screenshotPath, html_path: htmlPath };
}

async function waitForIframeReady(session, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const snapshot = await readFeedbackDomSnapshot(session);
    if (snapshot.iframeReady && (snapshot.panelText || snapshot.bodyText)) {
      return snapshot;
    }
    await sleep(1000);
  }
  throw new Error("Timed out waiting for the Ally feedback iframe to load.");
}

async function readFeedbackState(session) {
  const axText = await readAxText(session).catch(() => "");
  const axState = axText ? extractFeedbackStateFromText(axText) : null;
  const snapshot = await readFeedbackDomSnapshot(session);
  const domText = [snapshot.panelText, snapshot.bodyText].filter(Boolean).join("\n");
  const domState = domText ? extractFeedbackStateFromText(domText) : null;
  const merged = mergeFeedbackState(
    axState && isMeaningfulState(axState) ? { ...axState, source: "ax" } : null,
    domState && isMeaningfulState(domState) ? { ...domState, source: "dom" } : null
  );
  if (!isMeaningfulState(merged)) {
    return {
      ...emptyFeedbackState(),
      source: "empty",
      hasFileInput: snapshot.hasFileInput,
      issues: snapshot.issues,
      highlightIndex: snapshot.activeHighlightIndex,
      highlightCount: snapshot.activeHighlightCount,
      allHighlightRegions: snapshot.allHighlightRegions,
      highlightRegion: snapshot.activeHighlightRegion,
    };
  }
  return {
    ...merged,
    issues:
      Array.isArray(snapshot.issues) && snapshot.issues.length > 0
        ? snapshot.issues
        : Array.isArray(merged.issues)
          ? merged.issues
          : [],
    pageCount: merged.pageCount ?? snapshot.pageCountFromPreview ?? null,
    highlightIndex: snapshot.activeHighlightIndex ?? merged.highlightIndex,
    highlightCount: snapshot.activeHighlightCount ?? merged.highlightCount,
    allHighlightRegions:
      Array.isArray(snapshot.allHighlightRegions) && snapshot.allHighlightRegions.length > 0
        ? snapshot.allHighlightRegions
        : Array.isArray(merged.allHighlightRegions)
          ? merged.allHighlightRegions
          : [],
    highlightRegion: merged.highlightRegion ?? snapshot.activeHighlightRegion,
    rawText: merged.rawText || snapshot.panelText || snapshot.bodyText || "",
    source: merged.source || "dom",
    hasFileInput: snapshot.hasFileInput,
  };
}

async function navigateContentTargetToAllContent(session) {
  const result = await session.evaluate(`(() => {
    const current = location.href;
    if (/\\/content(?:\\?|$)/.test(current) && !/ruleName=/.test(current)) {
      return { url: current, changed: false };
    }
    const directLink = Array.from(document.querySelectorAll("a[href]")).find((element) => {
      const href = element.getAttribute("href") || "";
      return /\\/content(?:\\?|$)/.test(href) && !/ruleName=/.test(href);
    });
    if (directLink && directLink.href) {
      location.href = directLink.href;
      return { url: directLink.href, changed: true };
    }
    const url = new URL(current);
    const pathMatch = url.pathname.match(/^(\\/ir\\/clients\\/[^/]+\\/courses\\/[^/]+)\\//);
    if (!pathMatch) {
      return { url: current, changed: false };
    }
    const contentUrl = url.origin + pathMatch[1] + "/content";
    if (contentUrl !== current) {
      location.href = contentUrl;
      return { url: contentUrl, changed: true };
    }
    return { url: current, changed: false };
  })()`);
  return result.value || { url: "", changed: false };
}

async function readContentListState(session) {
  const result = await session.evaluate(`(() => {
    const controls = Array.from(document.querySelectorAll("button, a, [role='button']"));
    const controlPayload = controls.map((element) => {
      const text = (element.innerText || element.textContent || "").trim();
      const title = element.getAttribute("title") || "";
      const ariaLabel = element.getAttribute("aria-label") || "";
      const rect = element.getBoundingClientRect();
      return {
        text,
        title,
        ariaLabel,
        href: element.href || element.getAttribute("href") || "",
        externalId:
          element.getAttribute("data-ally-file-eid") ||
          element.getAttribute("data-ally-content-id") ||
          element.getAttribute("data-ally-content-ref") ||
          "",
        disabled: Boolean(
          element.disabled ||
            element.getAttribute("aria-disabled") === "true" ||
            element.getAttribute("disabled") !== null
        ),
        centerX: rect.left + rect.width / 2,
        centerY: rect.top + rect.height / 2,
      };
    });
    const isNavigationItem = (item) => /^(next page|previous page|close|continue|clear)$/i.test(
      [item.text, item.title, item.ariaLabel].join(" ").trim()
    );
    const looksLikeFileName = (text) => /\.(pptx|docx|pdf|xlsx?)\b/i.test(String(text || ""));
    const visibleItems = controlPayload.filter((item) => {
      if (isNavigationItem(item)) {
        return false;
      }
      if (item.externalId) {
        return true;
      }
      if (/launchinstructorfeedback/i.test(item.href) || /opens in new window/i.test(item.text)) {
        return true;
      }
      return looksLikeFileName(item.text);
    });
    const currentPageMatch = (document.body ? document.body.innerText : "").match(/You're on page\\s+(\\d+)/i);
    return {
      bodyText: document.body ? document.body.innerText : "",
      visibleItems,
      currentPage: currentPageMatch ? Number(currentPageMatch[1]) : null,
      pageSignature: visibleItems
        .slice(0, 5)
        .map((item) => item.text)
        .join(" | "),
      nextPageControl:
        controlPayload.find((item) => /next page/i.test([item.text, item.title, item.ariaLabel].join(" "))) || null,
    };
  })()`);
  return (
    result.value || {
      bodyText: "",
      visibleItems: [],
      currentPage: null,
      pageSignature: "",
      nextPageControl: null,
    }
  );
}

async function clickAtPoint(session, x, y) {
  await session.send("Input.dispatchMouseEvent", {
    type: "mouseMoved",
    x,
    y,
    button: "none",
  });
  await session.send("Input.dispatchMouseEvent", {
    type: "mousePressed",
    x,
    y,
    button: "left",
    clickCount: 1,
  });
  await session.send("Input.dispatchMouseEvent", {
    type: "mouseReleased",
    x,
    y,
    button: "left",
    clickCount: 1,
  });
}

function normalizedCandidates(...values) {
  return values.map((value) => normalizeName(value)).filter(Boolean);
}

async function waitForContentPageChange(session, previousSignature, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await readContentListState(session);
    if (state.pageSignature && state.pageSignature !== previousSignature) {
      return state;
    }
    await sleep(1000);
  }
  return await readContentListState(session);
}

async function waitForContentTargetReady(session, candidateNames, timeoutMs) {
  const request = {
    target_name: candidateNames[0] || "",
    content_name: candidateNames[1] || "",
    external_id: candidateNames[2] || "",
  };
  const deadline = Date.now() + timeoutMs;
  const visitedPages = new Set();
  while (Date.now() < deadline) {
    const payload = await readContentListState(session);
    const visibleItems = Array.isArray(payload.visibleItems) ? payload.visibleItems : [];
    const matchedItem = pickContentItem(visibleItems, request);
    const bodyText = String(payload.bodyText || "");
    if (
      matchedItem ||
      normalizedCandidates(...candidateNames).some((target) => normalizeName(bodyText).includes(target))
    ) {
      return;
    }
    const isStillLoading =
      visibleItems.length === 0 &&
      (!bodyText.trim() || /\bloading\b/i.test(bodyText) || /\bplease wait\b/i.test(bodyText));
    if (isStillLoading) {
      await sleep(1000);
      continue;
    }
    const nextPageControl = payload.nextPageControl;
    const pageMarker = `${payload.currentPage ?? "?"}:${payload.pageSignature || bodyText.slice(0, 200)}`;
    const canAdvance = Boolean(
      nextPageControl &&
        !nextPageControl.disabled &&
        Number.isFinite(nextPageControl.centerX) &&
        Number.isFinite(nextPageControl.centerY)
    );
    if (!canAdvance || visitedPages.has(pageMarker)) {
      break;
    }
    visitedPages.add(pageMarker);
    await clickAtPoint(session, Number(nextPageControl.centerX), Number(nextPageControl.centerY));
    await waitForContentPageChange(session, payload.pageSignature, 15000);
    await sleep(1000);
  }
  throw new Error(
    `Timed out waiting for the Ally content list to expose any of: ${candidateNames.filter(Boolean).join(", ")}.`
  );
}

async function clickContentItem(session, candidateNames) {
  const result = await session.evaluate(`(() => {
    const normalize = (value) => String(value || "")
      .replace(/\\[(\\d+)\\](?=\\.[^.]+$)/g, "")
      .replace(/\\s+\\./g, ".")
      .replace(/\\bstill\\b/gi, "")
      .replace(/\\s+/g, " ")
      .trim()
      .toLowerCase();
    const extractExternalId = (value) => {
      const text = String(value || "");
      const externalIdMatch = text.match(/[?&]externalId=([^&#]+)/i);
      if (externalIdMatch) {
        return decodeURIComponent(externalIdMatch[1]);
      }
      const contentRefMatch = text.match(/[?&](?:contentId|contentRef|fileEid)=([^&#]+)/i);
      if (contentRefMatch) {
        return decodeURIComponent(contentRefMatch[1]);
      }
      return "";
    };
    const pickItem = (items, request) => {
      const normalizedCandidates = [request.target_name, request.content_name].map(normalize).filter(Boolean);
      const requestedExternalId = String(request.external_id || "").trim();
      const normalizedItems = Array.isArray(items)
        ? items.map((item) => ({
            ...item,
            text: String(item.text || ""),
            normalizedText: normalize(item.text || ""),
            externalId:
              String(item.externalId || "").trim() ||
              extractExternalId(item.href || "") ||
              extractExternalId(item.dataAllyInvoke || ""),
          }))
        : [];
      if (requestedExternalId) {
        const byExternalId = normalizedItems.find((item) => item.externalId === requestedExternalId);
        if (byExternalId) {
          return byExternalId;
        }
      }
      return normalizedItems.find((item) =>
        normalizedCandidates.some((candidate) => item.normalizedText.includes(candidate))
      ) || null;
    };
    const candidateNames = ${JSON.stringify(candidateNames)};
    const candidates = Array.from(document.querySelectorAll("button, a, [role='button']"));
    const items = candidates.map((element) => ({
      element,
      text: element.innerText || element.textContent || "",
      href: element.href || element.getAttribute("href") || "",
      externalId:
        element.getAttribute("data-ally-file-eid") ||
        element.getAttribute("data-ally-content-id") ||
        element.getAttribute("data-ally-content-ref") ||
        "",
    }));
    const exact = pickItem(items, {
      target_name: candidateNames[0] || "",
      content_name: candidateNames[1] || "",
      external_id: candidateNames[2] || "",
    });
    if (!exact) {
      return { clicked: false };
    }
    exact.element.scrollIntoView({ block: "center", inline: "center" });
    const rect = exact.element.getBoundingClientRect();
    const text = (exact.element.innerText || "").trim();
    return {
      clicked: true,
      text,
      matchKind: exact.externalId && String(candidateNames[2] || "") === exact.externalId ? "external_id" : "contains_name",
      centerX: rect.left + rect.width / 2,
      centerY: rect.top + rect.height / 2,
    };
  })()`, true, 15000);
  if (!result.value || !result.value.clicked) {
    throw new Error(`Could not find Ally content item named any of: ${candidateNames.filter(Boolean).join(", ")}.`);
  }
  const centerX = Number(result.value.centerX);
  const centerY = Number(result.value.centerY);
  await clickAtPoint(session, centerX, centerY);
  return result.value;
}

async function triggerFeedbackLaunch(session, candidateNames) {
  const result = await session.evaluate(`(() => {
    const normalize = (value) => String(value || "")
      .replace(/\\[(\\d+)\\](?=\\.[^.]+$)/g, "")
      .replace(/\\s+\\./g, ".")
      .replace(/\\bstill\\b/gi, "")
      .replace(/\\s+/g, " ")
      .trim()
      .toLowerCase();
    const extractExternalId = (value) => {
      const text = String(value || "");
      const externalIdMatch = text.match(/[?&]externalId=([^&#]+)/i);
      if (externalIdMatch) {
        return decodeURIComponent(externalIdMatch[1]);
      }
      const contentRefMatch = text.match(/[?&](?:contentId|contentRef|fileEid)=([^&#]+)/i);
      if (contentRefMatch) {
        return decodeURIComponent(contentRefMatch[1]);
      }
      return "";
    };
    const pickItem = (items, request) => {
      const normalizedCandidates = [request.target_name, request.content_name].map(normalize).filter(Boolean);
      const requestedExternalId = String(request.external_id || "").trim();
      const normalizedItems = Array.isArray(items)
        ? items.map((item) => ({
            ...item,
            text: String(item.text || ""),
            normalizedText: normalize(item.text || ""),
            externalId:
              String(item.externalId || "").trim() ||
              extractExternalId(item.href || "") ||
              extractExternalId(item.dataAllyInvoke || ""),
          }))
        : [];
      if (requestedExternalId) {
        const byExternalId = normalizedItems.find((item) => item.externalId === requestedExternalId);
        if (byExternalId) {
          return byExternalId;
        }
      }
      return normalizedItems.find((item) =>
        normalizedCandidates.some((candidate) => item.normalizedText.includes(candidate))
      ) || null;
    };
    const candidateNames = ${JSON.stringify(candidateNames)};
    const candidates = Array.from(document.querySelectorAll("button, a, [role='button']"));
    const items = candidates.map((element) => ({
      element,
      text: element.innerText || element.textContent || "",
      href: element.href || element.getAttribute("href") || "",
      externalId:
        element.getAttribute("data-ally-file-eid") ||
        element.getAttribute("data-ally-content-id") ||
        element.getAttribute("data-ally-content-ref") ||
        "",
    }));
    const exact = pickItem(items, {
      target_name: candidateNames[0] || "",
      content_name: candidateNames[1] || "",
      external_id: candidateNames[2] || "",
    });
    if (!exact) {
      return { clicked: false };
    }
    const attrs = Object.fromEntries(Array.from(exact.element.attributes).map((attribute) => [attribute.name, attribute.value]));
    exact.element.scrollIntoView({ block: "center", inline: "center" });
    const rect = exact.element.getBoundingClientRect();
    window.__allyLaunchCapture = {
      urls: [],
      originalOpen: window.open,
    };
    window.open = function(...args) {
      try {
        window.__allyLaunchCapture.urls.push(args.map((value) => String(value)).join(" | "));
      } catch (error) {
        window.__allyLaunchCapture.urls.push("");
      }
      return {
        closed: false,
        focus() {},
        postMessage() {},
      };
    };
    const text = (exact.element.innerText || "").trim();
    return {
      clicked: true,
      attrs,
      fromPageUrl: location.href,
      locale: document.documentElement.lang || navigator.language || "en",
      platformName: "canvas",
      platformUi: "unknown",
      matchKind: exact.externalId && String(candidateNames[2] || "") === exact.externalId ? "external_id" : "contains_name",
      centerX: rect.left + rect.width / 2,
      centerY: rect.top + rect.height / 2,
    };
  })()`, true, 20000, true);
  if (!result.value || !result.value.clicked) {
    throw new Error(`Could not find Ally content item named any of: ${candidateNames.filter(Boolean).join(", ")}.`);
  }

  const payload = result.value;
  await clickAtPoint(session, Number(payload.centerX), Number(payload.centerY));
  await sleep(2000);
  const captureResult = await session.evaluate(`(() => {
    const capture = window.__allyLaunchCapture || { urls: [] };
    if (capture.originalOpen) {
      window.open = capture.originalOpen;
    }
    delete window.__allyLaunchCapture;
    return { urls: capture.urls || [] };
  })()`);
  const launchUrl =
    extractLaunchUrlFromCapture(captureResult.value) ||
    buildFeedbackLaunchUrlFromContentItem({
      fromPageUrl: payload.fromPageUrl,
      attrs: payload.attrs || {},
      locale: payload.locale,
      platformName: payload.platformName,
      platformUi: payload.platformUi,
    });

  return {
    attrs: payload.attrs || {},
    launchUrl,
    matchKind: payload.matchKind || "contains_name",
  };
}

async function openFeedbackWindow(session, launchUrl) {
  await session.evaluate(`(() => {
    const launchUrl = ${JSON.stringify(launchUrl)};
    window.open(launchUrl);
    return true;
  })()`, true, 15000, true);
}

async function closeMatchingFeedbackTargets(cdpBaseUrl, targetName) {
  const normalizedTarget = normalizeName(targetName);
  const targets = await listTargets(cdpBaseUrl);
  const matches = targets.filter(
    (target) =>
      target.type === "page" &&
      String(target.url || "").includes("launchinstructorfeedback") &&
      normalizeName(target.title || "").includes(normalizedTarget)
  );
  for (const target of matches) {
    await closeTarget(cdpBaseUrl, target.id).catch(() => undefined);
  }
}

async function waitForFeedbackTarget(cdpBaseUrl, targetName, previousTargetIds, timeoutMs) {
  const normalizedTarget = normalizeName(targetName);
  return await waitForTarget(
    cdpBaseUrl,
    (targets) => {
      const freshMatch = targets.find(
        (target) =>
          target.type === "page" &&
          !previousTargetIds.has(target.id) &&
          String(target.url || "").includes("launchinstructorfeedback") &&
          normalizeName(target.title || "").includes(normalizedTarget)
      );
      if (freshMatch) {
        return freshMatch;
      }
      return (
        targets.find(
          (target) =>
            target.type === "page" &&
            String(target.url || "").includes("launchinstructorfeedback") &&
            normalizeName(target.title || "").includes(normalizedTarget)
        ) || null
      );
    },
    timeoutMs,
    `feedback window for '${targetName}'`
  );
}

async function waitForFeedbackTargetByLaunchUrl(cdpBaseUrl, launchUrl, previousTargetIds, timeoutMs) {
  const parsedLaunchUrl = new URL(launchUrl);
  const externalId = parsedLaunchUrl.searchParams.get("externalId");
  return await waitForTarget(
    cdpBaseUrl,
    (targets) =>
      targets.find((target) => {
        if (target.type !== "page" || previousTargetIds.has(target.id)) {
          return false;
        }
        const targetUrl = String(target.url || "");
        if (!targetUrl) {
          return false;
        }
        if (targetUrl.startsWith(launchUrl)) {
          return true;
        }
        if (targetUrl.includes("launchinstructorfeedback")) {
          return !externalId || targetUrl.includes(`externalId=${externalId}`);
        }
        if (targetUrl.includes("instructorfeedback")) {
          return true;
        }
        return false;
      }) || null,
    timeoutMs,
    `feedback window for '${launchUrl}'`
  );
}

async function findFileInputObjectId(session) {
  const buttonExpression = `(() => {
    const doc = document.querySelector("iframe.ally-iframe")?.contentDocument;
    if (!doc) {
      return { clicked: false, reason: "no_feedback_doc" };
    }
    const textMatches = /replace|upload new file|upload|browse|try again|continue/i;
    const queue = [doc];
    const visited = new Set();
    const clickables = [];
    while (queue.length > 0) {
      const root = queue.shift();
      if (!root || visited.has(root)) {
        continue;
      }
      visited.add(root);
      if (typeof root.querySelectorAll === "function") {
        clickables.push(...Array.from(root.querySelectorAll("button, a, [role='button'], label")));
        for (const element of root.querySelectorAll("*")) {
          if (element.shadowRoot) {
            queue.push(element.shadowRoot);
          }
        }
      }
    }
    const control = clickables.find((element) => {
      const text = [element.innerText, element.textContent, element.getAttribute("title"), element.getAttribute("aria-label")]
        .filter(Boolean)
        .join(" ");
      return textMatches.test(text.trim());
    });
    if (!control) {
      return { clicked: false, reason: "control_not_found" };
    }
    control.click();
    return {
      clicked: true,
      text: (control.innerText || control.textContent || control.getAttribute("aria-label") || control.getAttribute("title") || "").trim(),
    };
  })()`;
  const inputExpression = `(() => {
    const doc = document.querySelector("iframe.ally-iframe")?.contentDocument;
    if (!doc) {
      return null;
    }
    const queue = [doc];
    const visited = new Set();
    while (queue.length > 0) {
      const root = queue.shift();
      if (!root || visited.has(root)) {
        continue;
      }
      visited.add(root);
      if (typeof root.querySelector === "function") {
        const directInput = root.querySelector("input[type=file]");
        if (directInput) {
          return directInput;
        }
      }
      if (typeof root.querySelectorAll === "function") {
        for (const element of root.querySelectorAll("*")) {
          if (element.shadowRoot) {
            queue.push(element.shadowRoot);
          }
        }
      }
    }
    return null;
  })()`;

  for (let attempt = 0; attempt < 10; attempt += 1) {
    const inputHandle = await session.evaluate(inputExpression, false, 15000);
    if (inputHandle.objectId) {
      return inputHandle.objectId;
    }
    await session.evaluate(buttonExpression).catch(() => undefined);
    await sleep(1000);
  }
  throw new Error("Could not find the Ally replacement file input.");
}

async function setFileInputFiles(session, filePath) {
  await session.send("DOM.enable").catch(() => undefined);
  const objectId = await findFileInputObjectId(session);
  try {
    await session.send("DOM.setFileInputFiles", { objectId, files: [filePath] }, 30000);
    await session.send(
      "Runtime.callFunctionOn",
      {
        objectId,
        functionDeclaration: `function() {
          this.dispatchEvent(new Event("input", { bubbles: true }));
          this.dispatchEvent(new Event("change", { bubbles: true }));
        }`,
        awaitPromise: false,
        userGesture: true,
      },
      15000
    );
  } finally {
    await session.send("Runtime.releaseObject", { objectId }).catch(() => undefined);
  }
}

async function ensureUploadTriggered(session, filePath, requestLog, responseCountBeforeUpload) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const state = await readFeedbackState(session).catch(() => emptyFeedbackState());
    const responseCountAfterUpload = requestLog.length - responseCountBeforeUpload;
    const stillShowingUploadPane =
      Boolean(state.hasFileInput) ||
      /upload a version|drop file to upload|browse/i.test(String(state.rawText || ""));
    if (responseCountAfterUpload > 0 || !stillShowingUploadPane) {
      return;
    }
    await sleep(3000);
    if (attempt < 2) {
      await setFileInputFiles(session, filePath);
    }
  }
}

async function openIssueDetail(session, issueRule, issueLabel) {
  const result = await session.evaluate(`(() => {
    const doc = document.querySelector("iframe.ally-iframe")?.contentDocument;
    if (!doc) {
      return { clicked: false, reason: "no_feedback_doc" };
    }
    const normalize = (value) => String(value || "")
      .replace(/\\s+/g, " ")
      .trim()
      .toLowerCase();
    const issueRule = ${JSON.stringify(issueRule || "")};
    const issueLabel = ${JSON.stringify(issueLabel || "")};
    const allIssueButtons = Array.from(doc.querySelectorAll("[data-issue]"));
    const candidate =
      allIssueButtons.find((element) => normalize(element.getAttribute("data-issue")) === normalize(issueRule)) ||
      allIssueButtons.find((element) => normalize(element.innerText || "").includes(normalize(issueLabel))) ||
      (allIssueButtons.length === 1 ? allIssueButtons[0] : null);
    if (!candidate) {
      return {
        clicked: false,
        reason: "issue_not_found",
        availableIssues: allIssueButtons.map((element) => ({
          issue: element.getAttribute("data-issue") || "",
          text: normalize(element.innerText || ""),
        })),
      };
    }
    const list = doc.querySelector("#ally-if-all-issues-list");
    if (list) {
      list.classList.remove("ng-hide");
      list.setAttribute("aria-hidden", "false");
      list.style.display = "block";
      list.style.visibility = "visible";
    }
    const win = doc.defaultView || window;
    const event = new win.MouseEvent("click", {
      bubbles: true,
      cancelable: true,
      view: win,
    });
    candidate.dispatchEvent(event);
    return {
      clicked: true,
      issue: candidate.getAttribute("data-issue") || "",
      text: (candidate.innerText || "").trim(),
    };
  })()`, true, 15000, true);
  return result.value || { clicked: false, reason: "empty_result" };
}

async function waitForIssueLocationMetadata(session, baselineState, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let lastState = baselineState;
  while (Date.now() < deadline) {
    const currentState = await readFeedbackState(session).catch(() => null);
    if (currentState) {
      lastState = currentState;
    }
    await sleep(1000);
  }
  return lastState;
}

async function maybeDrillIntoIssueDetails(session, resultState) {
  const issues = buildIssuesFromFeedbackState(resultState);
  if (issues.length === 0) {
    return resultState;
  }
  const drilledIssues = [];
  for (const issue of issues) {
    if (issue.rule === "Unknown") {
      drilledIssues.push(issue);
      continue;
    }
    const clickResult = await openIssueDetail(session, issue.rule, issue.label);
    if (!clickResult.clicked) {
      drilledIssues.push(issue);
      continue;
    }
    const detailedState = await waitForIssueLocationMetadata(session, resultState, 20000);
    if (hasIssueSpecificDetail(detailedState, issue)) {
      drilledIssues.push(mergeIssueDetail(issue, detailedState));
      continue;
    }
    drilledIssues.push({
      ...issue,
      positions: Array.isArray(issue.positions) ? issue.positions.map((position) => ({ ...position })) : [],
    });
  }
  return {
    ...resultState,
    issues: drilledIssues,
  };
}

async function waitForResult(session, timeoutMs, preUploadState, responseCountBeforeUpload, requestLog) {
  const deadline = Date.now() + timeoutMs;
  let lastState = emptyFeedbackState();
  while (Date.now() < deadline) {
    const responseCountAfterUpload = requestLog.length - responseCountBeforeUpload;
    try {
      lastState = await readFeedbackState(session);
    } catch (error) {
      const serverError = latestServerError(requestLog);
      if (serverError) {
        throw new Error(
          `Ally upload request failed with HTTP ${serverError.status} at ${serverError.url}. last_state=${JSON.stringify(lastState)}`
        );
      }
      throw error;
    }
    if (isTerminalFeedbackError(lastState)) {
      const serverError = latestServerError(requestLog);
      if (serverError) {
        throw new Error(
          `Ally reported a terminal upload error after HTTP ${serverError.status} at ${serverError.url}. last_state=${JSON.stringify(lastState)}`
        );
      }
      throw new Error(`Ally reported a terminal upload error. last_state=${JSON.stringify(lastState)}`);
    }
    if (
      shouldTreatFeedbackStateAsComplete({
        state: lastState,
        preUploadState,
        responseCountAfterUpload,
      })
    ) {
      return lastState;
    }
    await sleep(2000);
  }
  throw new Error(`Timed out waiting for Ally feedback. last_state=${JSON.stringify(lastState)}`);
}

async function main() {
  const rawPayload = await readStdin();
  const request = JSON.parse(rawPayload);
  const artifactDir = request.artifact_dir || path.join(process.cwd(), "reports", "ally_api_jobs", request.job_id || "manual");
  ensureDir(artifactDir);
  fs.writeFileSync(path.join(artifactDir, "runner_request.json"), JSON.stringify(request, null, 2), "utf8");

  const cdpUrl = process.env.ALLY_CHROME_CDP_URL || "";
  if (!cdpUrl) {
    throw new Error("ALLY_CHROME_CDP_URL is required. Launch Chrome with a remote debugging port and point this runner at that CDP endpoint.");
  }

  const cdpBaseUrl = cdpHttpBase(cdpUrl);
  const requestLog = [];
  const requestLogPath = path.join(artifactDir, "network_log.json");
  let openedCourseTargetId = null;
  let feedbackTargetId = null;
  let feedbackSession = null;
  let afterUploadArtifacts = null;
  let uploadedFile = false;

  try {
    const openedCoursePage = await openNewPage(cdpBaseUrl, request.course_tool_url);
    openedCourseTargetId = openedCoursePage.id;
    await activateTarget(cdpBaseUrl, openedCourseTargetId).catch(() => undefined);

    const allyTarget = await waitForTarget(
      cdpBaseUrl,
      (targets) =>
        targets.find(
          (target) =>
            target.parentId === openedCourseTargetId &&
            String(target.url || "").includes("prod.ally.ac/ir/clients/")
        ) || null,
      60000,
      "the Ally iframe target"
    );

    const contentSession = new CdpSession(allyTarget.webSocketDebuggerUrl);
    await contentSession.connect();
    await contentSession.send("Runtime.enable");
    await navigateContentTargetToAllContent(contentSession);
    const contentCandidates = [request.target_name, request.content_name, request.external_id];
    await waitForContentTargetReady(contentSession, contentCandidates, 60000);
    await closeMatchingFeedbackTargets(cdpBaseUrl, request.target_name);
    const previousTargetIds = new Set((await listTargets(cdpBaseUrl)).map((target) => target.id));
    const matchedItem = await triggerFeedbackLaunch(contentSession, contentCandidates);
    await openFeedbackWindow(contentSession, matchedItem.launchUrl);
    const feedbackTarget = await waitForFeedbackTargetByLaunchUrl(
      cdpBaseUrl,
      matchedItem.launchUrl,
      previousTargetIds,
      60000
    );
    contentSession.close();
    feedbackTargetId = feedbackTarget.id;
    await activateTarget(cdpBaseUrl, feedbackTargetId).catch(() => undefined);
    feedbackSession = new CdpSession(feedbackTarget.webSocketDebuggerUrl);
    await feedbackSession.connect();
    await feedbackSession.send("Runtime.enable");
    await feedbackSession.send("Page.enable").catch(() => undefined);
    await feedbackSession.send("Network.enable").catch(() => undefined);
    feedbackSession.on("Network.responseReceived", (payload) => {
      const url = String(payload?.response?.url || "");
      if (url.includes("ally") || url.includes("instructure")) {
        requestLog.push({
          at: now(),
          status: payload.response.status,
          url,
        });
      }
    });

    await waitForIframeReady(feedbackSession, 60000);
    const preUploadState = await readFeedbackState(feedbackSession);
    const artifactsBefore = await writeArtifacts(feedbackSession, artifactDir, "before_upload");
    const responseCountBeforeUpload = requestLog.length;
    await setFileInputFiles(feedbackSession, request.file_path);
    await ensureUploadTriggered(feedbackSession, request.file_path, requestLog, responseCountBeforeUpload);
    uploadedFile = true;
    let resultState = await waitForResult(
      feedbackSession,
      15 * 60 * 1000,
      preUploadState,
      responseCountBeforeUpload,
      requestLog
    );
    resultState = enrichResultState(resultState, preUploadState);
    resultState = await maybeDrillIntoIssueDetails(feedbackSession, resultState);
    afterUploadArtifacts = await writeArtifacts(feedbackSession, artifactDir, "after_upload");
    const issues =
      Array.isArray(resultState.issues) && resultState.issues.length > 0
        ? resultState.issues
        : buildIssuesFromFeedbackState(resultState);
    const feedbackUrl = new URL(feedbackTarget.url);
    const response = {
      score_percent: resultState.scorePercent,
      matched_item: {
        name: request.target_name,
        match_kind: matchedItem.matchKind || "contains_name",
      },
      raw_feedback_text: resultState.rawText,
      issues,
      course_url: request.course_tool_url,
      content_url: allyTarget.url,
      external_id: request.external_id || feedbackUrl.searchParams.get("externalId"),
      artifacts: {
        before_upload: artifactsBefore,
        after_upload: afterUploadArtifacts,
        request_log_path: requestLogPath,
      },
    };
    process.stdout.write(JSON.stringify(response));
  } catch (error) {
    if (uploadedFile && feedbackSession && !afterUploadArtifacts) {
      afterUploadArtifacts = await writeArtifacts(feedbackSession, artifactDir, "after_upload").catch(() => null);
    }
    throw error;
  } finally {
    fs.writeFileSync(requestLogPath, JSON.stringify(requestLog, null, 2), "utf8");
    if (feedbackSession) {
      feedbackSession.close();
    }
    if (feedbackTargetId) {
      await closeTarget(cdpBaseUrl, feedbackTargetId).catch(() => undefined);
    }
    if (openedCourseTargetId) {
      await closeTarget(cdpBaseUrl, openedCourseTargetId).catch(() => undefined);
    }
  }
}

main().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exit(1);
});
