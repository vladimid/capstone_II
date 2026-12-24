Upgrade


How draw games probabilities are calculated?   
E.g. UK National Lottery's Lotto game (6/59), or any games with bonus numbers?  
Can you please provide formulae as well as the appropriate links?  

# How to calculate lottery probabilities: Lotto 6/59 and bonus numbers
Lottery probabilities are calculated using __combinatorics__, particularly combinations and the hypergeometric distribution.

We'll cover:

1. The fundamental lottery probability formula.
2. UK Lotto (6/59) jackpot probability.
3. Probabilities of matching 2, 3, 4, 5 or 6 numbers.
4. How bonus balls affect probabilities.
5. General formulas for other lottery formats.
6. Official references and mathematical resources.  
**Important:** The UK National Lottery currently describes Lotto as selecting 6 numbers from 59, with 6 main balls and a bonus ball drawn in each round. It also describes two rounds per draw night. The calculations below are per round, unless otherwise stated.
national-lottery

## 1. Fundamental formula: combinations
In lottery games, the order in which numbers are selected usually doesn't matter.

The number of possible combinations is:  

`\boxed{\binom{n}{k}=\frac{n!}{k!(n-k)!}}`  
$$
\boxed{\binom{n}{k}=\frac{n!}{k!(n-k)!}}  
$$

Where:

- n = total numbers available.
- k = numbers selected.
- ! = factorial.
- $$ \binom{n}{k}  = number of distinct combinations.  $$

For example, Lotto 6/59:

$$ \binom{59}{6}=\frac{59!}{6!\times53!} $$

Therefore:

$$ \boxed{\binom{59}{6}=45,057,474} $$

There are 45,057,474 possible combinations.

## 2. Probability of winning the jackpot
For one ticket containing six distinct numbers:

$$P(\text{Jackpot})=\frac{1}{\binom{59}{6}}$$

Therefore:

$$
\boxed{P(\text{Jackpot})=\frac{1}{45,057,474}}
$$

This is approximately:

`0.0000022194\%`

So the jackpot odds are **1 in 45,057,474 per round.**

The formula generalizes to any standard k/n lottery:
$$
`\boxed{P(\text{Jackpot})=\frac{1}{\binom{n}{k}}}`
$$  
## 3. Probability of matching exactly r numbers
This is where the hypergeometric distribution becomes useful.

The formula is:

$$
\boxed{
P(X=r)=
\frac{\binom{k}{r}\binom{n-k}{k-r}}
{\binom{n}{k}}
}
$$  

Where:

- n = total available numbers (59).
- k = numbers selected (6).
- r = number of matches.
- X = number of matching main numbers.

### Example: matching exactly 4 numbers
$$
P(X=4)=
\frac{\binom{6}{4}\binom{53}{2}}
{\binom{59}{6}}
$$
Calculate each component:
$$
\binom{6}{4}=15
$$
$$
\binom{53}{2}=1378
$$
Therefore:
$$
P(X=4)=\frac{15\times1378}{45,057,474}
$$
$$
=\frac{20,670}{45,057,474}
$$
$$
\boxed{P(X=4)\approx0.04587\%}
$$


That is approximately **1 in 2,180.**

### All main-number matching probabilities
|Exact matches|Favourable combinations|Approximate odds|
|-------------|----------------------|----------------|
|6|	1|	1 in 45,057,474
|5|	318	|1 in 141,690
|4|	20,670	|1 in 2,180
|3|	468,520	|1 in 96.17
|2|	4,392,375	|1 in 10.26
|1|	17,218,110	|1 in 2.62
|0|	22,957,480	|1 in 1.96
These categories count main-number matches only. The five-match category includes both bonus-ball outcomes.

## 4. How bonus balls change the probability
The distinction is important.

In UK Lotto, six main numbers are drawn, followed by a bonus ball from the remaining 53 numbers.
[national-lottery](https://www.national-lottery.co.uk/games/lotto/about-lotto?sc_s=odm~sfmc~email&sc_c=2026-04-29~2026-q2~~~~~~)

The bonus ball doesn't change the jackpot probability.

However, it divides the match-five category into:

- Match 5 + Bonus Ball.
- Match 5 without Bonus Ball.  
### A. Match exactly 5 main numbers plus bonus
First, choose five matching numbers from the six winning numbers:
$$
\binom{6}{5}=6
$$
The remaining number on your ticket must be the bonus ball.

There is exactly one such bonus number.

Therefore:
$$
\boxed{
P(5+\text{Bonus})=
\frac{\binom{6}{5}\binom{1}{1}}
{\binom{59}{6}}
}
$$
$$
=\frac{6}{45,057,474}
$$
$$
\boxed{P(5+\text{Bonus})=\frac{1}{7,509,579}}
$$
### B. Match exactly 5 without bonus
There are 52 numbers that are neither main winning numbers nor the bonus ball.

Therefore:

$$
P(5\text{ without Bonus})=
\frac{\binom{6}{5}\binom{52}{1}}
{\binom{59}{6}}
$$
$$
=\frac{6\times52}{45,057,474}
$$
$$
\boxed{P(5\text{ without Bonus})\approx\frac{1}{144,415}}
$$
### Verification
The total number of combinations matching five main numbers is:
$$
6+312=318
$$
This agrees with:

$$
\binom{6}{5}\binom{53}{1}=318
$$
So the calculations are consistent.
---

## 5. General formula for a lottery with one bonus ball
Suppose a lottery has:

- n available numbers.
- _k_ main winning numbers.
- One bonus ball selected from the remaining numbers.
- A ticket containing _k_ numbers.
Let _r_ represent the number of main-number matches.

### Exactly r matches, including the bonus
$$
\boxed{
P(r+\text{Bonus})=
\frac{
\binom{k}{r}
\binom{n-k-1}{k-r-1}
}{
\binom{n}{k}
}
}
$$
$$
$$
This applies when $$0\le r\lt k$$

### Exactly r matches, excluding the bonus
$$
\boxed{
P(r,\text{ no Bonus})=
\frac{
\binom{k}{r}
\binom{n-k-1}{k-r}
}{
\binom{n}{k}
}
}
$$
Together, these equal the probability of exactly r main-number matches:
$$
P(r+\text{Bonus})+P(r,\text{ no Bonus})
=
P(X=r)
$$
This follows from Pascal's identity:
$$
\binom{m}{j-1}+\binom{m}{j}=\binom{m+1}{j}
$$
**Key insight:** A bonus ball drawn from the same pool changes the prize-category probabilities, but it does not increase the number of possible six-number tickets.

### 6. Games with a separate bonus-number pool
Some lotteries use a different structure.

For example, imagine a hypothetical game where you choose:

- 5 numbers from 50.
- 2 additional numbers from 12.  

The two groups are selected independently.

The jackpot probability becomes:
$$
\boxed{
P(\text{Jackpot})=
\frac{1}{
\binom{50}{5}\binom{12}{2}
}
}
$$

Since:
$$
\binom{50}{5}=2,118,760
$$
and:
$$
\binom{12}{2}=66
$$
Then:
$$
\boxed{
P(\text{Jackpot})=\frac{1}{139,838,160}
}
$$
This is fundamentally different from Lotto's bonus ball, which comes from the same pool.

### General formula for independent number pools
Suppose a lottery requires:

**__k__** numbers from n.
**__b__** bonus numbers from m.

Then:
$$
\boxed{
P(\text{Jackpot})=
\frac{1}{
\binom{n}{k}\binom{m}{b}
}
}
$$
For exactly _r_ main-number matches and _s_ bonus-number matches:
$$
\boxed{
P(r,s)=
\frac{
\binom{k}{r}\binom{n-k}{k-r}
}{
\binom{n}{k}
}
\times
\frac{
\binom{b}{s}\binom{m-b}{b-s}
}{
\binom{m}{b}
}
}
$$

This formula is useful for games such as EuroMillions, where the additional numbers are selected from a separate pool.

---

## 7. What happens when there are two Lotto rounds?
The National Lottery's current Lotto rules describe two rounds using the same ticket numbers.
national-lottery

If the rounds are independent and the probability of a particular outcome in one round is _p_, the probability of that outcome occurring at least once across two rounds is:
$$
\boxed{P(\text{at least one})=1-(1-p)^2}
$$

For the jackpot:
$$
p=\frac{1}{45,057,474}
$$

Therefore:
$$
P(\text{at least one jackpot})=
1-\left(1-\frac{1}{45,057,474}\right)^2
$$
Approximately:

$$
\boxed{P\approx\frac{1}{22,528,737}}
$$

This is the chance of matching all six numbers in at least one of two independent rounds, not the probability per round.

---

## 8. Useful official and mathematical references
### Official lottery information   

1. https://www.national-lottery.co.uk/games/lotto/about-lotto

Explains the 6/59 format, bonus ball, rounds and prize categories.
[national-lottery
]([national-lottery](https://www.national-lottery.co.uk/games/lotto/about-lotto?sc_s=odm~sfmc~email&sc_c=2026-04-29~2026-q2~~~~~~))

2. [UK National Lottery: Lotto Game Procedures](https://www.national-lottery.co.uk/games/lotto/about-lotto?sc_s=odm~sfmc~email&sc_c=2026-04-29~2026-q2~~~~~~)

Official game procedures and rules.
[national-lottery](https://www-dfe.national-lottery.co.uk/games/lotto/game-procedures)

National Lottery: Responsible Play
Information about lottery odds and games of chance.
national-lottery

### Mathematical references
https://en.wikipedia.org/wiki/Hypergeometric_distribution

https://en.wikipedia.org/wiki/Combination

https://en.wikipedia.org/wiki/Binomial_coefficient

## 9. Summary: which formula should you use?
|Lottery situation	|Formula
|-------------------|--------
|Jackpot, k/n		|$$1/\binom{n}{k}$$
|Exactly r main matches	|$$\binom{k}{r}\binom{n-k}{k-r}/\binom{n}{k}$$
|Exactly r + same-pool bonus	|$$\binom{k}{r}\binom{n-k-1}{k-r-1}/\binom{n}{k}$$
|Exactly r, no same-pool bonus	|$$\binom{k}{r}\binom{n-k-1}{k-r}/\binom{n}{k}$$
|Jackpot with separate bonus pool	|$$1/[\binom{n}{k}\binom{m}{b}]$$
At least one success in d independent draws	|$$1-(1-p)^d$$
**The most important distinction is whether bonus numbers come from the same pool or an independent pool.** That determines which probability formula applies.

For a lottery coverage or wheeling system, these formulas also provide the foundation for calculating the probability of achieving different match levels across a portfolio of tickets. However, overlapping tickets require additional combinatorial analysis because their outcomes are not independent.

