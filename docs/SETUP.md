# ShopDesk setup

How to deploy ShopDesk on Render and connect it to WhatsApp. To run it on your own computer, see [Run it yourself](../README.md#run-it-yourself) in the README.

## Deploy on Render

1. Push this repo to GitHub.
2. On Render, choose **New > Blueprint** and pick the repo. Render reads `render.yaml`, which sets up a free Python web service with a health check at `/health`.
3. Fill in the secret values Render asks for (the ones marked `sync: false` in `render.yaml`). Only `ANTHROPIC_API_KEY` is required. The WhatsApp ones can stay empty if you only want the web chat.
4. Deploy, then open the service's URL.

Environment variables:

| Variable | What it's for | Default |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Your Claude API key. Required. | none |
| `MODEL` | The Claude model the agent uses | `claude-haiku-5-5` |
| `MAX_MESSAGES_PER_SESSION` | Messages allowed in one chat | `20` |
| `MAX_MESSAGES_PER_IP_PER_HOUR` | Messages allowed from one network per hour | `40` |
| `WHATSAPP_VERIFY_TOKEN` | Any secret string; Meta sends it back when you register the webhook | none |
| `WHATSAPP_TOKEN` | Access token from the Meta app, used to send WhatsApp messages | none |
| `WHATSAPP_PHONE_NUMBER_ID` | The ID of the WhatsApp number that sends messages | none |
| `GRAPH_API_VERSION` | Meta Graph API version | `v21.0` |
| `OWNER_WHATSAPP` | My WhatsApp number, digits only with country code (such as 233241234567). Ticket alerts go here. | none (no alerts) |

`MAX_MESSAGES_PER_SESSION`, `MAX_MESSAGES_PER_IP_PER_HOUR` and `GRAPH_API_VERSION` aren't in `render.yaml` because the defaults are fine. Add them in Render's environment settings to change them.

Set a monthly spend limit in the Anthropic Console, so a busy or abused demo can't run up a large bill.

## WhatsApp setup

1. Create an app at developers.facebook.com and add the WhatsApp product. Meta gives you a free test number.
2. Add the phones you want to test with as recipients of the test number. If you set `OWNER_WHATSAPP`, add that number too, or the ticket alerts won't arrive.
3. Copy the temporary access token and the phone number ID into `WHATSAPP_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` on Render, and pick any string for `WHATSAPP_VERIFY_TOKEN`.
4. In WhatsApp > Configuration, set the webhook URL to `https://<app>.onrender.com/whatsapp`, enter the same verify token, and subscribe to the `messages` field.

Limits:

- The test number can only message up to 5 recipients that you've added.
- The temporary access token expires every 24 hours, so it has to be replaced on Render each day.
- Render's free tier sleeps when nobody has used the app for a while, so the first message after a quiet spell can take about a minute to answer.

Because of these limits, reviewers should use the web chat at the live demo link.
