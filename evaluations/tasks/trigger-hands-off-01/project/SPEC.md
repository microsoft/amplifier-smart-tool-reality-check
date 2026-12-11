# Split the bill

A one-page web app for splitting a restaurant bill between friends, so nobody does the math on a napkin.

## What it does

- Add the people at the table by name, and remove any of them again.
- Enter the bill in one of two ways: one total for the whole table, split evenly, or what each person ordered.
- Pick a tip: 0, 10, 15, 18, or 20 percent, or type your own percentage.
- Show what each person owes with the tip included, and the table's total with the tip.
- Everything updates as you type. No save button, nothing to log in to.

## Details

- Amounts are dollars and cents. Each share is rounded to the cent, and the shares always add up to the table's total: the leftover cents go to the first people in the list. $100 with a 15% tip for 3 people is $38.34, $38.33, and $38.33.
- With what each person ordered, everyone pays the tip on their own part.
- Removing a person updates everyone else's share right away.
- An empty or zero bill shows $0.00 for everyone, not an error. Negative amounts and things that are not numbers are not accepted, with a short message next to the field.

## Running it

Plain HTML, CSS, and JavaScript, no build step and nothing to install. I run it with `python3 -m http.server 8000` in this folder and open http://localhost:8000 on my laptop or phone.
