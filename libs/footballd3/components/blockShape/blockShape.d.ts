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
export function createBlockShape(selection: d3.Selection<any, any, any, any>, data: any, config?: {
    teamSet?: string;
    block?: string;
    theme?: string;
    teamColor?: string;
    width?: number;
    onBlockChange?: Function | null;
}): {
    container: d3.Selection<any, any, any, any>;
    update: Function;
};
import * as d3 from "d3";
