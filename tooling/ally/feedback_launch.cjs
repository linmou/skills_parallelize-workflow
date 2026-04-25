#!/usr/bin/env node
// Purpose: derive the Ally instructor-feedback launch URL from captured window.open calls or content-row metadata.

function pickAttr(attrs, names) {
  for (const name of names) {
    const value = attrs?.[name];
    if (value !== undefined && value !== null && String(value).trim()) {
      return String(value).trim();
    }
  }
  return null;
}

function parseCourseContext(fromPageUrl) {
  const url = new URL(fromPageUrl);
  const match = url.pathname.match(/\/ir\/clients\/([^/]+)\/courses\/([^/]+)\//);
  if (!match) {
    throw new Error(`Could not parse Ally client/course ids from '${fromPageUrl}'.`);
  }
  return {
    origin: url.origin,
    clientId: match[1],
    courseId: match[2],
  };
}

function extractLaunchUrlFromCapture(capture) {
  const urls = Array.isArray(capture?.urls) ? capture.urls : [];
  for (const entry of urls) {
    const parts = String(entry)
      .split(" | ")
      .map((value) => value.trim())
      .filter(Boolean);
    const launchUrl = parts.find((value) => /^https?:\/\//i.test(value));
    if (launchUrl) {
      return launchUrl;
    }
  }
  return null;
}

function buildFeedbackLaunchUrlFromContentItem({
  fromPageUrl,
  attrs,
  locale,
  platformName,
  platformUi,
}) {
  const { origin, clientId, courseId } = parseCourseContext(fromPageUrl);
  const uploadType = pickAttr(attrs, ["data-ally-invoke-prop-upload-type"]) || "File";
  const externalId = pickAttr(attrs, [
    "data-ally-file-eid",
    "data-ally-content-id",
    "data-ally-content-ref",
  ]);
  const issue = pickAttr(attrs, ["data-ally-invoke-prop-issue"]);
  const windowTitle = pickAttr(attrs, ["data-ally-invoke-prop-window-title"]);
  if (!externalId) {
    throw new Error("Could not derive the Ally external file id from the content row.");
  }

  const launchUrl = new URL("/launchinstructorfeedback/", origin);
  launchUrl.searchParams.set("fromPageUrl", fromPageUrl);
  launchUrl.searchParams.set("clientId", clientId);
  launchUrl.searchParams.set("courseId", courseId);
  launchUrl.searchParams.set("uploadType", uploadType);
  launchUrl.searchParams.set("externalId", externalId);
  if (issue) {
    launchUrl.searchParams.set("issue", issue);
  }
  launchUrl.searchParams.set("locale", locale || "en");
  launchUrl.searchParams.set("platformName", platformName || "canvas");
  launchUrl.searchParams.set("platformUi", platformUi || "unknown");
  if (windowTitle) {
    launchUrl.searchParams.set("windowTitle", windowTitle);
  }
  return launchUrl.toString();
}

module.exports = {
  buildFeedbackLaunchUrlFromContentItem,
  extractLaunchUrlFromCapture,
};
