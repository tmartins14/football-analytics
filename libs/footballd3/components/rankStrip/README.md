# rankStrip.js

Where does Canada sit among every team? One strip per metric, one dot per team, placed by
value. Canada's dot is larger, colored and labelled with its rank. A dashed tick marks the
median.

## Usage

```js
import { createRankStrip } from "footballd3/rankStrip";

const { update } = createRankStrip(d3.select("#press"), rankStrips, {
  teamSet: "men",
  principle: "press",
  theme: "light",
  teamColor: kitColor,
});

update({ teamSet: "women" });
```

## JSON contract (consumed)

`ai/canada_style/output/rank_strips.json`, which follows `#/$defs/rank_strips` in
`ai/canada_style/contracts/canada.schema.json`. `ai/canada_style/export_visuals.py` writes it
and computes every average, rank and median. The component only places them.

## Config reference

| Option | Default | Description |
|---|---|---|
| `teamSet` | `"men"` | `"men"` (48 World Cup teams) or `"women"` (12 Olympic teams). Never mixed |
| `principle` | `null` | Show only the rows for one principle, such as `"press"` |
| `theme` | `"light"` | `"light"` or `"dark"` |
| `teamColor` | mockup red | Canada's color. Pass it from the site's kit system |
| `width` | container width | Width in pixels. Works from 340 |

## Returns

`{ container, update }`. `update({ data?, ...options })` redraws and keeps what you leave out.
The chart does not watch its container, so call `update({ width })` when it resizes.

## What to know about the data

- **Canada v Qatar is left out for both teams**, because Qatar had two players sent off. That
  also drops one of Qatar's own three matches, so Qatar's dot covers two.
- Teams played different numbers of matches. Each dot is that team's average.
- Ties share the better rank.
- Teams on the same value are drawn on top of each other and look stronger. Hover over a dot
  for its team and value.

## Accessibility

Each strip is an image with a sentence giving Canada's value, rank and the median. Nothing
moves.
