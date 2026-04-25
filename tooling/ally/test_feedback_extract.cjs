#!/usr/bin/env node
// Purpose: test the Ally feedback accessibility-text extraction helpers used by tooling/ally/playwright_runner.cjs.

const test = require("node:test");
const assert = require("node:assert/strict");
const {
  extractFeedbackStateFromText,
  buildIssuesFromFeedbackState,
  readFeedbackState,
  shouldTreatFeedbackStateAsComplete,
} = require("./feedback_extract.cjs");

test("extractFeedbackStateFromText parses score issue and page-highlight metadata from AX text", () => {
  const snapshotText = [
    "Accessibility score for: EDPSY 101_250131.pptx",
    "Accessibility score: 67 percent",
    "This presentation contains text with insufficient contrast",
    "Page",
    "CURRENT_PAGE 2",
    "of",
    "36",
    "28",
    "Text fragments with insufficient contrast",
    "1 / 28",
    "Show all issues",
  ].join("\n");

  const state = extractFeedbackStateFromText(snapshotText);

  assert.equal(state.scorePercent, 67);
  assert.equal(state.issueSummary, "This presentation contains text with insufficient contrast");
  assert.equal(state.pageNumber, 2);
  assert.equal(state.pageCount, 36);
  assert.equal(state.highlightIndex, 1);
  assert.equal(state.highlightCount, 28);
});

test("buildIssuesFromFeedbackState carries feedback-pane location metadata into issue positions", () => {
  const state = extractFeedbackStateFromText([
    "Accessibility score for: Homework #3.docx",
    "Accessibility score: 68 percent",
    "This document still contains images without description",
    "Page",
    "CURRENT_PAGE 4",
    "of",
    "7",
    "3 / 5",
  ].join("\n"));

  const issues = buildIssuesFromFeedbackState(state);

  assert.equal(issues.length, 1);
  assert.equal(issues[0].rule, "AlternativeText");
  assert.deepEqual(issues[0].positions, [
    { kind: "page", page_number: 4, page_count: 7 },
    { kind: "highlight", highlight_index: 3, highlight_count: 5 },
  ]);
});

test("buildIssuesFromFeedbackState carries active highlight region geometry into issue positions", () => {
  const baseState = extractFeedbackStateFromText([
    "Accessibility score: 67 percent",
    "This presentation contains text with insufficient contrast",
    "Page CURRENT_PAGE 2 of 36",
    "1 / 22",
  ].join("\n"));
  const issues = buildIssuesFromFeedbackState({
    ...baseState,
    highlightRegion: {
      pageNumber: 2,
      highlightId: 1,
      coordinateSpace: "pdf_preview_page",
      unit: "px",
      top: 574,
      left: 1099,
      width: 92,
      height: 92,
      pageWidth: 1199.7,
      pageHeight: 675,
    },
  });

  assert.deepEqual(issues[0].positions, [
    { kind: "page", page_number: 2, page_count: 36 },
    { kind: "highlight", highlight_index: 1, highlight_count: 22 },
    {
      kind: "highlight_region",
      page_number: 2,
      highlight_id: 1,
      coordinate_space: "pdf_preview_page",
      unit: "px",
      top: 574,
      left: 1099,
      width: 92,
      height: 92,
      page_width: 1199.7,
      page_height: 675,
    },
  ]);
});

test("buildIssuesFromFeedbackState prefers structured remaining issues over merged summary text", () => {
  const issues = buildIssuesFromFeedbackState({
    scorePercent: 83,
    issueSummary:
      "This presentation contains tables that are missing headers Increase score up to 98% chevron_right This presentation contains text with insufficient contrast",
    pageNumber: 1,
    pageCount: 27,
    highlightIndex: null,
    highlightCount: null,
    highlightRegion: null,
    issues: [
      {
        rule: "TableHeaders",
        label: "This presentation contains tables that are missing headers",
        raw_text: "This presentation contains tables that are missing headers",
        highlights: [
          {
            page_number: 1,
            highlight_index: 1,
            highlight_count: 6,
            highlight_id: 1,
            coordinate_space: "pdf_preview_page",
            unit: "px",
            top: 445.723,
            left: 154.85,
            width: 870.355,
            height: 186.375,
            page_width: 1199.7,
            page_height: 675,
          },
        ],
      },
      {
        rule: "Contrast",
        label: "This presentation contains text with insufficient contrast",
        raw_text: "This presentation contains text with insufficient contrast",
      },
    ],
  });

  assert.deepEqual(issues, [
    {
      rule: "TableHeaders",
      label: "This presentation contains tables that are missing headers",
      severity: "Unknown",
      positions: [],
      highlights: [
        {
          page_number: 1,
          highlight_index: 1,
          highlight_count: 6,
          highlight_id: 1,
          coordinate_space: "pdf_preview_page",
          unit: "px",
          top: 445.723,
          left: 154.85,
          width: 870.355,
          height: 186.375,
          page_width: 1199.7,
          page_height: 675,
        },
      ],
      raw_text: "This presentation contains tables that are missing headers",
    },
    {
      rule: "Contrast",
      label: "This presentation contains text with insufficient contrast",
      severity: "Unknown",
      positions: [],
      highlights: [],
      raw_text: "This presentation contains text with insufficient contrast",
    },
  ]);
});

test("shouldTreatFeedbackStateAsComplete accepts same-score same-issue results after upload activity", () => {
  const preUploadState = extractFeedbackStateFromText([
    "Accessibility score: 67 percent",
    "This presentation contains text with insufficient contrast",
  ].join("\n"));
  const finalState = extractFeedbackStateFromText([
    "Accessibility score: 67 percent",
    "This presentation contains text with insufficient contrast",
    "Page",
    "CURRENT_PAGE 2",
    "of",
    "36",
    "1 / 28",
  ].join("\n"));

  assert.equal(
    shouldTreatFeedbackStateAsComplete({
      state: finalState,
      preUploadState,
      responseCountAfterUpload: 2,
    }),
    true
  );
});

test("shouldTreatFeedbackStateAsComplete accepts a remaining-issues list after upload activity", () => {
  const state = {
    scorePercent: 83,
    issueSummary: null,
    pageNumber: 1,
    pageCount: 27,
    highlightIndex: null,
    highlightCount: null,
    highlightRegion: null,
    isBusy: false,
    rawText: "Accessibility score: 83 percent",
    issues: [
      {
        rule: "TableHeaders",
        label: "This presentation contains tables that are missing headers",
        raw_text: "This presentation contains tables that are missing headers",
      },
      {
        rule: "Contrast",
        label: "This presentation contains text with insufficient contrast",
        raw_text: "This presentation contains text with insufficient contrast",
      },
    ],
  };

  assert.equal(
    shouldTreatFeedbackStateAsComplete({
      state,
      preUploadState: null,
      responseCountAfterUpload: 2,
    }),
    true
  );
});

test("shouldTreatFeedbackStateAsComplete rejects incomplete state when upload activity never happened", () => {
  const state = extractFeedbackStateFromText("Accessibility score: 67 percent");

  assert.equal(
    shouldTreatFeedbackStateAsComplete({
      state,
      preUploadState: null,
      responseCountAfterUpload: 0,
    }),
    false
  );
});

test("shouldTreatFeedbackStateAsComplete rejects the pre-upload prompt even when incidental network activity happened", () => {
  const preUploadState = extractFeedbackStateFromText([
    "无障碍访问分数: 67%",
    "此演示文稿包含没有描述的图像",
    "上传具有图像描述的版本",
    "拖动文件以上传",
    "浏览",
  ].join("\n"));
  const state = extractFeedbackStateFromText([
    "无障碍访问分数: 67%",
    "此演示文稿包含没有描述的图像",
    "上传具有图像描述的版本",
    "拖动文件以上传",
    "浏览",
  ].join("\n"));

  assert.equal(
    shouldTreatFeedbackStateAsComplete({
      state,
      preUploadState,
      responseCountAfterUpload: 1,
    }),
    false
  );
});

test("readFeedbackState falls back to DOM text when AX snapshot is unavailable", async () => {
  const frame = {
    ariaSnapshot: async () => "",
    locator(selector) {
      assert.equal(selector, "body");
      return {
        innerText: async () => [
          "Accessibility score: 68 percent",
          "This document still contains images without description",
          "Page CURRENT_PAGE 4 of 7",
          "3 / 5",
        ].join("\n"),
      };
    },
  };

  const state = await readFeedbackState(frame);

  assert.equal(state.source, "dom");
  assert.equal(state.scorePercent, 68);
  assert.equal(state.issueSummary, "This document still contains images without description");
  assert.equal(state.pageNumber, 4);
  assert.equal(state.highlightIndex, 3);
  assert.equal(state.highlightCount, 5);
});

test("extractFeedbackStateFromText understands localized Chinese score and page metadata", () => {
  const snapshotText = [
    "此项的无障碍访问分数:",
    "EDPSY 101_250131.pptx",
    "67%",
    "无障碍访问分数: 67%",
    "此演示文稿包含没有描述的图像",
    "页面",
    "CURRENT_PAGE 2",
    "/",
    "36",
    "1 / 22",
  ].join("\n");

  const state = extractFeedbackStateFromText(snapshotText);

  assert.equal(state.scorePercent, 67);
  assert.equal(state.issueSummary, "此演示文稿包含没有描述的图像");
  assert.equal(state.pageNumber, 2);
  assert.equal(state.pageCount, 36);
  assert.equal(state.highlightIndex, 1);
  assert.equal(state.highlightCount, 22);
});

test("extractFeedbackStateFromText ignores unrelated numeric ratios from slide content when parsing highlight progress", () => {
  const snapshotText = [
    "此项的无障碍访问分数:",
    "EDPSY 101_250131.pptx",
    "67%",
    "此演示文稿包含没有描述的图像",
    "页面 CURRENT_PAGE 1 / 36",
    "正在显示第 {{ page }} 页上的第 {{ highlight }} 个 (共 {{ total_highlights }} 个) 要点",
    "1 / 22",
    "Mean: 284/ 12 = 23.67",
  ].join("\n");

  const state = extractFeedbackStateFromText(snapshotText);

  assert.equal(state.pageNumber, 1);
  assert.equal(state.pageCount, 36);
  assert.equal(state.highlightIndex, 1);
  assert.equal(state.highlightCount, 22);
});
