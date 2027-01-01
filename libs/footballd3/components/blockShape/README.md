# blockShape.js

How compact is Canada, and how high do they defend? Two boxes on a pitch: Canada's is filled,
its opponents' is a dashed outline. Buttons switch between the high, mid and low block.

- Box height on the pitch is the team's width.
- Box length is the team's length, from its back line to its front.
- The left edge is the defensive line, measured from the team's own goal line.

The title says "average block", because it is an average over several matches and not a
snapshot.

## Usage

```js
import { createBlockShape } from "footballd3/blockShape";

const { update } = createBlockShape(d3.select("#compact"), blockShapes, {
  teamSet: "men",
  block: "mid",
  teamColor: kitColor,
  onBlockChange: (block) => setBlock(block),
});

update({ teamSet: "women" });
```

## JSON contract (consumed)

`ai/canada_style/output/block_shapes.json`, which follows `#/$defs/block_shapes` in
`ai/canada_style/contracts/canada.schema.json`. Distances are in metres.

**The file may not exist.** The export leaves it out if a check on the shape numbers fails.
Hide the chart in that case. A `teamSet` that is missing from the file draws nothing.

## Layout

From 880 px of chart width, the text and buttons sit to the left of the pitch. Below that, the
title and buttons are above the pitch and the rest is under it. The chart adds no outer padding.
Put it in an element without padding of its own, such as a plain `div` inside the card, because
the default `width` counts the container's padding.

## Config reference

| Option | Default | Description |
|---|---|---|
| `teamSet` | `"men"` | `"men"` or `"women"` |
| `block` | `"mid"` | `"high"`, `"mid"` or `"low"` |
| `theme` | `"light"` | `"light"` or `"dark"` |
| `teamColor` | mockup red | Canada's color. Pass it from the site's kit system |
| `width` | container width | Width in pixels. Works from 340. The pitch is at most 852 wide |
| `onBlockChange` | `null` | `onBlockChange(block)`, called when the reader picks a block |

## Returns

`{ container, update }`. `update({ data?, ...options })` keeps what you leave out.

## Assumption

The boxes are drawn on a pitch of 105 × 68 m. The reports don't give the real size of each
pitch. The pitch markings come from `pitch.js`, which uses 120 × 80 coordinates.

## Accessibility

The pitch is an image described in words, and the same numbers are printed as text. The boxes
move to a new block in 300 ms, or at once if the reader prefers reduced motion.
