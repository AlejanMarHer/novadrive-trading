import { test } from "node:test";
import assert from "node:assert/strict";
import { formatCOP, formatPct, parseMoney, parsePct, formatDate, localToday } from "./format.ts";

test("formatCOP", () => {
  assert.equal(formatCOP(2400000), "$2.400.000");
  assert.equal(formatCOP(-300000), "-$300.000");
  assert.equal(formatCOP(0), "$0");
  assert.equal(formatCOP(null), "—");
});

test("formatPct", () => {
  assert.equal(formatPct(0.3), "30,0 %");
  assert.equal(formatPct(0.10556, 2), "10,56 %");
});

test("parseMoney y parsePct", () => {
  assert.equal(parseMoney("$ 2.400.000"), 2400000);
  assert.equal(parseMoney("1500000,50"), 1500000.5);
  assert.equal(parseMoney(""), null);
  assert.equal(parseMoney("abc"), null);
  assert.equal(parsePct("28,5"), 0.285);
});

test("formatDate", () => {
  assert.equal(formatDate("2026-12-15"), "15/12/2026");
});

test("localToday usa la fecha del dispositivo", () => {
  assert.equal(localToday(new Date(2026, 0, 5, 23, 30)), "2026-01-05");
});
