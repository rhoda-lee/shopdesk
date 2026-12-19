---
name: weekly-sales-summary
description: Write a shop owner's weekly sales summary from a sales export (sales.csv), with totals in Ghana cedis, top products, channel and area splits, low stock and suggested actions. Use when the user asks for a weekly sales summary, sales report or "how did we do this week".
---

# Weekly sales summary

Turn Vendora's weekly sales export into a short summary Rhoda can read on their phone or forward on WhatsApp.

## Steps

1. Find the sales file the user gave (a CSV with columns: date, order_id, product_id, product_name, qty, unit_price_ghs, total_ghs, channel, delivery_area). If there is a products file (products.csv), use it too for stock levels.
2. Run the script to get every number. Never add up sales yourself:
   `python scripts/summarize.py <sales.csv> [products.csv]`
3. Write the summary from the script's output, using only its numbers.

## Format

Plain text, no tables or headings, under 150 words, so it reads well on WhatsApp:

- First line: the period, total sales as GH₵ with commas (GH₵4,425) and the number of orders.
- Top 3 products by sales, each with units sold.
- Which channel and which delivery area brought in the most.
- Low stock: items with 3 or fewer left, or "Stock is fine" if none.
- Three short suggested actions for next week, each tied to a number above (for example, restock a top seller that is low on stock).

## Rules

- If the file is missing columns or has no rows, say what is missing instead of guessing.
- Don't invent comparisons with earlier weeks unless the user gives an earlier file.
