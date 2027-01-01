# momentMap.js

What was the key moment in this goal? One goal, in two views:

1. **The move.** Every action is a numbered arrow. The key moment is heavier, colored and
   labelled. On a close call the runner-up is drawn more lightly, and the text says so.
2. **The key moment.** Player positions, when the data has them.

Under the pitch, or beside it on a wide chart, are the reason, how the move started, the seconds in possession, the steps and
the source link. The tournament and year are always in the title.

## Usage

```js
import { createMomentMap } from "footballd3/momentMap";

const { update } = createMomentMap(d3.select("#moment"), moments.goals[0], {
  teamColor: kitColor,
});

update({ data: moments.goals[1] });
```

## JSON contract (consumed)

One entry of `goals` in `ai/canada_style/output/moments.json`, which follows `#/$defs/goal` in
`ai/canada_style/contracts/canada.schema.json`. `sample_data/canada_goal_3857281_davies.json`
is a real one.

## Player positions

| `off_ball.source` | Second view |
|---|---|
| `360` | "The key moment": players at the start of the key moment |
| `shot_frame` | "Players at the shot": the data only has positions then, so the view is named after the shot and draws the shot |
| `not_available` | "The key moment": the action alone, and a sentence saying there are no positions |

Only players in the data are drawn. The note says how many of the 22 are visible.

## Pitch

- The half pitch is used unless something on show is in Canada's half.
- Canada attacks left to right. Under 560 px wide, Canada attacks upwards, so that the arrows
  stay readable on a phone.
- The half pitch is a full `pitch.js` pitch, cropped. Its own half mode shows the other end.
- "Key moment" and "Close second" are measured in the font on show, and stay inside the pitch's lines.

## Layout

The text sits to the right of the pitch from 640 px of chart width for a half pitch, and from
880 px for a full one. Below that it is under the pitch. Beside the pitch, the numbered steps are
listed in both views. Under it, they are listed only with the move.

The chart adds no outer padding. Put it in an element without padding of its own, such as a plain
`div` inside the card, because the default `width` counts the container's padding.

## Config reference

| Option | Default | Description |
|---|---|---|
| `view` | `"move"` | `"move"` or `"moment"` |
| `theme` | `"light"` | `"light"` or `"dark"` |
| `teamColor` | mockup red | Canada's color. Pass it from the site's kit system |
| `width` | container width | Width in pixels. Works from 340. A full pitch is at most 868 wide |
| `onViewChange` | `null` | `onViewChange(view)`, called when the reader switches view |

## Returns

`{ container, update, play, pause }`. `update({ data?, ...options })` stops any playback and
redraws, keeping what you leave out. Call `pause()` before removing the chart.

## Playback

The Play button uses `playAnimation.js`. Every step gets the same time, because the contract has
no clock for each action, and a line of text says so. The button is left out if the
reader prefers reduced motion.

`playAnimation.js` has fixed trail colors, including the brand rose. A style rule inside this
chart replaces them with the text color, so the rose never stands for a team.

## Accessibility

The pitch is an image described in words, and the steps are a numbered list. Opponents' steps
have a square number and opponents are outlined, so color is never the only difference.
