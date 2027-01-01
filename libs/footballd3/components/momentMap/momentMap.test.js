import { readFileSync } from "node:fs";

import * as d3 from "d3";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createMomentMap } from "./momentMap.js";

const DAVIES = JSON.parse(readFileSync("libs/footballd3/sample_data/canada_goal_3857281_davies.json", "utf8"));

function mount(config = {}, goal = DAVIES) {
  document.body.innerHTML = '<div id="chart"></div>';
  return createMomentMap(d3.select("#chart"), goal, { width: 900, ...config });
}

const viewBox = (container) => container.select(".moment-map-pitch").attr("viewBox").split(" ").map(Number);
const button = (container, name) =>
  container.selectAll("button").filter(function () { return this.textContent === name; });

// The Davies goal, with changes that other goals have.
const change = (changes) => ({ ...structuredClone(DAVIES), ...changes });
const CLOSE_CALL = change({
  key_moment: { ...DAVIES.key_moment, close_call: true, runner_up_order: 10 },
});
const SHOT_FRAME = change({ evidence: "events", off_ball: { ...DAVIES.off_ball, source: "shot_frame", note: "At the shot, not at the key moment." } });
const NO_POSITIONS = change({
  evidence: "events",
  off_ball: { ...DAVIES.off_ball, source: "not_available", visible_players: null, players: [], note: "" },
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createMomentMap, the move", () => {
  it("numbers every action and makes the key moment heavier and labelled", () => {
    const { container } = mount();
    expect(container.selectAll(".moment-map-action").size()).toBe(12);
    expect(container.selectAll(".moment-map-badge text").nodes().map((node) => Number(node.textContent)))
      .toEqual(d3.range(1, 13));
    const key = container.select(".moment-map-key");
    expect(key.attr("data-order")).toBe("11");
    const other = container.select('.moment-map-action[data-order="9"] line');
    expect(Number(key.select("line").attr("stroke-width"))).toBeGreaterThan(Number(other.attr("stroke-width")));
    expect(container.selectAll(".moment-map-label").nodes().map((node) => node.textContent)).toEqual(["Key moment"]);
  });

  it("draws a ring for a carry of zero length, and no broken numbers", () => {
    const { container } = mount();
    expect(container.select('.moment-map-action[data-order="6"] circle').empty()).toBe(false);
    expect(container.node().innerHTML).not.toMatch(/NaN|undefined/);
  });

  it("shows the full pitch when the move starts in Canada's half, and half otherwise", () => {
    const [fullX, , fullWidth, fullHeight] = viewBox(mount().container);
    const actions = DAVIES.actions.slice(7);
    const [halfX, , halfWidth, halfHeight] = viewBox(mount({}, change({ actions })).container);
    // The two are drawn at different scales, so compare their shapes.
    expect(fullX).toBe(0);
    expect(fullWidth).toBeGreaterThan(fullHeight);
    expect(halfX).toBeGreaterThan(0);
    expect(halfWidth).toBeLessThan(halfHeight);
  });

  it("marks a close call more lightly and says so", () => {
    const { container } = mount({}, CLOSE_CALL);
    const runnerUp = container.select(".moment-map-runner-up");
    expect(runnerUp.attr("data-order")).toBe("10");
    expect(Number(runnerUp.attr("opacity"))).toBeLessThan(1);
    expect(container.select(".moment-map-close-call").text()).toContain("Close call with step 10");
    expect(mount().container.select(".moment-map-close-call").empty()).toBe(true);
  });

  it("marks the opponents' steps with a square and their name", () => {
    const actions = DAVIES.actions.map((action) => (action.order === 9 ? { ...action, by_canada: false } : action));
    const { container } = mount({}, change({ actions }));
    expect(container.selectAll(".moment-map-badge rect").nodes().filter((node) => node.getAttribute("rx") === "2")).toHaveLength(1);
    expect(container.select(".moment-map-steps").text()).toContain("Larin passes (Croatia)");
  });

  it("gives the tournament, evidence, reason, start, possession and source", () => {
    const { container } = mount();
    expect(container.select(".moment-map-title").text()).toBe("Alphonso Davies v Croatia, World Cup 2022");
    expect(container.select(".moment-map-evidence").text()).toBe("Event data with player positions");
    expect(container.select(".moment-map-why").text()).toBe(DAVIES.key_moment.why);
    expect(container.select(".moment-map-start").text()).toContain("in open play");
    expect(container.select(".moment-map-start").text()).toContain("45.4 seconds");
    expect(container.select(".moment-map-source a").attr("href")).toBe(DAVIES.source_url);
  });

  it("describes the goal for screen readers", () => {
    expect(mount().container.select(".moment-map-pitch").attr("aria-label")).toBe(
      "Alphonso Davies v Croatia, World Cup 2022. 12 numbered actions. Key moment: step 11, Buchanan crosses.",
    );
  });
});

describe("createMomentMap, the key moment", () => {
  it("draws exactly the players in the data, with opponents outlined", () => {
    const { container } = mount({ view: "moment" });
    const players = container.selectAll(".ff-player, .ff-actor, .ff-keeper");
    expect(players.size()).toBe(15);
    expect(container.selectAll(".ff-player[stroke]").size()).toBe(8);
    expect(players.nodes().every((node) => node.style.opacity === "1")).toBe(true);
    expect(container.select(".moment-map-pitch").attr("aria-label")).toContain("7 Canada and 8 Croatia players");
  });

  it("switches from the button and reports it", () => {
    const onViewChange = vi.fn();
    const { container } = mount({ onViewChange });
    button(container, "The key moment").node().click();
    expect(onViewChange).toHaveBeenCalledWith("moment");
    expect(container.select('button[aria-pressed="true"]').text()).toBe("The key moment");
  });

  it("names the view after the shot when positions are from the shot", () => {
    const { container } = mount({ view: "moment" }, SHOT_FRAME);
    expect(button(container, "The key moment").empty()).toBe(true);
    expect(container.select('button[aria-pressed="true"]').text()).toBe("Players at the shot");
    expect(container.select(".moment-map-action").attr("data-order")).toBe("12");
    expect(container.select(".moment-map-note").text()).toContain("not at the key moment");
    expect(container.select(".moment-map-evidence").text()).toBe("Event data");
  });

  it("says so, and draws nobody, when there is no off-ball data", () => {
    const { container } = mount({ view: "moment" }, NO_POSITIONS);
    expect(container.selectAll(".ff-player, .ff-actor, .ff-keeper, .ff-ball").size()).toBe(0);
    expect(container.select(".moment-map-note").text()).toBe("No player positions in the data for this goal.");
  });
});

describe("createMomentMap, wide charts", () => {
  const isBeside = (container) => !container.select(".moment-map-row").empty();

  it("puts the text beside the pitch, and the steps in both views", () => {
    for (const view of ["move", "moment"]) {
      const { container } = mount({ view, width: 1100 });
      const text = container.select(".moment-map-text");
      expect(text.select(".moment-map-why").empty()).toBe(false);
      expect(text.selectAll(".moment-map-steps li").size()).toBe(12);
      expect(container.select(".moment-map-figure .moment-map-pitch").empty()).toBe(false);
      expect(viewBox(container)[2]).toBeLessThanOrEqual(1100 - 260);
    }
  });

  it("switches at 880 px for a full pitch and 640 px for a half pitch", () => {
    expect(isBeside(mount({ width: 880 }).container)).toBe(true);
    expect(isBeside(mount({ width: 879 }).container)).toBe(false);
    expect(isBeside(mount({ view: "moment", width: 640 }).container)).toBe(true);
    const narrow = mount({ view: "moment", width: 639 }).container;
    expect(isBeside(narrow)).toBe(false);
    expect(narrow.select(".moment-map-steps").empty()).toBe(true);
  });
});

describe("createMomentMap, label positions", () => {
  // The space from a label's letters to the nearest line around the pitch. jsdom has no
  // layout, so the label's width comes from the caller.
  function gapToPitchEdge(container, label, labelWidth) {
    const outline = container.selectAll(".moment-map-pitch .pitch > rect").nodes()[1];
    const [left, top, width, height] = ["x", "y", "width", "height"].map((name) => Number(outline.getAttribute(name)));
    const [x, baseline] = ["x", "y"].map((name) => Number(label.getAttribute(name)));
    return Math.min(
      x - labelWidth / 2 - left,
      left + width - (x + labelWidth / 2),
      baseline - 13 - top,
      top + height - (baseline + 5),
    );
  }

  afterEach(() => {
    delete window.SVGElement.prototype.getComputedTextLength;
  });

  // Each case draws 19 charts. One test for all of them took over 5 seconds on CI.
  // 84 px is "Key moment" in the fallback font on macOS. 102 px is a wider font, Verdana.
  const LABEL_CASES = d3.cross([84, 102], DAVIES.actions.map((action) => action.order));
  it.each(LABEL_CASES)("keeps both labels inside the pitch's lines when they measure %i px, step %i", (labelWidth, order) => {
    window.SVGElement.prototype.getComputedTextLength = () => labelWidth;
    const goal = change({
      key_moment: { ...DAVIES.key_moment, action_order: order, close_call: true, runner_up_order: (order % 12) + 1 },
    });
    for (const width of d3.range(276, 1181, 50)) {
      const { container } = mount({ width }, goal);
      const labels = container.selectAll(".moment-map-label").nodes();
      expect(labels).toHaveLength(2);
      for (const label of labels) {
        expect(gapToPitchEdge(container, label, labelWidth), `step ${order} at ${width} px`).toBeGreaterThanOrEqual(4.99);
      }
    }
  });

  // Every 8 px from 276 to 1,180.
  it.each(d3.range(276, 1181, 152))("keeps the label inside the lines when it cannot be measured, from %i px", (from) => {
    for (const width of d3.range(from, from + 152, 8)) {
      const { container } = mount({ width });
      const label = container.select(".moment-map-label").node();
      expect(gapToPitchEdge(container, label, 84), `${width} px`).toBeGreaterThanOrEqual(4.99);
    }
  });
});

describe("createMomentMap, playback", () => {
  it("plays and pauses the move", () => {
    const { container } = mount();
    const play = container.select(".moment-map-play").node();
    play.click();
    expect(container.select(".ga").empty()).toBe(false);
    expect(play.textContent).toBe("Pause");
    play.click();
    expect(play.textContent).toBe("Play the move");
  });

  it("removes the playback when the view changes", () => {
    const { container, play, update } = mount();
    play();
    update({ view: "moment" });
    expect(container.select(".ga").empty()).toBe(true);
    expect(container.select(".moment-map-play").empty()).toBe(true);
  });

  it("offers no playback when the reader prefers reduced motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    const { container, play } = mount();
    expect(container.select(".moment-map-play").empty()).toBe(true);
    play();
    expect(container.select(".ga").empty()).toBe(true);
  });
});
