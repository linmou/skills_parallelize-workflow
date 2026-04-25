#!/usr/bin/env node
// Purpose: test tooling/ally/feedback_launch.cjs for deriving a deterministic instructor-feedback launch URL from Ally content-row metadata.

const test = require("node:test");
const assert = require("node:assert/strict");
const {
  buildFeedbackLaunchUrlFromContentItem,
  extractLaunchUrlFromCapture,
} = require("./feedback_launch.cjs");

test("extractLaunchUrlFromCapture returns the first HTTP URL from a captured window.open call", () => {
  const launchUrl = extractLaunchUrlFromCapture({
    urls: [
      "about:blank | _blank",
      "https://prod.ally.ac/launchinstructorfeedback/?clientId=12767&courseId=2366592&externalId=173710857 | _blank | noopener",
    ],
  });

  assert.equal(
    launchUrl,
    "https://prod.ally.ac/launchinstructorfeedback/?clientId=12767&courseId=2366592&externalId=173710857"
  );
});

test("buildFeedbackLaunchUrlFromContentItem reconstructs the live instructor-feedback URL from content row attributes", () => {
  const launchUrl = buildFeedbackLaunchUrlFromContentItem({
    fromPageUrl:
      "https://prod.ally.ac/ir/clients/12767/courses/2366592/content?ruleName=Contrast&launcher=ruleName-Contrast&launchPresentationBaseUrl=https%3A%2F%2Fpsu.instructure.com",
    attrs: {
      "data-ally-content-ref": "173710857",
      "data-ally-invoke-prop-issue": "Contrast",
      "data-ally-invoke-prop-target": "window",
      "data-ally-invoke-prop-window-title":
        "EDPSY 101, Section 003: Statistical Data (22511--UP---P-EDPSY---101-------003-) - EDPSY 101_250131.pptx",
      "data-ally-invoke": "instructorfeedback",
      "data-ally-content-id": "173710857",
      "data-ally-file-eid": "173710857",
    },
    locale: "en",
    platformName: "canvas",
    platformUi: "unknown",
  });

  assert.equal(
    launchUrl,
    "https://prod.ally.ac/launchinstructorfeedback/?fromPageUrl=https%3A%2F%2Fprod.ally.ac%2Fir%2Fclients%2F12767%2Fcourses%2F2366592%2Fcontent%3FruleName%3DContrast%26launcher%3DruleName-Contrast%26launchPresentationBaseUrl%3Dhttps%253A%252F%252Fpsu.instructure.com&clientId=12767&courseId=2366592&uploadType=File&externalId=173710857&issue=Contrast&locale=en&platformName=canvas&platformUi=unknown&windowTitle=EDPSY+101%2C+Section+003%3A+Statistical+Data+%2822511--UP---P-EDPSY---101-------003-%29+-+EDPSY+101_250131.pptx"
  );
});

test("buildFeedbackLaunchUrlFromContentItem falls back to content-ref when file-eid is absent", () => {
  const launchUrl = buildFeedbackLaunchUrlFromContentItem({
    fromPageUrl: "https://prod.ally.ac/ir/clients/12767/courses/2366592/content",
    attrs: {
      "data-ally-content-ref": "999",
      "data-ally-invoke-prop-issue": "AlternativeText",
      "data-ally-invoke-prop-window-title": "Homework #3.docx",
    },
    locale: "zh-CN",
    platformName: "canvas",
    platformUi: "unknown",
  });

  assert.match(launchUrl, /externalId=999/);
  assert.match(launchUrl, /issue=AlternativeText/);
  assert.match(launchUrl, /locale=zh-CN/);
});

test("buildFeedbackLaunchUrlFromContentItem does not require an issue name", () => {
  const launchUrl = buildFeedbackLaunchUrlFromContentItem({
    fromPageUrl: "https://prod.ally.ac/ir/clients/12767/courses/2366592/content",
    attrs: {
      "data-ally-content-ref": "173710857",
      "data-ally-invoke-prop-window-title": "EDPSY 101_250131.pptx",
    },
    locale: "zh-CN",
    platformName: "canvas",
    platformUi: "unknown",
  });

  assert.match(launchUrl, /externalId=173710857/);
  assert.doesNotMatch(launchUrl, /[?&]issue=/);
});
