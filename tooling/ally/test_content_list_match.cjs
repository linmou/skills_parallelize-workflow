#!/usr/bin/env node
// Purpose: test tooling/ally/content_list_match.cjs for stable Ally content-list matching by external_id and safe filename normalization.

const test = require("node:test");
const assert = require("node:assert/strict");
const {
  collectContentItems,
  normalizeName,
  pickContentItem,
} = require("./content_list_match.cjs");

test("normalizeName removes bracketed numeric suffixes without leaving a punctuation gap", () => {
  assert.equal(normalizeName("Worksheet3 [176013560].docx"), "worksheet3.docx");
  assert.equal(normalizeName("EDPSY 101_250131 [173710857].pptx"), "edpsy 101_250131.pptx");
});

test("pickContentItem prefers external_id over brittle visible text matching", () => {
  const matched = pickContentItem(
    [
      {
        text: "Wrong visible title opens in new window",
        externalId: "173710857",
        href: "https://prod.ally.ac/launchinstructorfeedback/?externalId=173710857",
      },
      {
        text: "EDPSY 101_250131.pptx opens in new window",
        externalId: "999999",
        href: "https://prod.ally.ac/launchinstructorfeedback/?externalId=999999",
      },
    ],
    {
      target_name: "EDPSY 101_250131.pptx",
      content_name: "EDPSY 101_250131.pptx",
      external_id: "173710857",
    }
  );

  assert.equal(matched.externalId, "173710857");
});

test("pickContentItem matches a saved filename against a bracket-suffixed visible Ally name", () => {
  const matched = pickContentItem(
    [
      {
        text: "Worksheet3 [176013560].docx opens in new window",
        externalId: "176013560",
      },
    ],
    {
      target_name: "Worksheet3.docx",
      content_name: "Worksheet3.docx",
      external_id: "176013560",
    }
  );

  assert.equal(matched.externalId, "176013560");
  assert.match(matched.text, /Worksheet3 \[176013560\]\.docx/);
});

test("collectContentItems keeps content rows that expose external ids without opens-in-new-window text", () => {
  const items = collectContentItems([
    {
      text: "Next page",
      title: "Next page",
      ariaLabel: "Next page",
      href: "",
      externalId: "",
    },
    {
      text: "EDPSY 101_250224.pptx",
      title: "",
      ariaLabel: "",
      href: "",
      externalId: "191389501",
    },
    {
      text: "Homework 2.docx opens in new window",
      title: "",
      ariaLabel: "",
      href: "https://prod.ally.ac/launchinstructorfeedback/?externalId=191387350",
      externalId: "",
    },
  ]);

  assert.equal(items.length, 2);
  assert.equal(items[0].externalId, "191389501");
  assert.match(items[1].text, /Homework 2\.docx/);
});
