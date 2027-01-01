/**
 * momentMap.js — the key moment in one goal, in two views.
 *
 * 1. The move: every action as a numbered arrow. The key moment is heavier, in Canada's
 *    color and labelled. On a close call the runner-up is drawn more lightly.
 * 2. The key moment: player positions, when the data has them. Some goals only have
 *    positions at the shot. That view is then named after the shot, because showing them
 *    at the key moment would be wrong. Nothing is drawn for a player the data leaves out.
 *
 * Composes on pitch.js for the pitch, freezeFrame.js for the players and
 * playAnimation.js for the Play button. Canada attacks left to right, or upwards when the
 * chart is narrow. The text sits under the pitch, or to its right when the chart is wide.
 */

import * as d3 from "d3";

import { createFreezeFrame } from "../freezeFrame/freezeFrame.js";
import { createPitch } from "../pitch/pitch.js";
import { createPlayAnimation } from "../playAnimation/playAnimation.js";

const THEMES = {
  light: { surface: "#FFFDF8", text: "#171717", muted: "#525252", control: "#1E3A5F", pitch: "#8797AA", team: "#C8102E" },
  dark:  { surface: "#211D18", text: "#F5F0E6", muted: "#A39E95", control: "#5B8AC0", pitch: "#55677D", team: "#F05A50" },
};
const BODY_FONT = "Geist, system-ui, sans-serif";

const PITCH_LENGTH = 120;
const PITCH_WIDTH = 80;
const PADDING = 14;
const MAX_PX_PER_YARD = 7;
const NARROW_WIDTH = 560;
// From these chart widths, the text sits beside the pitch. A half pitch needs less room.
const WIDE_WIDTH = { half: 640, full: 880 };
const COLUMN_GAP = 28;
const MIN_TEXT_WIDTH = 260;
// How much of Canada's half stays visible beside the halfway line, in pixels.
const HALFWAY_MARGIN = 8;
// Space between a label and the edge of the pitch. The label's outline takes 2 px of it.
const LABEL_MARGIN = 5;
// Pixels per character, for when a label cannot be measured because nothing is laid out.
const LABEL_CHARACTER_WIDTH = 8.4;

const EVIDENCE_LABELS = { events: "Event data", events_360: "Event data with player positions" };
const START_LABELS = {
  open_play: "in open play",
  throw_in: "from a throw-in",
  corner: "from a corner",
  free_kick: "from a free kick",
  goalkeeper: "from the goalkeeper",
};
const ANIMATION_TYPES = { carry: "Carry", shot: "Shot" };
const PLAYBACK_STEPS_PER_SECOND = 1.5;
// Leaves room for playAnimation's closing flash before the static arrows return.
const PLAYBACK_REST_MS = 900;

/**
 * Whether the reader asked their system for less motion.
 *
 * @returns {boolean} True if movement should be skipped.
 */
function prefersReducedMotion() {
  return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/**
 * Whether an action has an end that differs from its start.
 *
 * @param {Object} action - An action of the goal.
 * @returns {boolean} False for a tackle, or a carry of zero length.
 */
function moves(action) {
  return action.end !== null && (action.end.x !== action.start.x || action.end.y !== action.start.y);
}

/**
 * Name the opponents' actions, so that a step never reads as Canada's by mistake.
 *
 * @param {Object} action - An action of the goal.
 * @param {Object} goal - The goal it belongs to.
 * @returns {string} The label, with the opponent in brackets where it is theirs.
 */
function stepLabel(action, goal) {
  return action.by_canada ? action.label : `${action.label} (${goal.opponent})`;
}

/**
 * Write the goal's title. It always has the tournament and year.
 *
 * @param {Object} goal - Goal that follows the contract.
 * @returns {string} Such as "Alphonso Davies v Croatia, World Cup 2022".
 */
function goalTitle(goal) {
  return `${goal.own_goal ? "Own goal" : goal.scorer} v ${goal.opponent}, ${goal.competition}`;
}

/**
 * Describe the view on show, for screen readers.
 *
 * @param {Object} goal - Goal that follows the contract.
 * @param {string} view - "move" or "moment".
 * @returns {string} A few sentences built from the goal's data.
 */
function describeView(goal, view) {
  const byOrder = (order) => goal.actions.find((action) => action.order === order);
  const key = byOrder(goal.key_moment.action_order);
  const sentences = [`${goalTitle(goal)}.`];
  if (view === "move") {
    sentences.push(`${goal.actions.length} numbered actions.`);
  } else if (goal.off_ball.players.length) {
    const canada = goal.off_ball.players.filter((player) => player.canada).length;
    const opponents = goal.off_ball.players.length - canada;
    sentences.push(`Positions of ${canada} Canada and ${opponents} ${goal.opponent} players. ${goal.off_ball.note}`);
  } else {
    sentences.push("No player positions in the data.");
  }
  sentences.push(`Key moment: step ${key.order}, ${stepLabel(key, goal)}.`);
  if (goal.key_moment.close_call) {
    const runnerUp = byOrder(goal.key_moment.runner_up_order);
    sentences.push(`Close call with step ${runnerUp.order}, ${stepLabel(runnerUp, goal)}.`);
  }
  return sentences.join(" ");
}

/**
 * Draw a pitch sized to the chart, cropped to the attacking half where that is enough.
 *
 * pitch.js draws its half pitch at Canada's own end. Cropping a full pitch instead keeps
 * one coordinate system, so nothing needs to be mirrored.
 *
 * @param {d3.Selection} svg - SVG to draw into.
 * @param {number} width - Width available in pixels.
 * @param {boolean} upwards - True if Canada attacks upwards.
 * @param {boolean} full - True for the full pitch.
 * @param {Object} theme - Colors to use.
 * @returns {{ g: d3.Selection, px: Function, svg: d3.Selection, view: Object }} The
 *   pitch, with the visible area as `view: { x, y, width, height }`, and the part of it
 *   inside the pitch's lines as `field`, in the same form.
 */
function drawPitch(svg, width, upwards, full, theme) {
  const yardsAcross = upwards ? PITCH_WIDTH : full ? PITCH_LENGTH : PITCH_LENGTH / 2;
  const edges = upwards || full ? PADDING * 2 : PADDING + HALFWAY_MARGIN;
  const pitch = createPitch(svg, {
    orientation: upwards ? "vertical" : "horizontal",
    flipAttack: upwards,
    pxPerYard: Math.min((width - edges) / yardsAcross, MAX_PX_PER_YARD),
    padding: PADDING,
    theme: { background: theme.surface, lines: theme.pitch, lineWeight: 1.2 },
  });
  const view = { x: 0, y: 0, width: pitch.width, height: pitch.height };
  if (!full) {
    const [halfwayX, halfwayY] = pitch.px(PITCH_LENGTH / 2, 0);
    if (upwards) {
      view.height = halfwayY + HALFWAY_MARGIN;
    } else {
      view.x = halfwayX - HALFWAY_MARGIN;
      view.width = pitch.width - view.x;
    }
  }
  svg
    .attr("width", view.width)
    .attr("height", view.height)
    .attr("viewBox", `${view.x} ${view.y} ${view.width} ${view.height}`)
    .attr("role", "img")
    .style("display", "block")
    .style("max-width", "100%")
    .style("height", "auto")
    .style("overflow", "hidden");
  const [x1, y1] = pitch.px(full ? 0 : PITCH_LENGTH / 2, 0);
  const [x2, y2] = pitch.px(PITCH_LENGTH, PITCH_WIDTH);
  const field = { x: Math.min(x1, x2), y: Math.min(y1, y2), width: Math.abs(x2 - x1), height: Math.abs(y2 - y1) };
  return { ...pitch, view, field };
}

/**
 * Draw an arrow, or a ring where the ball did not move.
 *
 * @param {d3.Selection} layer - Group to draw into.
 * @param {Object} action - An action of the goal.
 * @param {Function} px - px() of the pitch.
 * @param {{ color: string, width: number, opacity: number }} style - How to draw it.
 * @returns {d3.Selection} The group holding the arrow.
 */
function drawAction(layer, action, px, style) {
  const group = layer.append("g")
    .attr("class", "moment-map-action")
    .attr("data-order", action.order)
    .attr("opacity", style.opacity);
  const [x1, y1] = px(action.start.x, action.start.y);
  if (!moves(action)) {
    group.append("circle")
      .attr("cx", x1).attr("cy", y1).attr("r", 4 + style.width / 2)
      .attr("fill", "none")
      .attr("stroke", style.color)
      .attr("stroke-width", style.width);
    return group;
  }

  const [x2, y2] = px(action.end.x, action.end.y);
  const length = Math.hypot(x2 - x1, y2 - y1);
  const head = Math.min(5 + style.width * 2, length);
  const [ux, uy] = [(x2 - x1) / length, (y2 - y1) / length];
  const [baseX, baseY] = [x2 - ux * head, y2 - uy * head];
  const half = head * 0.45;
  group.append("line")
    .attr("x1", x1).attr("y1", y1)
    .attr("x2", baseX).attr("y2", baseY)
    .attr("stroke", style.color)
    .attr("stroke-width", style.width)
    .attr("stroke-dasharray", action.type === "carry" ? `${style.width * 2.5} ${style.width * 1.8}` : null);
  group.append("path")
    .attr("d", `M${x2},${y2}L${baseX - uy * half},${baseY + ux * half}L${baseX + uy * half},${baseY - ux * half}Z`)
    .attr("fill", style.color);
  return group;
}

/**
 * Place the number badges near the middle of their arrows without overlap.
 *
 * @param {Array<Object>} actions - The goal's actions.
 * @param {Function} px - px() of the pitch.
 * @param {number} radius - Badge radius in pixels.
 * @param {Object} view - Visible area of the pitch.
 * @returns {Array<Object>} `{ action, x, y }` for each badge.
 */
function placeBadges(actions, px, radius, view) {
  const badges = actions.map((action) => {
    const end = moves(action) ? action.end : action.start;
    const [x, y] = px((action.start.x + end.x) / 2, (action.start.y + end.y) / 2);
    return { action, anchorX: x, anchorY: y, x, y };
  });
  const simulation = d3.forceSimulation(badges)
    .force("x", d3.forceX((badge) => badge.anchorX).strength(0.3))
    .force("y", d3.forceY((badge) => badge.anchorY).strength(0.3))
    .force("collide", d3.forceCollide(radius + 1.5).strength(1).iterations(4))
    .stop();
  const margin = radius + 1;
  for (let tick = 0; tick < 200; tick += 1) {
    simulation.tick();
    for (const badge of badges) {
      badge.x = Math.max(view.x + margin, Math.min(view.x + view.width - margin, badge.x));
      badge.y = Math.max(view.y + margin, Math.min(view.y + view.height - margin, badge.y));
    }
  }
  return badges;
}

/**
 * Write a label beside a badge, on the side where it covers the least. The label is
 * measured in the font on show, and stays inside the pitch's lines.
 *
 * @param {d3.Selection} layer - Group to draw into.
 * @param {string} text - Label to write.
 * @param {Object} badge - Badge the label belongs to.
 * @param {Object} context - `{ badges, paths, keyPath, radius, field, theme, color,
 *   taken }`. `paths` holds points along the arrows, and `keyPath` closer points along the
 *   key moment's. Boxes of labels already placed are in `taken`, and this label's box is
 *   added to it.
 */
function drawBadgeLabel(layer, text, badge, context) {
  const { badges, paths, keyPath, radius, field, theme, color, taken } = context;
  const label = layer.append("text")
    .attr("class", "moment-map-label")
    .attr("text-anchor", "middle")
    .attr("font-size", 14)
    .attr("font-weight", 600)
    .attr("fill", color)
    .attr("stroke", theme.surface)
    .attr("stroke-width", 4)
    .attr("stroke-linejoin", "round")
    .attr("paint-order", "stroke")
    .text(text);
  const width = label.node().getComputedTextLength?.() || text.length * LABEL_CHARACTER_WIDTH;
  const height = 18;
  const gap = radius + 7;
  const boxes = [
    [badge.x + gap, badge.y - height / 2],
    [badge.x - gap - width, badge.y - height / 2],
    [badge.x - width / 2, badge.y - gap - height],
    [badge.x - width / 2, badge.y + gap],
    [badge.x + gap, badge.y - gap - height],
    [badge.x + gap, badge.y + gap],
    [badge.x - gap - width, badge.y - gap - height],
    [badge.x - gap - width, badge.y + gap],
    [badge.x - width / 2, badge.y - gap * 2 - height],
    [badge.x - width / 2, badge.y + gap * 2],
    [badge.x - width / 2, badge.y - gap * 3 - height],
    [badge.x - width / 2, badge.y + gap * 3],
  ].map(([x, y]) => ({
    x: Math.max(field.x + LABEL_MARGIN, Math.min(field.x + field.width - width - LABEL_MARGIN, x)),
    y: Math.max(field.y + LABEL_MARGIN, Math.min(field.y + field.height - height - LABEL_MARGIN, y)),
  }));
  const cost = (box) => {
    const covered = badges.filter((other) => {
      const dx = Math.max(box.x - other.x, 0, other.x - (box.x + width));
      const dy = Math.max(box.y - other.y, 0, other.y - (box.y + height));
      // The badge's line and the label's outline take 2.6 px.
      return Math.hypot(dx, dy) < radius + 2.6;
    }).length;
    const clashes = taken.filter((other) =>
      box.x < other.x + other.width && other.x < box.x + width
      && box.y < other.y + height && other.y < box.y + height).length;
    const crossed = paths.filter(([x, y]) =>
      x > box.x - 2 && x < box.x + width + 2 && y > box.y && y < box.y + height).length;
    // 3 px is half the key arrow's thickness, rounded up.
    const onKeyArrow = keyPath.some(([x, y]) =>
      x > box.x - 3 && x < box.x + width + 3 && y > box.y - 3 && y < box.y + height + 3);
    return covered * 2 + clashes * 5 + crossed * 0.3 + (onKeyArrow ? 5 : 0);
  };
  const best = boxes[d3.minIndex(boxes, cost)];
  taken.push({ ...best, width });
  label.attr("x", best.x + width / 2).attr("y", best.y + 13);
}

/**
 * Draw the move: numbered arrows, with the key moment heavier and labelled.
 *
 * @param {Object} pitch - Result of drawPitch.
 * @param {Object} goal - Goal that follows the contract.
 * @param {Object} theme - Colors to use.
 */
function drawMove(pitch, goal, theme) {
  const { action_order: keyOrder, close_call: closeCall, runner_up_order: runnerUpOrder } = goal.key_moment;
  const isRunnerUp = (action) => closeCall && action.order === runnerUpOrder;
  const layer = pitch.g.append("g").attr("class", "moment-map-move").attr("font-family", BODY_FONT);

  const rank = (action) => (action.order === keyOrder ? 2 : isRunnerUp(action) ? 1 : 0);
  for (const action of d3.sort(goal.actions, rank)) {
    const style = [
      { color: theme.muted, width: 1.6, opacity: 1 },
      { color: theme.team, width: 3, opacity: 0.6 },
      { color: theme.team, width: 5, opacity: 1 },
    ][rank(action)];
    drawAction(layer, action, pitch.px, style)
      .classed("moment-map-runner-up", isRunnerUp(action))
      .classed("moment-map-key", action.order === keyOrder);
  }

  const radius = 9;
  const badges = placeBadges(goal.actions, pitch.px, radius, pitch.view);
  for (const badge of badges) {
    const isKey = badge.action.order === keyOrder;
    const group = layer.append("g").attr("class", "moment-map-badge");
    // Opponents' steps get a square, so that color is not the only difference.
    group.append("rect")
      .attr("x", badge.x - radius).attr("y", badge.y - radius)
      .attr("width", radius * 2).attr("height", radius * 2)
      .attr("rx", badge.action.by_canada ? radius : 2)
      .attr("fill", isKey ? theme.team : theme.surface)
      .attr("stroke", isKey || isRunnerUp(badge.action) ? theme.team : theme.muted)
      .attr("stroke-width", 1.2);
    group.append("text")
      .attr("x", badge.x).attr("y", badge.y + 4)
      .attr("text-anchor", "middle")
      .attr("font-size", 11)
      .attr("font-weight", 600)
      .attr("fill", isKey ? theme.surface : theme.text)
      .text(badge.action.order);
  }

  const pointsAlong = ({ start, end }, count) => d3.range(count + 1).map((index) =>
    pitch.px(start.x + (end.x - start.x) * (index / count), start.y + (end.y - start.y) * (index / count)));
  const moving = goal.actions.filter(moves);
  const paths = moving.flatMap((action) => pointsAlong(action, 20));
  const keyPath = moving.filter((action) => action.order === keyOrder).flatMap((action) => pointsAlong(action, 200));
  const context = { badges, paths, keyPath, radius, field: pitch.field, theme, color: theme.team, taken: [] };
  drawBadgeLabel(layer, "Key moment", badges.find((badge) => badge.action.order === keyOrder), context);
  if (closeCall) {
    drawBadgeLabel(layer, "Close second", badges.find((badge) => badge.action.order === runnerUpOrder), context);
  }
}

/**
 * The action that the player positions belong to.
 *
 * @param {Object} goal - Goal that follows the contract.
 * @returns {Object} The last action where positions are from the shot, otherwise the key moment.
 */
function framedAction(goal) {
  return goal.off_ball.source === "shot_frame"
    ? goal.actions.at(-1)
    : goal.actions.find((action) => action.order === goal.key_moment.action_order);
}

/**
 * Draw the players the data has, and the action they belong to.
 *
 * @param {Object} pitch - Result of drawPitch.
 * @param {Object} goal - Goal that follows the contract.
 * @param {Object} theme - Colors to use.
 */
function drawMoment(pitch, goal, theme) {
  const action = framedAction(goal);
  const atKeyMoment = action.order === goal.key_moment.action_order;
  const layer = pitch.g.append("g").attr("class", "moment-map-moment");
  drawAction(layer, action, pitch.px, {
    color: atKeyMoment ? theme.team : theme.muted,
    width: atKeyMoment ? 5 : 2,
    opacity: 1,
  });
  if (!goal.off_ball.players.length) return;

  const players = goal.off_ball.players.map((player) => ({
    x: player.x,
    y: player.y,
    teammate: player.canada,
    actor: player.on_ball && player.canada,
    keeper: player.keeper,
  }));
  const markerRadius = pitch.view.width < 400 ? 6 : 8;
  createFreezeFrame(pitch, { ball: action.start, frame: players }, {
    teamColor: theme.team,
    opponentColor: theme.surface,
    markerRadius,
    ballRadius: markerRadius * 0.4,
    actorRingWidth: 3,
  });
  // freezeFrame.js fades its markers in, even on the first draw. Show them at once. Calling
  // d3.interrupt also keeps d3-transition, which that fade needs, in a tree-shaken bundle.
  pitch.g.selectAll(".ff > *").each(function () { d3.interrupt(this); }).style("opacity", 1);
  // An outline tells the sides apart without relying on color.
  pitch.g.selectAll(".ff-player, .ff-keeper")
    .filter(function () { return this.getAttribute("fill") === theme.surface; })
    .attr("stroke", theme.text)
    .attr("stroke-width", 2);
}

/**
 * Draw one goal: the move, the key moment, and the reason it was picked.
 *
 * @param {d3.Selection} selection - HTML element to draw into.
 * @param {Object} data - One goal from moments.json.
 * @param {Object} [config={}] - Rendering options.
 * @param {string} [config.view="move"] - View shown first: "move" or "moment".
 * @param {string} [config.theme="light"] - "light" or "dark".
 * @param {string} [config.teamColor] - Canada's color, from the site's kit system. The
 *   default is the mockup's red, lightened for the dark theme.
 * @param {number} [config.width] - Width in pixels. Defaults to the container's width.
 * @param {Function|null} [config.onViewChange=null] - onViewChange(view), called when the
 *   reader switches view.
 * @returns {{ container: d3.Selection, update: Function, play: Function, pause: Function }}
 *   container — the chart's outer element.
 *   update({ data?, view?, theme?, teamColor?, width?, onViewChange? }) — stops any
 *     playback and redraws with the options given, keeping the rest.
 *   play() — plays the move. Does nothing if the reader prefers reduced motion.
 *   pause() — pauses it.
 */
export function createMomentMap(selection, data, config = {}) {
  let goal = data;
  let options = { view: "move", theme: "light", onViewChange: null, ...config };
  const container = selection.append("div").attr("class", "moment-map");
  let pitch = null;
  let theme = null;
  let playButton = null;
  let animation = null;
  let playing = false;
  let restTimer = null;

  function setPlayLabel(text) {
    playButton?.text(text);
  }

  function stopPlayback() {
    clearTimeout(restTimer);
    animation?.controls.pause();
    animation?.g.remove();
    animation = null;
    playing = false;
    pitch?.g.select(".moment-map-move").attr("opacity", null);
    setPlayLabel("Play the move");
  }

  function startAnimation() {
    // Every step gets the same time, because the goal's data has no clock for each action.
    const frames = goal.actions.map((action, index) => ({
      event_id: String(action.order),
      t_seconds: index,
      team: action.by_canada ? "Canada" : goal.opponent,
      event_type: ANIMATION_TYPES[action.type] ?? "Pass",
      ball_x: action.start.x,
      ball_y: action.start.y,
      ball_end_x: moves(action) ? action.end.x : null,
      ball_end_y: moves(action) ? action.end.y : null,
      actor: action.player?.split(" ").at(-1) ?? "",
      outcome: null,
    }));
    pitch.g.select(".moment-map-move").attr("opacity", 0.18);
    animation = createPlayAnimation(pitch, { frames }, {
      playbackSpeed: PLAYBACK_STEPS_PER_SECOND,
      actorColor: theme.text,
      ballColor: theme.surface,
      ballStroke: theme.text,
      onTimeUpdate: (seconds) => {
        if (seconds >= frames.length) restTimer = setTimeout(stopPlayback, PLAYBACK_REST_MS);
      },
    });
  }

  /**
   * Play the move from where it was paused, or from the start.
   */
  function play() {
    if (playing || prefersReducedMotion()) return;
    if (options.view !== "move") update({ view: "move" });
    if (!animation) startAnimation();
    playing = true;
    animation.controls.play();
    setPlayLabel("Pause");
  }

  /**
   * Pause the move where it is.
   */
  function pause() {
    if (!playing) return;
    animation.controls.pause();
    playing = false;
    setPlayLabel("Play the move");
  }

  function addButton(parent, text, onClick) {
    return parent.append("button")
      .attr("type", "button")
      .style("min-height", "44px")
      .style("padding", "0 14px")
      .style("border-radius", "6px")
      .style("border", `1px solid ${theme.control}`)
      .style("background", "transparent")
      .style("color", theme.text)
      .style("font", "inherit")
      .style("cursor", "pointer")
      .text(text)
      .on("click", onClick);
  }

  function renderControls() {
    const bar = container.append("div")
      .style("display", "flex")
      .style("flex-wrap", "wrap")
      .style("gap", "8px")
      .style("margin", "10px 0 12px");
    const views = bar.append("div")
      .attr("role", "group")
      .attr("aria-label", "Choose a view")
      .style("display", "flex")
      .style("flex-wrap", "wrap")
      .style("gap", "8px");
    const names = {
      move: "The move",
      moment: goal.off_ball.source === "shot_frame" ? "Players at the shot" : "The key moment",
    };
    for (const [view, name] of Object.entries(names)) {
      const pressed = view === options.view;
      addButton(views, name, () => {
        update({ view });
        container.select(`button[data-view="${view}"]`).node().focus();
        options.onViewChange?.(view);
      })
        .attr("data-view", view)
        .attr("aria-pressed", String(pressed))
        .style("background", pressed ? theme.control : "transparent")
        .style("color", pressed ? theme.surface : theme.text);
    }
    playButton = null;
    if (options.view === "move" && !prefersReducedMotion()) {
      playButton = addButton(bar, "Play the move", () => (playing ? pause() : play()))
        .attr("class", "moment-map-play")
        // Keeps the button the same size when its text changes to "Pause".
        .style("min-width", "128px");
    }
  }

  function renderLegend(parent) {
    const items = options.view === "move"
      ? [
        ["line", "Pass or shot"],
        ["dashes", "Carry"],
        ["ring", "No movement of the ball"],
        ...(goal.actions.some((action) => !action.by_canada) ? [["square", `${goal.opponent}'s step`]] : []),
      ]
      : goal.off_ball.players.length
        ? [
          ["canada", "Canada"],
          ["opponent", goal.opponent],
          ["on-ball", "On the ball"],
          ...(goal.off_ball.players.some((player) => player.keeper) ? [["keeper", "Goalkeeper"]] : []),
          ...(goal.off_ball.source === "shot_frame" ? [["line", "The shot"]] : [["key", "The key moment"]]),
        ]
        : [];
    const legend = parent.append("div")
      .attr("class", "moment-map-legend")
      .style("display", "flex")
      .style("flex-wrap", "wrap")
      .style("gap", "2px 18px")
      .style("margin-top", "8px")
      .style("font-size", "13px");
    for (const [kind, text] of items) {
      const item = legend.append("span").style("display", "inline-flex").style("align-items", "center").style("gap", "7px");
      const icon = item.append("svg").attr("width", 22).attr("height", 16).attr("aria-hidden", "true");
      if (["line", "dashes", "key"].includes(kind)) {
        icon.append("line")
          .attr("x1", 1).attr("x2", 21).attr("y1", 8).attr("y2", 8)
          .attr("stroke", kind === "key" ? theme.team : theme.muted)
          .attr("stroke-width", kind === "key" ? 5 : 2)
          .attr("stroke-dasharray", kind === "dashes" ? "5 3" : null);
      } else if (kind === "square") {
        icon.append("rect").attr("x", 4).attr("y", 1).attr("width", 14).attr("height", 14).attr("rx", 2)
          .attr("fill", "none").attr("stroke", theme.muted).attr("stroke-width", 1.2);
      } else if (kind === "keeper") {
        icon.append("polygon").attr("points", "11,1 18,8 11,15 4,8")
          .attr("fill", "none").attr("stroke", theme.text).attr("stroke-width", 2);
      } else {
        icon.append("circle").attr("cx", 11).attr("cy", 8).attr("r", kind === "ring" ? 4.5 : 6)
          .attr("fill", kind === "canada" ? theme.team : "none")
          .attr("stroke", { ring: theme.muted, opponent: theme.text }[kind] ?? theme.team)
          .attr("stroke-width", kind === "ring" ? 1.6 : kind === "on-ball" ? 3 : 2);
        if (kind === "on-ball") icon.append("circle").attr("cx", 11).attr("cy", 8).attr("r", 2).attr("fill", theme.text);
      }
      item.append("span").text(text);
    }
  }

  function renderDetails(parent, wide) {
    const key = goal.actions.find((action) => action.order === goal.key_moment.action_order);
    const paragraph = (className, text, color = theme.text) => parent.append("p")
      .attr("class", className)
      .style("margin", "10px 0 0")
      .style("max-width", "68ch")
      .style("color", color)
      .text(text);

    if (options.view === "moment") {
      paragraph(
        "moment-map-note",
        goal.off_ball.players.length
          ? goal.off_ball.note
          : ["No player positions in the data for this goal.", goal.off_ball.note].filter(Boolean).join(" "),
      );
    }
    paragraph("moment-map-key-step", `Key moment, step ${key.order}: ${stepLabel(key, goal)}`).style("font-weight", 600);
    paragraph("moment-map-why", goal.key_moment.why);
    if (goal.key_moment.close_call) {
      const runnerUp = goal.actions.find((action) => action.order === goal.key_moment.runner_up_order);
      paragraph(
        "moment-map-close-call",
        `Close call with step ${runnerUp.order}: ${stepLabel(runnerUp, goal)}. It is highlighted more lightly.`,
      );
    }
    paragraph(
      "moment-map-start",
      `The move started ${START_LABELS[goal.start_type]}. `
        + `Canada had been in possession for ${goal.seconds_in_possession} seconds when the ball went in.`,
    );

    // Beside the pitch there is room for the steps in both views.
    if (options.view === "move" || wide) {
      parent.append("ol")
        .attr("class", "moment-map-steps")
        .style("margin", "10px 0 0")
        .style("padding-left", "26px")
        .style("list-style", "decimal")
        .selectAll("li")
        .data(goal.actions)
        .join("li")
        .attr("value", (action) => action.order)
        .style("font-weight", (action) => (action === key ? 600 : 400))
        .text((action) => `${stepLabel(action, goal)}${action === key ? ", the key moment" : ""}`);
      if (playButton) paragraph("moment-map-pace", "Play gives every step the same time. It does not show the real speed.", theme.muted);
    }
    paragraph("moment-map-source", "Source: ", theme.muted)
      .append("a")
      .attr("href", goal.source_url)
      .style("color", theme.text)
      .text("StatsBomb open data for this match");
  }

  function render() {
    const base = THEMES[options.theme];
    if (!base) throw new Error(`createMomentMap: unknown theme "${options.theme}". Use "light" or "dark".`);
    theme = { ...base, team: options.teamColor ?? base.team };
    const width = options.width ?? (selection.node().clientWidth || 640);

    container.selectAll("*").remove();
    container
      .style("max-width", `${width}px`)
      .style("background", theme.surface)
      .style("color", theme.text)
      .style("font-family", BODY_FONT)
      .style("font-size", "14px")
      .style("line-height", 1.5)
      .style("--moment-map-trail", theme.text);
    // playAnimation.js has fixed trail and name colors: the brand rose for passes, and a
    // gray that is hard to read in the dark theme.
    container.append("style").text(
      ".moment-map .ga-trails line{stroke:var(--moment-map-trail)}"
        + ".moment-map .ga-actor-current text{fill:var(--moment-map-trail)}",
    );
    container.append("div")
      .attr("class", "moment-map-title")
      .style("font-weight", 600)
      .style("font-size", "16px")
      .text(goalTitle(goal));
    container.append("div")
      .attr("class", "moment-map-evidence")
      .style("color", theme.muted)
      .text(EVIDENCE_LABELS[goal.evidence]);
    renderControls();

    const framed = framedAction(goal);
    const points = options.view === "move"
      ? goal.actions.flatMap((action) => [action.start, action.end])
      : [framed.start, framed.end, ...goal.off_ball.players];
    const full = points.some((point) => point && point.x < PITCH_LENGTH / 2);
    const wide = width >= WIDE_WIDTH[full ? "full" : "half"];
    const pitchWidth = wide ? width - COLUMN_GAP - MIN_TEXT_WIDTH : width;
    const row = wide
      ? container.append("div")
        .attr("class", "moment-map-row")
        .style("display", "flex")
        .style("gap", `${COLUMN_GAP}px`)
        .style("align-items", "flex-start")
      : container;
    const figure = wide ? row.append("div").attr("class", "moment-map-figure") : container;
    const details = wide
      ? row.append("div").attr("class", "moment-map-text").style("flex", "1 1 0").style("min-width", 0)
      : container;
    pitch = drawPitch(figure.append("svg"), pitchWidth, width < NARROW_WIDTH, full, theme);
    // The legend wraps at the width of the pitch.
    if (wide) figure.style("flex", "none").style("width", `${pitch.view.width}px`);
    pitch.svg.attr("class", "moment-map-pitch").attr("aria-label", describeView(goal, options.view));
    if (options.view === "move") drawMove(pitch, goal, theme);
    else drawMoment(pitch, goal, theme);

    renderLegend(figure);
    renderDetails(details, wide);
  }

  /**
   * Redraw with a new goal or new options.
   *
   * @param {Object} [next={}] - `data`, or any option of createMomentMap.
   */
  function update(next = {}) {
    stopPlayback();
    const { data: nextData, ...nextOptions } = next;
    if (nextData !== undefined) goal = nextData;
    options = { ...options, ...nextOptions };
    render();
  }

  render();
  return { container, update, play, pause };
}
