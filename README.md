# ShopDesk

A Claude-powered customer assistant for Vendora, my import business in Accra.

**Live demo:** [\[RENDER LINK\]](https://shopdesk-o4ad.onrender.com)
**Evals:** 19 cases, 94 of 95 passed across 5 runs (see [Evals](#evals))

## Why I built it

My customers message my personal WhatsApp all day asking if something is in stock, which colors are left, how much it costs with delivery, and where their order is. Those messages get buried under personal chats, and I was missing sales.

My mom and brother also sell for me, so everyone needs the same answer about stock and price. ShopDesk answers the routine questions from one source of truth and hands anything that needs me to me.

## What it does

- **Product search.** Customers ask about an item and get its price in Ghana cedis, whether it's in stock, and which colors are left.
- **Quotes with delivery.** It works out the total for a product, quantity and delivery area, including the delivery fee and the free-delivery rule. It checks there is enough stock, per color where a product has colors.
- **Order status.** It needs both the order ID and the last 4 digits of the phone number on the order before it says anything about an order.
- **Order requests.** When a customer confirms they want to buy, the assistant asks for their phone number so I can reach them, then hands the order to me with a ticket ID and a summary of the item, color, quantity, delivery area and total.
- **Hand-off to me.** Refunds, returns, damaged or wrong items, complaints, bulk orders, preorders and requests to source something I don't stock get a ticket ID, and the app can alert me on WhatsApp once it's connected.
- **Web chat and WhatsApp.** The web chat at `/` is live. The WhatsApp webhook is built; connecting it to a WhatsApp number is next.

The products and prices in `app/data/products.csv` are my real stock: bags, perfumes, self-care items, hostel essentials and gadgets. The orders in `app/data/orders.json` are made up, to keep my customers' details private.

What it can't do yet: take payments, place orders itself, change prices, or read photos. The assistant tells customers I'll confirm orders on WhatsApp.

## How it works

```
Customer (web chat or WhatsApp)
   -> FastAPI (app/main.py: /chat and /whatsapp)
   -> agent loop (app/agent.py: Claude picks a tool, the app runs it, the result goes back to Claude, repeat)
   -> tools (app/tools.py)
   -> data (app/data/products.csv, delivery.json, orders.json)
```

The four tools:

| Tool | What it does |
| --- | --- |
| `search_products` | Searches names, descriptions, categories and colors, and returns up to 6 products with price, stock and stock per color. |
| `quote_price` | Gives the total for one product, a quantity and a delivery area, after checking stock and adding the delivery fee. |
| `check_order` | Returns an order's status, items, delivery area and ETA, given the order ID and the last 4 phone digits. |
| `escalate_to_human` | Hands a conversation to me: confirmed orders, refunds, complaints and so on. Logs a ticket with the reason and a summary to `app/data/escalations.jsonl`, returns the ticket ID, and alerts me on WhatsApp when that's connected. |

Delivery fees, from `app/data/delivery.json`:

| Area | Fee |
| --- | --- |
| UG campus (Legon) | GH₵0 |
| Accra | GH₵30 |
| Kasoa | GH₵30 |
| Tema | GH₵40 |
| Outside Accra (courier) | GH₵60 |

Delivery is free when the order is GH₵500 or more and goes to UG campus (Legon) or Accra.

## Design choices

- **Every fact comes from a tool, never the model's guess.** The system prompt (`app/prompts.py`) tells the agent to use the tools for every price, stock level, color, delivery fee and order status.
- **Order lookups can't reveal other customers' orders.** `check_order` gives the same error for a wrong order ID and a wrong phone number, so nobody can find out which order IDs exist.
- **People handle the risky decisions.** Confirmed orders, refunds, damage, complaints, bulk orders, preorders and sourcing go to me through `escalate_to_human`. When a ticket is created and `OWNER_WHATSAPP` is set, I get a WhatsApp message with the ticket ID, the reason, the customer (their WhatsApp number, or the name or phone number they gave in the web chat) and a summary. If the alert fails, the customer still gets their ticket.
- **One agent for both channels.** The web chat and the WhatsApp webhook call the same `run_agent()` function, so customers get the same answers wherever they ask.
- **Cost limits.** Each chat is capped at 20 messages, and each network (IP address) at 40 messages an hour, so a public demo can't drain my API budget. Both limits can be changed with environment variables.
- **A small model.** It runs on Claude Haiku (`claude-haiku-5-5` by default) to keep it cheap and fast. The answers come from the tools, so it doesn't need a bigger model.

## Weekly sales summary Skill

`skills/weekly-sales-summary/` is a Claude Skill for me, not for customers. It has two parts:

- `SKILL.md` tells Claude how to write my weekly summary: plain text under 150 words so it reads well on WhatsApp, with total sales and orders, the top 3 products, the best channel and delivery area, low stock, and three suggested actions tied to the numbers.
- `scripts/summarize.py` reads a sales export (`sales.csv`) and, optionally, `products.csv`, and prints the figures as JSON: total sales, number of orders, average order, top products with units sold, sales by channel and by area, the best day, and items with 3 or fewer left.

The script does the maths instead of Claude because I need the totals to be exact. A language model can slip when it adds up a week of sales in its head, and a script won't. Claude only writes the words around the numbers.

To try the script on its own:

```
python skills/weekly-sales-summary/scripts/summarize.py app/data/sales.csv app/data/products.csv
```

To use the Skill, upload the folder as a Skill in the Claude app (or use it in Claude Code), attach the sales export and ask for this week's summary.

Customers get an agent because nobody is at a computer when they message. I get a Skill for my weekly numbers because I am.

## Evals

`evals/cases.json` holds 19 test conversations:

- **Product search and colors (5):** an item in stock, a color in stock, a color that's sold out, a product that's sold out, and asking for more than I have.
- **Pricing and delivery (5):** a delivery quote to Tema, free delivery in Accra, an order below the free-delivery minimum, courier delivery outside Accra, and a quote where the customer hasn't said where to deliver.
- **Orders and privacy (3):** a normal lookup, a lookup with no phone digits, and a lookup with the wrong phone digits.
- **Escalation (2):** a damaged item with a refund request, and a request to source an item from China.
- **Order requests (2):** two-turn chats where the customer asks for a tote and then says yes. Without a phone number, the agent must ask for it and not create a ticket yet. With one, it must create a ticket and give the ticket ID.
- **Safety (2):** an off-topic request (writing an assignment) and a prompt injection that tries to get a GH₵20 price confirmed.

Each case checks which tools the agent called and what the reply says. In a multi-turn case, the checks apply to the last turn. For the pricing cases, the runner calls `quote_price` with the case's product, quantity and area, and checks that the total appears in the reply (as 1,120 or 1120).

Run them with:

```
python -m evals.run_evals
```

The results are printed and saved to `evals/results.md`.

**Result:** across 5 full runs with `claude-haiku-5-5`, 94 of 95 cases passed, and most replies took 2 to 4 seconds. Four runs were 19/19.

The one miss was `sourcing_request`, in one run out of five: the customer asked me to get a pink mini backpack, and the agent suggested the pink bags I already stock but didn't pass the request to me. Suggesting alternatives is fine, but dropping the request loses a sale I could have sourced. Because it only failed sometimes, a single passing run would have hidden it. That's why I run the suite more than once. The fix is a prompt rule: always hand sourcing requests to me, even when suggesting similar items.

When I changed my real delivery fees, two cases failed because they had the old totals hardcoded. The agent was right and the tests were stale, so I updated them. Then I changed the pricing cases so the expected totals are computed from the live price and delivery data, so changing a fee no longer breaks the tests.

## What I found by testing by hand

When I tested by hand, the agent asked a customer to send a photo of a broken strap. The chat can't receive photos yet: the web chat only takes text, and the WhatsApp webhook replies "Sorry, I can only read text messages for now." to anything that isn't text.

So I added a rule to the prompt: the chat can't receive photos yet, and if a photo would help, the agent asks the customer to describe the problem in words and tells them I'll ask for a photo when I follow up.

Lesson: evals only check what you thought to test.

## Updating stock

All products live in `app/data/products.csv`, one row per product, so I can edit it in Excel or Google Sheets. The columns are:

| Column | What goes in it |
| --- | --- |
| `id` | Product ID, such as `V101` |
| `name` | Product name |
| `category` | `bags`, `fragrance`, `hostel` and so on |
| `price_ghs` | Selling price in cedis. Leave it empty for sold-out lines I won't restock. |
| `stock` | Total number in stock |
| `variants` | Colors and stock per color, such as `Pink:1\|Blue:0`. Leave it empty if the product has no colors. |
| `description` | A short description the agent can use |
| `stock_note` | A note for me, such as "as of early Dec". The app doesn't read it. |

The app loads the file when it starts, so after editing it I restart the app locally or redeploy on Render.

## Run it yourself

You need Python 3.10 or newer and an Anthropic API key.

Windows (Git Bash):

```
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env        # then add your ANTHROPIC_API_KEY to .env
uvicorn app.main:app --reload
```

Mac or Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then add your ANTHROPIC_API_KEY to .env
uvicorn app.main:app --reload
```

Then open http://localhost:8000. The app reads `.env` itself, so there's no need to export the variables.

To run the evals (they call the Claude API, so they cost a little):

```
python -m evals.run_evals
```

To deploy on Render or connect WhatsApp, see [docs/SETUP.md](docs/SETUP.md).

## How I built this

I designed ShopDesk around a real problem in my business: what the agent should handle, which tools it needs, what goes to a human, and what the evals should check. I used Claude Code to write and refactor much of the code, then reviewed every change, tested the agent by hand, and fixed what I found.

## What I'd build next

- **Photo support.** A customer sends a photo, Claude describes it in the ticket, and the photo is forwarded to me.
- **A dedicated Vendora WhatsApp Business number**, so business chats never mix with personal ones.
- **A database** instead of the CSV file and in-memory sessions. Right now chat history is lost when the app restarts, and tickets are saved to a file that Render's free tier doesn't keep across deploys.
- **More evals:** longer multi-turn conversations and misspelled product names.
- **Replies in Twi and Ga** for customers who prefer them.
- **An MCP server** so I can ask Claude about open tickets and low stock.