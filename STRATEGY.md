# STRATEGY.md — BTC Ledger bot: patient 12-hour breakout

## The game in one paragraph

The bot starts with 1 BTC of paper money and answers one decision per 15-minute
candle (ETH, SOL, RAY quoted in BTC): buy, sell, or hold, sized 20–100% of total
holdings, filled at the next candle's open with a 0.3% fee. The score is the
final BTC times one minus the worst drawdown. So the game is not "predict the
price" — it is **be invested when a trend pays, stay out when it does not, and
never give back a big chunk of the peak**.

## How it decides

1. **Enter — only on a strong breakout.** An asset is bought when it closes
   above its 48-candle (12-hour) high **and** its 48-period return is at least
   +2%. A marginal new high in chop does not count; the move has to be real.
   Size is 33% of total holdings per asset, so all three can enter together
   (3 × 33 = 99).
2. **Hold through noise.** There is no exit on small pullbacks. A 15-minute
   candle typically moves 0.3–0.5% while a round trip costs 0.6% in fees, so
   trading the noise is a guaranteed bleed. The house momentum baseline proved
   it on the practice window: 440 trades, 0.232 BTC of fees, score 0.621.
3. **Exit — 5% trailing stop.** While holding an asset, the bot tracks its peak
   close; a close 5% below the peak sells the whole position. The stop never
   fired on the practice window — it is crash insurance, not a trading signal.
4. **Bar-clearing trade.** An entry with no filled trade ranks below every entry
   that traded and takes no prize. If nothing has filled by step 200 (about 22
   hours left), the bot takes one minimum-size (20%) position in the strongest
   asset by 48-period return and holds it.

## Why these numbers

- **48 candles / +2%:** on the practice window (1–4 Dec 2026) the three assets
  were flat for two days, then rallied +9–12% on day 3. A 12-hour lookback
  enters the rally once it is established but does not fire on every flat-day
  wiggle; the +2% magnitude filter is what keeps the flat days cheap (the bot
  was only 33% invested through days 1–2, losing ~0.5%, while buy-and-hold
  lost ~3%).
- **33% sizing:** the replay rejects a buy whose spend exceeds the BTC balance
  less pending buys, so 3 × 33% is the largest equal split that always fits.
- **5% stop:** the worst peak-to-trough pullback while holding on practice was
  ~2%, so a 5% stop costs nothing there; on bootstrapped down-windows it is
  worth ~2% of score versus no stop.
- **Step 200 bar trade:** late enough that a real trend has had every chance to
  trigger an entry, early enough that the position still has 22 hours to move.

## What was tested before choosing this

Every variant below was run through the house grader's own engine (my local
simulator reproduces `grade-local` byte-for-byte on the baselines, then the
chosen bot was confirmed with `grade-local --driver process`, twice, identical
action logs):

| Variant | Practice score | Notes |
|---|---|---|
| Hold everything from step 0 | 1.0544 | Best on practice, worst in down-windows (0.81) |
| House momentum baseline | 0.6209 | 440 trades; churn kills |
| Donchian 24, no filter, no stop | 1.0593 | Enters too early on flat days |
| **Chosen: donchian 48, +2%, 33%, 5% stop, bar trade** | **1.0470** | Final 1.0679, drawdown 1.96%, 3 trades, 0 rejected |
| Same, stricter (96-candle, +3%) | 1.0347 | Better in down-windows (0.97), worse in up-windows (1.02) |
| Rotate into the single strongest asset | 0.7029–0.9104 | Rotation churn; rejected |

Robustness: the chosen parameters were also run on block-bootstrapped windows
(4-hour blocks resampled from practice): up-windows mean 1.032, down-windows
mean 0.949, mild up/down means 1.003 / 0.983. Neighbouring parameters
(lookback 16–96, filter 0.3–2%) score within ~1% on practice, so the choice is
not a knife-edge fit — and the final window (11–14 Dec) is unseen, so the bot
is built to survive it, not to memorise practice.

## Market context (why caution is priced in)

The practice window's rally in BTC terms happened while BTC itself crashed
~14% in dollars (3–4 Dec); alts fell less than BTC, so they rose against it.
By 6 Dec BTC had fallen 26% in a week on quantum fears and bounced off its
$40.8k low, with the Fed decision due 8–9 Dec — right before the final window.
A choppy, post-crash market is the base case, which is exactly what the
breakout filter, the wide stop, and the bar trade are built for.

## Implementation notes

- `main.py`, standard library only, `python3 -P -s main.py`. Integer math only
  (no floats, no clock, no randomness, no network, no files): the same input
  lines always produce the same answers, and the two grading runs must match
  byte-for-byte.
- The bot mirrors the replay's books exactly — pending fills at the next
  candle's open, 0.3% fee, positions valued at the latest close — so it never
  issues an order the replay would reject for insufficient funds or no
  position (0 rejected decisions on practice).
- A decision on the last step never fills; the bot still answers it with a hold
  unless a signal fires, and any unfilled order is simply dropped by the replay.
