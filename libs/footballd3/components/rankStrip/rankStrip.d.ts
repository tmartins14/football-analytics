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
export function createRankStrip(selection: d3.Selection<any, any, any, any>, data: any, config?: {
    teamSet?: string;
    principle?: string | null;
    theme?: string;
    teamColor?: string;
    width?: number;
}): {
    container: d3.Selection<any, any, any, any>;
    update: Function;
};
import * as d3 from "d3";
