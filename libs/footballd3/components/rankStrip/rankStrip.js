/**
 * rankStrip.js — where Canada sits among every team, one row per metric.
 *
 * Each row is a strip with one dot per team, placed by value. Canada's dot is larger,
 * colored and labelled with its rank. A dashed tick marks the median.
 *
 * Every rank, median and label comes from rank_strips.json. This component only
 * places them. It draws one team set at a time, because men and women are ranked
 * in separate tournaments.
 */

import * as d3 from "d3";

const THEMES = {
  light: { surface: "#FFFDF8", text: "#171717", muted: "#525252", line: "#D6D3CC", team: "#C8102E" },
  dark:  { surface: "#211D18", text: "#F5F0E6", muted: "#A39E95", line: "#4A443C", team: "#F05A50" },
};
const BODY_FONT = "Geist, system-ui, sans-serif";
const MONO_FONT = "'Geist Mono', Menlo, monospace";

const MARGIN = 12;
const DOT_Y = 44;
const DOT_RADIUS = 5;
const TEAM_RADIUS = 9;
const AXIS_Y = 60;
const ROW_HEIGHT = 80;
// Rough character widths in pixels, used to keep labels inside the strip.
const LABEL_CHAR = 7.9;
const TICK_CHAR = 7.3;

/**
 * Write a rank with its ending, such as 5th.
 *
 * @param {number} rank - Rank, from 1.
 * @returns {string} The rank in words.
 */
function ordinal(rank) {
  const lastTwo = rank % 100;
  const ending = lastTwo >= 11 && lastTwo <= 13 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[rank % 10] ?? "th";
  return `${rank}${ending}`;
}

/**
 * Write a value with a percent sign when its unit is a percentage.
 *
 * @param {number} value - Value to write.
 * @param {string} unit - The row's unit.
 * @returns {string} Such as "7.25%" or "0.75".
 */
function formatValue(value, unit) {
  return `${value}${unit.startsWith("%") ? "%" : ""}`;
}

/**
 * Move a centered label so that it stays between two edges.
 *
 * @param {number} x - Wanted center.
 * @param {number} labelWidth - Width of the label.
 * @param {number} min - Left edge.
 * @param {number} max - Right edge.
 * @returns {number} Center to use.
 */
function keepInside(x, labelWidth, min, max) {
  return Math.max(min + labelWidth / 2, Math.min(max - labelWidth / 2, x));
}

/**
 * Describe one row in a sentence, for screen readers.
 *
 * @param {Object} row - A row of rank_strips.json.
 * @returns {string} Canada's value and rank, and the median.
 */
function describeRow(row) {
  const { value, rank, of } = row.highlight;
  return `${row.label}, ${row.unit}. Canada averaged ${formatValue(value, row.unit)}, `
    + `${ordinal(rank)} of ${of} teams. The median was ${formatValue(row.median, row.unit)}.`;
}

/**
 * Write the caption: how many matches, and which were left out.
 *
 * @param {Object} row - Any row of the set on show.
 * @param {Object} metadata - Metadata of rank_strips.json.
 * @returns {string} The caption.
 */
function describeSample(row, metadata) {
  const excluded = metadata.excluded.filter((match) => match.endsWith(row.tournament));
  const sentences = [
    `${row.tournament}. Canada's average covers ${row.matches} matches, ranked among ${row.highlight.of} teams.`,
  ];
  if (excluded.length) sentences.push(`Left out: ${excluded.join("; ")}. ${metadata.reason}`);
  sentences.push("Each dot is a team. Where dots overlap, teams are on or near the same value.");
  return sentences.join(" ");
}

/**
 * Draw one row's strip.
 *
 * @param {d3.Selection} svg - Empty SVG for the strip.
 * @param {Object} row - A row of rank_strips.json.
 * @param {number} width - Strip width in pixels.
 * @param {Object} theme - Colors to use.
 */
function drawStrip(svg, row, width, theme) {
  const { team_id: teamId, value, rank } = row.highlight;
  const x = d3.scaleLinear()
    .domain([0, d3.max(row.teams, (team) => team.value) || 1])
    .nice(5)
    .range([MARGIN, width - MARGIN]);
  const maxText = formatValue(x.domain()[1], row.unit);

  svg.attr("viewBox", `0 0 ${width} ${ROW_HEIGHT}`)
    .attr("width", width)
    .attr("height", ROW_HEIGHT)
    .attr("role", "img")
    .attr("aria-label", describeRow(row))
    .style("display", "block")
    .style("max-width", "100%");

  svg.append("line")
    .attr("class", "rank-strip-axis")
    .attr("x1", MARGIN).attr("x2", width - MARGIN)
    .attr("y1", AXIS_Y).attr("y2", AXIS_Y)
    .attr("stroke", theme.line);

  svg.append("line")
    .attr("class", "rank-strip-median")
    .attr("x1", x(row.median)).attr("x2", x(row.median))
    .attr("y1", DOT_Y - 14).attr("y2", AXIS_Y)
    .attr("stroke", theme.muted)
    .attr("stroke-width", 1.5)
    .attr("stroke-dasharray", "3 2");

  svg.selectAll(".rank-strip-dot")
    .data(row.teams.filter((team) => team.team_id !== teamId))
    .join("circle")
    .attr("class", "rank-strip-dot")
    .attr("cx", (team) => x(team.value))
    .attr("cy", DOT_Y)
    .attr("r", DOT_RADIUS)
    .attr("fill", theme.muted)
    .attr("fill-opacity", 0.38)
    .append("title")
    .text((team) => `${team.name}: ${formatValue(team.value, row.unit)}`);

  svg.append("circle")
    .attr("class", "rank-strip-team")
    .attr("cx", x(value))
    .attr("cy", DOT_Y)
    .attr("r", TEAM_RADIUS)
    .attr("fill", theme.team)
    .attr("stroke", theme.surface)
    .attr("stroke-width", 2);

  const label = `Canada, ${ordinal(rank)} (${formatValue(value, row.unit)})`;
  svg.append("text")
    .attr("class", "rank-strip-label")
    .attr("x", keepInside(x(value), label.length * LABEL_CHAR, 0, width))
    .attr("y", 20)
    .attr("text-anchor", "middle")
    .attr("font-family", BODY_FONT)
    .attr("font-size", 14)
    .attr("font-weight", 600)
    .attr("fill", theme.team)
    .text(label);

  const medianText = `median ${formatValue(row.median, row.unit)}`;
  const tick = (text, tickX, anchor) => svg.append("text")
    .attr("class", "rank-strip-tick")
    .attr("x", tickX)
    .attr("y", AXIS_Y + 16)
    .attr("text-anchor", anchor)
    .attr("font-family", MONO_FONT)
    .attr("font-size", 12)
    .attr("fill", theme.muted)
    .text(text);
  tick("0", MARGIN, "middle");
  tick(maxText, width, "end");
  tick(
    medianText,
    keepInside(
      x(row.median), medianText.length * TICK_CHAR, MARGIN + 10, width - (maxText.length + 1) * TICK_CHAR,
    ),
    "middle",
  );
}

/**
 * Draw Canada's rank among every team, one strip per metric.
 *
 * @param {d3.Selection} selection - HTML element to draw into.
 * @param {Object} data - Content of rank_strips.json: `{ rows, metadata }`.
 * @param {Object} [config={}] - Rendering options.
 * @param {string} [config.teamSet="men"] - "men" or "women". The two are never mixed.
 * @param {string|null} [config.principle=null] - Show only the rows for one principle,
 *   such as "press". Null shows every row.
 * @param {string} [config.theme="light"] - "light" or "dark".
 * @param {string} [config.teamColor] - Canada's color, from the site's kit system. The
 *   default is the mockup's red, lightened for the dark theme.
 * @param {number} [config.width] - Width in pixels. Defaults to the container's width.
 * @returns {{ container: d3.Selection, update: Function }}
 *   container — the chart's outer element.
 *   update({ data?, teamSet?, principle?, theme?, teamColor?, width? }) — redraws with
 *     the options given and keeps the rest.
 */
export function createRankStrip(selection, data, config = {}) {
  let currentData = data;
  let options = { teamSet: "men", principle: null, theme: "light", ...config };
  const container = selection.append("div").attr("class", "rank-strip");

  function render() {
    const base = THEMES[options.theme];
    if (!base) throw new Error(`createRankStrip: unknown theme "${options.theme}". Use "light" or "dark".`);
    const theme = { ...base, team: options.teamColor ?? base.team };
    const width = options.width ?? (selection.node().clientWidth || 640);
    const rows = currentData.rows.filter((row) =>
      row.team_set === options.teamSet && (!options.principle || row.principle === options.principle));

    container.selectAll("*").remove();
    container
      .style("max-width", `${width}px`)
      .style("background", theme.surface)
      .style("color", theme.text)
      .style("font-family", BODY_FONT);
    if (!rows.length) return;

    const blocks = container.selectAll(".rank-strip-row")
      .data(rows)
      .join("div")
      .attr("class", "rank-strip-row")
      .style("margin-bottom", "22px");
    const headings = blocks.append("div")
      .style("display", "flex")
      .style("flex-wrap", "wrap")
      .style("justify-content", "space-between")
      .style("gap", "0 16px");
    headings.append("span").style("font-weight", 600).text((row) => row.label);
    headings.append("span")
      .style("font-family", MONO_FONT)
      .style("font-size", "12px")
      .style("line-height", "24px")
      .style("color", theme.muted)
      .text((row) => row.unit);
    blocks.each(function (row) {
      drawStrip(d3.select(this).append("svg"), row, width, theme);
    });

    container.append("p")
      .attr("class", "rank-strip-caption")
      .style("margin", 0)
      .style("font-size", "13px")
      .style("line-height", 1.5)
      .style("color", theme.muted)
      .text(describeSample(rows[0], currentData.metadata));
  }

  /**
   * Redraw with new data or options.
   *
   * @param {Object} [next={}] - `data`, or any option of createRankStrip.
   */
  function update(next = {}) {
    const { data: nextData, ...nextOptions } = next;
    if (nextData !== undefined) currentData = nextData;
    options = { ...options, ...nextOptions };
    render();
  }

  render();
  return { container, update };
}
