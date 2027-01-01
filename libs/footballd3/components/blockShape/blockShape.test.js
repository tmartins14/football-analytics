import { readFileSync } from "node:fs";

import * as d3 from "d3";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createBlockShape } from "./blockShape.js";

// Kept here so that the chart is still tested if the export leaves block_shapes.json out.
const shape = (width, length, line) => ({ width_m: width, length_m: length, line_height_m: line });
const METADATA = {
  matches: 8,
  excluded: ["Canada v Qatar, 2026 World Cup"],
  reason: "Qatar had two players sent off, so the match is left out for both teams.",
};
const DATA = {
  sets: [
    {
      team_set: "men",
      tournament: "2026 World Cup",
      matches: 4,
      blocks: [
        { block: "high", canada: shape(39.25, 33, 48.75), opponents: shape(39.25, 35.75, 47.5) },
        { block: "mid", canada: shape(38.5, 26, 40.75), opponents: shape(39.5, 25.5, 35.75) },
        { block: "low", canada: shape(32.5, 22.75, 18.25), opponents: shape(34.25, 21, 17.25) },
      ],
    },
    {
      team_set: "women",
      tournament: "Paris 2024",
      matches: 4,
      blocks: [
        { block: "high", canada: shape(39.75, 35.5, 49.25), opponents: shape(35.75, 36.25, 49.25) },
        { block: "mid", canada: shape(37.75, 28.25, 40.25), opponents: shape(36, 27.75, 38.5) },
        { block: "low", canada: shape(33, 27, 15.75), opponents: shape(33, 28, 15.5) },
      ],
    },
  ],
  metadata: METADATA,
};

function mount(config = {}, data = DATA) {
  document.body.innerHTML = '<div id="chart"></div>';
  return createBlockShape(d3.select("#chart"), data, { width: 612, ...config });
}

// Reads a box back in metres. At 612 px wide, the pitch is 600 px long and 400 px high.
function boxInMetres(container, side) {
  const box = container.select(`.block-shape-${side}`);
  const number = (name) => Number(box.attr(name));
  return {
    line: ((number("x") - 6) / 600) * 105,
    length: (number("width") / 600) * 105,
    width: (number("height") / 400) * 68,
  };
}

const press = (container, name) =>
  container.selectAll("button").filter(function () { return this.textContent === name; }).node().click();

afterEach(() => vi.unstubAllGlobals());

describe("createBlockShape", () => {
  it("matches the exported file when there is one", () => {
    let exported;
    try {
      exported = JSON.parse(readFileSync("ai/canada_style/output/block_shapes.json", "utf8"));
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
      return;
    }
    expect(exported.sets).toEqual(DATA.sets);
  });

  it("draws width, length and line height to scale", () => {
    const { container } = mount();
    const canada = boxInMetres(container, "canada");
    expect(canada.line).toBeCloseTo(40.75);
    expect(canada.length).toBeCloseTo(26);
    expect(canada.width).toBeCloseTo(38.5);
    expect(boxInMetres(container, "opponents").line).toBeCloseTo(35.75);
  });

  it("puts the text beside the pitch from 880 px, and around it below that", () => {
    const wide = mount({ width: 1100 }).container;
    const text = wide.select(".block-shape-text");
    expect(text.selectAll("button").size()).toBe(3);
    expect(text.select(".block-shape-caption").empty()).toBe(false);
    expect(text.select("svg").empty()).toBe(true);
    expect(Number(wide.select("svg").attr("width"))).toBeLessThanOrEqual(1100 - 260);

    const { container, update } = mount({ width: 1100 });
    update({ width: 879 });
    expect(container.select(".block-shape-text").empty()).toBe(true);
    expect(container.style("display")).not.toBe("flex");
  });

  it("is titled as an average and states the pitch size", () => {
    const { container } = mount();
    expect(container.select(".block-shape-title").text()).toBe("Average block: mid block");
    expect(container.select(".block-shape-caption").text()).toContain("105 × 68 m, which is assumed");
    expect(container.select(".block-shape-caption").text()).toContain("Left out: Canada v Qatar");
  });

  it("outlines the opponents, so color is not the only difference", () => {
    const { container } = mount();
    expect(container.select(".block-shape-opponents").attr("fill")).toBe("none");
    expect(container.select(".block-shape-opponents").attr("stroke-dasharray")).toBeTruthy();
  });

  it("switches block at once when the reader prefers reduced motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    const onBlockChange = vi.fn();
    const { container } = mount({ onBlockChange });
    press(container, "Low block");
    expect(onBlockChange).toHaveBeenCalledWith("low");
    expect(boxInMetres(container, "canada").line).toBeCloseTo(18.25);
    expect(container.select('button[aria-pressed="true"]').text()).toBe("Low block");
    expect(container.select("svg").attr("aria-label")).toContain("Canada: 22.8 m long, 32.5 m wide, back line 18.3 m");
  });

  it("moves the boxes to the new block otherwise", async () => {
    const { container } = mount();
    press(container, "High block");
    expect(boxInMetres(container, "canada").line).toBeCloseTo(40.75);
    await vi.waitFor(() => expect(boxInMetres(container, "canada").line).toBeCloseTo(48.75), 2000);
  });

  it("switches team set, and draws nothing for a set it does not have", () => {
    const { container, update } = mount({ teamSet: "women" });
    expect(boxInMetres(container, "canada").length).toBeCloseTo(28.25);
    expect(container.select(".block-shape-caption").text()).not.toContain("Qatar");
    update({ data: { ...DATA, sets: DATA.sets.slice(0, 1) } });
    expect(container.select("svg").empty()).toBe(true);
    update({ teamSet: "men" });
    expect(boxInMetres(container, "canada").length).toBeCloseTo(26);
  });
});
