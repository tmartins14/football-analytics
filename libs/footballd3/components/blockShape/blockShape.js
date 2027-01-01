/**
 * blockShape.js — how compact a team is without the ball, and how high it defends.
 *
 * Draws two boxes on a pitch: Canada's, filled, and its opponents', outlined. On the
 * pitch, a box's height is the team's width, its length is the team's length, and its
 * left edge is the defensive line. Both teams attack from left to right.
 *
 * The data is an average over several matches, in metres. It is drawn on a pitch of
 * 105 × 68 m and is not a snapshot of any moment.
 *
 * The text sits around the pitch, or to its left when the chart is wide.
 */

import * as d3 from "d3";

import { createPitch } from "../pitch/pitch.js";

const THEMES = {
  light: { surface: "#FFFDF8", text: "#171717", muted: "#525252", control: "#1E3A5F", pitch: "#8797AA", team: "#C8102E" },
  dark:  { surface: "#211D18", text: "#F5F0E6", muted: "#A39E95", control: "#5B8AC0", pitch: "#55677D", team: "#F05A50" },
};
const BODY_FONT = "Geist, system-ui, sans-serif";

const PITCH_LENGTH_M = 105;
const PITCH_WIDTH_M = 68;
const PITCH_PADDING = 6;
const MAX_PX_PER_YARD = 7;
// From this chart width, the text sits beside the pitch.
const WIDE_WIDTH = 880;
const COLUMN_GAP = 28;
const MIN_TEXT_WIDTH = 260;
const TRANSITION_MS = 300;
const BLOCK_LABELS = { high: "High block", mid: "Mid block", low: "Low block" };

/**
 * Whether the reader asked their system for less motion.
 *
 * @returns {boolean} True if movement should be skipped.
 */
function prefersReducedMotion() {
  return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/**
 * Write a distance with at most one decimal.
 *
 * @param {number} metres - Distance in metres.
 * @returns {string} Such as "40.8 m".
 */
function formatMetres(metres) {
  return `${Math.round(metres * 10) / 10} m`;
}

/**
 * Describe one team's shape in words.
 *
 * @param {Object} shape - `{ width_m, length_m, line_height_m }`.
 * @returns {string} Length, width and line height.
 */
function describeShape(shape) {
  return `${formatMetres(shape.length_m)} long, ${formatMetres(shape.width_m)} wide, `
    + `back line ${formatMetres(shape.line_height_m)} from its own goal`;
}

/**
 * Turn a shape in metres into a box on the drawn pitch.
 *
 * @param {Object} shape - `{ width_m, length_m, line_height_m }`.
 * @param {Function} px - px() of the pitch, which takes 120 × 80 coordinates.
 * @returns {{ x: number, y: number, width: number, height: number }} Box in pixels.
 */
function toBox(shape, px) {
  const point = (xMetres, yMetres) => px((xMetres / PITCH_LENGTH_M) * 120, (yMetres / PITCH_WIDTH_M) * 80);
  const top = (PITCH_WIDTH_M - shape.width_m) / 2;
  const [x, y] = point(shape.line_height_m, top);
  const [right, bottom] = point(shape.line_height_m + shape.length_m, top + shape.width_m);
  return { x, y, width: right - x, height: bottom - y };
}

/**
 * Draw the average shape of Canada and its opponents in one block.
 *
 * @param {d3.Selection} selection - HTML element to draw into.
 * @param {Object} data - Content of block_shapes.json: `{ sets, metadata }`.
 * @param {Object} [config={}] - Rendering options.
 * @param {string} [config.teamSet="men"] - "men" or "women".
 * @param {string} [config.block="mid"] - Block shown first: "high", "mid" or "low".
 * @param {string} [config.theme="light"] - "light" or "dark".
 * @param {string} [config.teamColor] - Canada's color, from the site's kit system. The
 *   default is the mockup's red, lightened for the dark theme.
 * @param {number} [config.width] - Width in pixels. Defaults to the container's width.
 * @param {Function|null} [config.onBlockChange=null] - onBlockChange(block), called when
 *   the reader picks a block.
 * @returns {{ container: d3.Selection, update: Function }}
 *   container — the chart's outer element.
 *   update({ data?, teamSet?, block?, theme?, teamColor?, width?, onBlockChange? }) —
 *     applies the options given and keeps the rest. Changing only the block moves the
 *     boxes, unless the reader prefers reduced motion.
 */
export function createBlockShape(selection, data, config = {}) {
  let currentData = data;
  let options = { teamSet: "men", block: "mid", theme: "light", onBlockChange: null, ...config };
  const container = selection.append("div").attr("class", "block-shape");
  let parts = null;

  function currentSet() {
    return currentData.sets.find((set) => set.team_set === options.teamSet);
  }

  function addLegendRow(list, theme, teamClass, name) {
    const isCanada = teamClass === "canada";
    const row = list.append("li")
      .style("display", "flex")
      .style("gap", "10px")
      .style("align-items", "baseline");
    row.append("span")
      .attr("aria-hidden", "true")
      .style("flex", "none")
      .style("width", "18px")
      .style("height", "12px")
      .style("box-sizing", "border-box")
      .style("border", isCanada ? `2px solid ${theme.team}` : `2px dashed ${theme.text}`)
      .style("background", isCanada ? d3.color(theme.team).copy({ opacity: 0.2 }).formatRgb() : "none");
    const text = row.append("span");
    text.append("strong").style("font-weight", 600).text(`${name}: `);
    return text.append("span").attr("class", `block-shape-${teamClass}-text`);
  }

  function build(set) {
    const base = THEMES[options.theme];
    if (!base) throw new Error(`createBlockShape: unknown theme "${options.theme}". Use "light" or "dark".`);
    const theme = { ...base, team: options.teamColor ?? base.team };
    const width = options.width ?? (selection.node().clientWidth || 640);

    container
      .style("max-width", `${width}px`)
      .style("background", theme.surface)
      .style("color", theme.text)
      .style("font-family", BODY_FONT)
      .style("font-size", "14px")
      .style("line-height", 1.5);

    const wide = width >= WIDE_WIDTH;
    container
      .style("display", wide ? "flex" : null)
      .style("gap", wide ? `${COLUMN_GAP}px` : null)
      .style("align-items", wide ? "flex-start" : null);
    const text = wide
      ? container.append("div").attr("class", "block-shape-text").style("flex", "1 1 0").style("min-width", 0)
      : container;
    text.append("div").attr("class", "block-shape-title").style("font-weight", 600).style("font-size", "16px");

    const buttons = text.append("div")
      .attr("role", "group")
      .attr("aria-label", "Choose a block")
      .style("display", "flex")
      .style("flex-wrap", "wrap")
      .style("gap", "8px")
      .style("margin", "10px 0 12px")
      .selectAll("button")
      .data(set.blocks.map((block) => block.block))
      .join("button")
      .attr("type", "button")
      .style("min-height", "44px")
      .style("padding", "0 14px")
      .style("border-radius", "6px")
      .style("border", `1px solid ${theme.control}`)
      .style("font", "inherit")
      .style("cursor", "pointer")
      .text((block) => BLOCK_LABELS[block])
      .on("click", (event, block) => {
        update({ block });
        options.onBlockChange?.(block);
      });

    const svg = container.append("svg");
    const pitchWidth = wide ? width - COLUMN_GAP - MIN_TEXT_WIDTH : width;
    const pitch = createPitch(svg, {
      pxPerYard: Math.min((pitchWidth - PITCH_PADDING * 2) / 120, MAX_PX_PER_YARD),
      padding: PITCH_PADDING,
      showGoals: false,
      theme: { background: theme.surface, lines: theme.pitch, lineWeight: 1 },
    });
    svg.attr("role", "img").style("display", "block").style("max-width", "100%").style("height", "auto");
    const canada = pitch.g.append("rect")
      .attr("class", "block-shape-canada")
      .attr("rx", 4)
      .attr("fill", theme.team)
      .attr("fill-opacity", 0.2)
      .attr("stroke", theme.team)
      .attr("stroke-width", 2.5);
    const opponents = pitch.g.append("rect")
      .attr("class", "block-shape-opponents")
      .attr("rx", 4)
      .attr("fill", "none")
      .attr("stroke", theme.text)
      .attr("stroke-width", 2)
      .attr("stroke-dasharray", "6 4");

    const list = text.append("ul")
      .style("list-style", "none")
      .style("margin", "10px 0 0")
      .style("padding", 0);
    const canadaText = addLegendRow(list, theme, "canada", "Canada");
    const opponentsText = addLegendRow(list, theme, "opponents", "Their opponents");
    text.append("p")
      .attr("class", "block-shape-caption")
      .style("margin", "8px 0 0")
      .style("font-size", "13px")
      .style("color", theme.muted);
    parts = { theme, px: pitch.px, svg, buttons, boxes: { canada, opponents }, canadaText, opponentsText };
  }

  function show(set, animate) {
    const block = set.blocks.find((item) => item.block === options.block);
    const { theme, px, svg, buttons, boxes, canadaText, opponentsText } = parts;

    buttons
      .attr("aria-pressed", (name) => String(name === options.block))
      .style("background", (name) => (name === options.block ? theme.control : "transparent"))
      .style("color", (name) => (name === options.block ? theme.surface : theme.text));

    for (const side of ["canada", "opponents"]) {
      d3.interrupt(boxes[side].node());
      const target = animate ? boxes[side].transition(d3.transition().duration(TRANSITION_MS)) : boxes[side];
      for (const [name, value] of Object.entries(toBox(block[side], px))) target.attr(name, value);
    }

    const title = `Average block: ${BLOCK_LABELS[block.block].toLowerCase()}`;
    container.select(".block-shape-title").text(title);
    canadaText.text(describeShape(block.canada));
    opponentsText.text(describeShape(block.opponents));
    svg.attr(
      "aria-label",
      `${title}, ${set.tournament}. Canada: ${describeShape(block.canada)}. `
        + `Their opponents: ${describeShape(block.opponents)}.`,
    );

    const { excluded, reason } = currentData.metadata;
    const leftOut = excluded.filter((match) => match.endsWith(set.tournament));
    container.select(".block-shape-caption").text([
      `${set.tournament}, average over ${set.matches} matches. Both shapes attack left to right.`,
      `Drawn on a pitch of ${PITCH_LENGTH_M} × ${PITCH_WIDTH_M} m, which is assumed.`,
      ...(leftOut.length ? [`Left out: ${leftOut.join("; ")}. ${reason}`] : []),
    ].join(" "));
  }

  /**
   * Change the data or options.
   *
   * @param {Object} [next={}] - `data`, or any option of createBlockShape.
   */
  function update(next = {}) {
    const { data: nextData, ...nextOptions } = next;
    if (nextData !== undefined) currentData = nextData;
    options = { ...options, ...nextOptions };

    const set = currentSet();
    const onlyBlock = parts !== null && Object.keys(next).every((key) => key === "block");
    if (!onlyBlock || !set) {
      container.selectAll("*").remove();
      parts = null;
    }
    if (!set) return;
    if (!parts) build(set);
    show(set, onlyBlock && !prefersReducedMotion());
  }

  update();
  return { container, update };
}
