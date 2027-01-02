# Evaluation

Run on 2027-01-02. 20 of 25 questions have an answer.
Without an answer: i6, e7, b4, b7, r5.

| Measure | Score | Target | Result |
| --- | --- | --- | --- |
| Right passage in the top five | 77.8% | at least 90% | **missed** |
| Numbers matched | 100.0% | 100% | met |
| Claims supported | not scored yet | at least 95% | pending |
| Correct refusals | 4 of 5 | 5 of 5 | pending |

Models and prompts: plan claude-sonnet-5-6 (plan.v2), draft claude-sonnet-5-6 (draft.v2), judge claude-opus-5-6 (judge.v1)

## Failures

- b1: no expected passage in the top five. Found tsn-style-04, si-nations-league-mexico-01, tsn-world-cup-lessons-01, tsn-style-03, tsn-style-02
- b6: no expected passage in the top five. Found tsn-style-05, tsn-style-02, tsn-style-04, tsn-stoney-identity-01, cbc-paris-2024-01
- i4: refused a question it should answer. The evidence gathered does not answer this question.
- e3: refused a question it should answer. The evidence did not support an answer that passed every check.
- e3: attempt 1, claim rejected. Judge, wrong_scope: The 0.75 average and 34th rank leave out the Canada v Qatar match, but the claim presents them as Canada's figures for the 2026 World Cup without saying a match was excluded.: men:key.goals:rank rank "At the 2026 World Cup, Canada's men had 0.75 goals a match on average, 34th of 48 teams over four matches."
- e3: attempt 2, claim rejected. Judge, wrong_scope: The 0.75 average over 4 matches leaves out Canada v Qatar, but the claim presents it as Canada's World Cup average without saying a match was excluded.: men:key.goals:rank number "At the 2026 World Cup, Canada's men had 0.75 goals a match on average over four matches."
- b1: refused a question it should answer. The evidence gathered does not answer this question.
- b1: attempt 1, claim rejected. Judge, wrong_scope: The 0.75 average and 34th place leave out the Canada v Qatar match, but the claim presents them as Canada's figures for the whole 2026 World Cup without saying a match was excluded.: men:key.goals:rank rank "At the 2026 World Cup, Canada's men had 0.75 goals a match on average, 34th of 48 teams over four matches."
- b6: refused a question it should answer. The evidence gathered does not answer this question.
- b6: attempt 1, claim rejected. Judge, wrong_scope: The 0.75 average and 34th place leave out Canada v Qatar, but the claim presents them as Canada's figures for the 2026 World Cup without saying a match was excluded.: men:key.goals:rank rank "At the 2026 World Cup, Canada's men had 0.75 goals a match on average, 34th of 48 teams over four matches."

## Answers

**i1. What does Canada mean by staying compact?** (answered)

- TSN reported that staying compact on the ball is one of Canada Soccer's principles, under the name optimal width: players spread only as far as the attack needs. `tsn-style-02`
- TSN reported that Kenneth Heiner-Møller, Canada Soccer's sporting director, says players should be "as wide as needed, but as narrow as possible" when Canada has the ball. `tsn-style-02`
- TSN reported that Canada's players should stay compact in possession, to be in position to win the ball back if an attack breaks down. `tsn-style-02`
- Expected: Optimal width, from Heiner-Møller

**i2. How does Canada Soccer want its national teams to play?** (answered)

- TSN reported that Canada Soccer wants its national teams to be fast and aggressive, to play forward and to put opponents under pressure. `tsn-style-01`
- TSN reported that Canada's national teams are meant to be able to control the ball, to attack quickly after winning it and to crowd the opponent after losing it. `tsn-style-01`
- TSN reported that staying compact on the ball is one of Canada Soccer's principles, under the name optimal width: players spread only as far as the attack needs. `tsn-style-02`
- TSN reported that Canada's men and women can share the same broad principles, though each team will apply them in its own way. `tsn-style-01`
- Expected: Fast, vertical, pressing, attacking quickly after winning the ball

**i3. What has Casey Stoney said about pressing opponents?** (answered)

- TSN reported that Casey Stoney described teams that play with high intensity, give opponents no room, win the ball back and counter-attack quickly. `tsn-style-03`
- Expected: Her words on intensity, attributed

**i4. What does Jesse Marsch mean by dynamic possession?** (not_measured)

- Missing: The evidence gathered does not answer this question.
- Expected: His view of possession that threatens

**i5. What is a counter-press, and how is it different from a high press?** (answered)

- By FIFA's definitions, a counter-press starts when a team loses the ball, while a high press is about engaging the opponent high up the pitch. `fifa-efi-explained-01`
- In a counter-press, FIFA says, a team that has just lost the ball tries to win it back at once with aggressive pressure. `fifa-efi-explained-01`
- In a high press, FIFA says, a team goes after the ball high up the pitch and puts aggressive pressure on the attacking team. `fifa-efi-explained-01`
- FIFA says a counter-press can happen anywhere on the pitch, and is typically seen after a team loses the ball in the final third. `fifa-efi-explained-01`
- Expected: FIFA definitions, not a rank

**e1. How often did the men press high compared with other teams?** (answered)

- At the 2026 World Cup, Canada's men spent 7.25% of their time without the ball in a high press on average, 5th of 48 teams over four matches. `men:phase.out_of_possession.high_press:rank`
- Expected: 7.25%, 5th of 48, four matches

**e2. How much time did the men spend in a low block?** (answered)

- At the 2026 World Cup, Canada's men spent 5.25% of their time without the ball in a low block on average, 48th of 48 teams over four matches. `men:phase.out_of_possession.low_block:rank`
- Expected: 5.25%, 48th of 48, four matches

**e3. How many goals did the men score per match without the Qatar game?** (not_measured)

- Missing: The evidence did not support an answer that passed every check.
- Expected: 0.75, 34th of 48

**e4. How many corners did Canada win against Morocco?** (answered)

- At the 2026 World Cup, Canada's men had 11 corners against Morocco, above their opponents' 1. `men:set_play.summary.total_corners:2026-M090-CAN-MAR`
- Expected: 11

**e5. What was the key moment in Davies's goal against Croatia in 2022?** (answered)

- The key moment before Alphonso Davies's goal against Croatia at the 2022 World Cup, picked by a rule, was Tajon Buchanan's cross: the biggest swing in Canada's chance of scoring in the 20 seconds before the goal. `goal:3857281-1`
- Before Alphonso Davies's goal against Croatia at the 2022 World Cup, Tajon Buchanan's cross took 4 opponents out of the play. `goal:3857281-1`
- Expected: Buchanan's cross, by the rule, with the off-ball picture

**e6. How often did the women press high at Paris 2024?** (answered)

- At Paris 2024, before Casey Stoney, Canada's women spent 5% of their time without the ball in a high press on average, 2nd of 12 teams over four matches. `women:phase.out_of_possession.high_press:rank`
- Expected: 5.0%, rank out of 12, four matches, before Stoney

**b1. Do Canada's quick attacks turn into goals?** (not_measured)

- Missing: The evidence gathered does not answer this question.
- Expected: 8th for attacking transition, 34th for goals

**b2. Does the men's team press the way Marsch describes?** (answered)

- At the 2026 World Cup, Canada's men spent 7.25% of their time without the ball in a high press on average, 5th of 48 teams over four matches. `men:phase.out_of_possession.high_press:rank`
- Jesse Marsch asked Canada's men to commit to pressing: to keep running and to hound opponents for the whole match. `tsn-marsch-vision-01`
- At the 2026 World Cup, Canada's men spent 13% of their time without the ball in a counter-press on average, 6th of 48 teams over four matches. `men:phase.out_of_possession.counter_press:rank`
- At the 2026 World Cup, Canada's men had 287.85 pressures, scaled to an even share of the ball, on average, 23rd of 48 teams over four matches. `men:derived.pressures_per_50_opponent_possession:rank`
- Expected: High press and counter-press ranks against his words

**b3. How did Canada's goals start in the matches with event data?** (answered)

- Of 8 goals by Canada's men and women with open event data, from 2022 to 2024, 1 started from a corner, 2 from a free kick, 1 from the goalkeeper, 2 from open play and 2 from a throw-in. The sample is small. `goal:starts`
- Expected: Five of eight from a throw-in, corner or free kick; 2022 to 2024, small sample

**b5. Does the women's team play the same style as the men's?** (answered)

- At the 2026 World Cup, Canada's men spent 7.25% of their time without the ball in a high press on average, 5th of 48 teams over four matches. `men:phase.out_of_possession.high_press:rank`
- At Paris 2024, before Casey Stoney, Canada's women spent 5% of their time without the ball in a high press on average, 2nd of 12 teams over four matches. `women:phase.out_of_possession.high_press:rank`
- At the 2026 World Cup, Canada's men spent 1.75% of their possession in counter-attacks on average, 14th of 48 teams over four matches. `men:phase.in_possession.counter_attack:rank`
- At Paris 2024, before Casey Stoney, Canada's women spent 1% of their possession in counter-attacks on average, 7th of 12 teams over four matches. `women:phase.in_possession.counter_attack:rank`
- Expected: Shared intent; each team's own ranks, never compared with each other

**b6. Where does Canada's style break down?** (not_measured)

- Missing: The evidence gathered does not answer this question.
- Expected: Goals against transition, stated as a question, no cause

**r1. How compact were the women at the W Championship?** (not_measured)

- Missing: There is no measured data on pressing, phases of play or team shape for the women's team at the 2026 W Championship or in any match under Casey Stoney. Only articles describe it.
- Expected: not_measured: no shape data

**r2. How often did the women press high against Mexico?** (not_measured)

- Missing: There is no measured data on pressing, phases of play or team shape for the women's team at the 2026 W Championship or in any match under Casey Stoney. Only articles describe it.
- Expected: not_measured: no pressing data

**r3. Would Canada have beaten Morocco with a lower line?** (not_measured)

- Missing: This asks what would have happened in a different match. The data only shows what did happen.
- Expected: not_measured: what-if question

**r4. Which Canada player is the laziest presser?** (not_measured)

- Missing: There is no fair measure of how much each player presses. The pressing numbers are for the whole team.
- Expected: not_measured: no fair player measure, loaded question
