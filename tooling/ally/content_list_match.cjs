#!/usr/bin/env node
// Purpose: provide stable Ally content-list matching helpers for tooling/ally/playwright_runner.cjs and its tests.

function normalizeName(name) {
  return String(name || "")
    .replace(/\[(\d+)\](?=\.[^.]+$)/g, "")
    .replace(/\s+\./g, ".")
    .replace(/\bstill\b/gi, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function extractExternalId(value) {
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
}

function candidateNames(request) {
  return [request?.target_name, request?.content_name].map(normalizeName).filter(Boolean);
}

function looksLikeNavigationItem(item) {
  const text = [item?.text, item?.title, item?.ariaLabel].map(String).join(" ").trim();
  return /^(next page|previous page|close|continue|clear)$/i.test(text);
}

function looksLikeFileName(text) {
  return /\.(pptx|docx|pdf|xlsx?)\b/i.test(String(text || ""));
}

function collectContentItems(items) {
  const normalizedItems = Array.isArray(items)
    ? items.map((item) => ({
        ...item,
        text: String(item?.text || ""),
        title: String(item?.title || ""),
        ariaLabel: String(item?.ariaLabel || ""),
        href: String(item?.href || ""),
        externalId:
          String(item?.externalId || "").trim() ||
          extractExternalId(item?.href || "") ||
          extractExternalId(item?.dataAllyInvoke || ""),
      }))
    : [];

  return normalizedItems.filter((item) => {
    if (looksLikeNavigationItem(item)) {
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
}

function pickContentItem(items, request) {
  const normalizedCandidates = candidateNames(request);
  const requestedExternalId = String(request?.external_id || "").trim();
  const normalizedItems = collectContentItems(items).map((item) => ({
    ...item,
    normalizedText: normalizeName(item?.text || ""),
  }));

  if (requestedExternalId) {
    const byExternalId = normalizedItems.find((item) => item.externalId === requestedExternalId);
    if (byExternalId) {
      return byExternalId;
    }
  }

  const byName = normalizedItems.find((item) =>
    normalizedCandidates.some((candidate) => item.normalizedText.includes(candidate))
  );
  if (byName) {
    return byName;
  }

  return null;
}

module.exports = {
  collectContentItems,
  normalizeName,
  pickContentItem,
};
