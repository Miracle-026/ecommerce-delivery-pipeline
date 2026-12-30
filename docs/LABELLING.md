# Labelling guidelines

Written on 29 December 2026, before any review was labelled. Each review gets **one** label: what the
review is mainly about.

| Key | Label | Use it when | Invented example |
| --- | --- | --- | --- |
| 1 | **Late or not received** | The whole order is late, never came, was sold without stock, or shows as delivered when it was not | "Three weeks and still nothing" |
| 2 | **Damaged or faulty** | It arrived broken, scratched, dirty or used, or it does not work | "The lamp does not turn on" |
| 3 | **Wrong or missing item** | A different product, colour, size or model from the one ordered, or part of the order is missing | "I bought three and got two" |
| 4 | **Not as described** | The right item, but worse than or different from the advert: poor quality, looks different, not genuine | "The fabric is much thinner than in the photo" |
| 5 | **Service problem** | The parcel is not the main issue: no reply, refund, return, cancellation, invoice, shipping price, having to collect it | "Nobody answers about my refund" |
| 6 | **Praise** | Happy, or simply fine, with no real complaint. Includes "ok" and "arrived early" | "All good, thanks" |
| 7 | **Other** | Neutral, unclear or empty of meaning, or a complaint that fits nothing above | "Have not tried it yet" |

## When it is not clear

1. **A real complaint beats praise.** "Lovely watch, but it came two weeks late" is *late*. If the writer
   mentions a small flaw and is clearly happy, it is *praise*.
2. **Several complaints: choose the one the writer cares about most.** If they weigh the same, take the one
   higher in the table.
3. **Label the cause, not the anger that followed.** "It never came and nobody answers" is *late*, not
   *service*.
4. **Part of the order missing is *wrong or missing item*,** even if the writer calls it "not delivered".
5. **Label only what the words say.** Do not guess the star rating. It is hidden on purpose, because the
   classifiers do not see it either.
6. **Still torn between two?** Choose the better one and tick **Not sure**. Those reviews are counted
   separately in the results.

Change a rule only before you start, or go back and relabel the reviews it affects.

## How the reviews were chosen

- 400 reviews, drawn at random within each star rating. Low ratings are drawn more often than they occur
  (55% have 1 or 2 stars, against 27% of all comments), because complaints are the subject. So the shares of
  each label in this sample are **not** the shares in all reviews.
- Half are the **development set**, for training the simple classifier and improving the prompt. Half are
  the **locked test set**, scored once at the end. The page does not say which is which.
- Every block of 20 has the same mix, so you can stop at 300.
- 50 of the first 300 come back a week later without your first answers. How often you agree with yourself
  shows how clear the labels are, and it is a rough ceiling for any classifier.

## The translations

The reviews are in Portuguese. The English beside each one was written by Claude, a different tool from the
classifier being tested (Gemini), as the PRD asks. It can contain mistakes, and a label based on it inherits
them. Olist replaced shop names with names such as "lannister", "baratheon" and "targaryen".

The labels are the author's own. No label was suggested by an AI model.
