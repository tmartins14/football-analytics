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
export function createMomentMap(selection: d3.Selection<any, any, any, any>, data: any, config?: {
    view?: string;
    theme?: string;
    teamColor?: string;
    width?: number;
    onViewChange?: Function | null;
}): {
    container: d3.Selection<any, any, any, any>;
    update: Function;
    play: Function;
    pause: Function;
};
import * as d3 from "d3";
