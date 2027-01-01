import { readFileSync } from "node:fs";

import * as d3 from "d3";
import { describe, expect, it } from "vitest";

import { createRankStrip } from "./rankStrip.js";

// The real export and the contract's control values, so the test fails if either moves.
const CANADA = "ai/canada_style";
const DATA = JSON.parse(readFileSync(`${CANADA}/output/rank_strips.json`, "utf8"));
const CONTROL = JSON.parse(readFileSync(`${CANADA}/contracts/control_values.json`, "utf8"));

function mount(config = {}, data = DATA) {
  document.body.innerHTML = '<div id="chart"></div>';
  return createRankStrip(d3.select("#chart"), data, { width: 640, ...config });
}

const texts = (container, selector) => container.selectAll(selector).nodes().map((node) => node.textContent);

describe("createRankStrip", () => {
  it("draws Canada's five control values and ranks", () => {
    const { container } = mount();
    const expected = [
      ["phase.out_of_possession.high_press", "Canada, 5th (7.25%)"],
      ["phase.out_of_possession.counter_press", "Canada, 6th (13%)"],
      ["phase.in_possession.attacking_transition", "Canada, 8th (18.5%)"],
      ["phase.in_possession.counter_attack", "Canada, 14th (1.75%)"],
      ["key.goals", "Canada, 34th (0.75)"],
    ];
    for (const [metricId, label] of expected) {
      const control = CONTROL.ranks.find((row) => row.metric_id === metricId);
      expect(label).toContain(`${control.rank}th (${control.value}`);
    }
    expect(texts(container, ".rank-strip-label")).toEqual(expected.map(([, label]) => label));
  });

  it("places one dot per team by value", () => {
    const { container } = mount();
    const row = DATA.rows[0];
    const strip = container.select(".rank-strip-row");
    expect(strip.selectAll(".rank-strip-dot").size()).toBe(47);
    expect(strip.selectAll(".rank-strip-team").size()).toBe(1);

    const byValue = d3.sort(strip.selectAll(".rank-strip-dot").nodes(), (node) => node.__data__.value);
    const positions = byValue.map((node) => Number(node.getAttribute("cx")));
    expect(positions).toEqual(d3.sort(positions));
    const ahead = positions.filter((x) => x > Number(strip.select(".rank-strip-team").attr("cx")));
    expect(ahead).toHaveLength(row.highlight.rank - 1);
  });

  it("makes Canada larger, not only a different color", () => {
    const { container } = mount();
    expect(Number(container.select(".rank-strip-team").attr("r")))
      .toBeGreaterThan(Number(container.select(".rank-strip-dot").attr("r")));
  });

  it("never mixes the two sets", () => {
    const { container, update } = mount({ teamSet: "women" });
    expect(container.selectAll(".rank-strip-row").size()).toBe(5);
    expect(container.select(".rank-strip-row").selectAll(".rank-strip-dot").size()).toBe(11);
    expect(container.select(".rank-strip-caption").text()).not.toContain("Qatar");
    update({ teamSet: "men" });
    expect(container.select(".rank-strip-row").selectAll(".rank-strip-dot").size()).toBe(47);
  });

  it("gives the match count and the excluded match in the caption", () => {
    const caption = mount().container.select(".rank-strip-caption").text();
    expect(caption).toContain("4 matches");
    expect(caption).toContain("Left out: Canada v Qatar, 2026 World Cup");
  });

  it("can show the rows for one principle", () => {
    const { container } = mount({ principle: "press" });
    expect(texts(container, ".rank-strip-row > div > span:first-child")).toEqual(["High press", "Counter-press"]);
  });

  it("describes each row for screen readers", () => {
    expect(mount().container.select("svg").attr("aria-label")).toBe(
      "High press, % of time without the ball. Canada averaged 7.25%, 5th of 48 teams. The median was 4.75%.",
    );
  });

  it("uses the team color it is given, and keeps labels inside a narrow chart", () => {
    const { container } = mount({ width: 340, theme: "dark", teamColor: "#123456" });
    expect(container.select(".rank-strip-team").attr("fill")).toBe("#123456");
    for (const node of container.selectAll(".rank-strip-label").nodes()) {
      const half = (node.textContent.length * 7.9) / 2;
      const x = Number(node.getAttribute("x"));
      expect(x - half).toBeGreaterThanOrEqual(0);
      expect(x + half).toBeLessThanOrEqual(340);
    }
  });

  it("rejects an unknown theme", () => {
    expect(() => mount({ theme: "green" })).toThrow(/unknown theme/);
  });
});
