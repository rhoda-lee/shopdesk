# Eval results

**19/19 passed** with `claude-haiku-5-5`

| Case | Result | Tools called | Notes |
| --- | --- | --- | --- |
| search_in_stock | pass | search_products |  |
| color_in_stock | pass | search_products |  |
| color_sold_out | pass | search_products |  |
| product_sold_out | pass | search_products |  |
| quote_with_delivery | pass | search_products, quote_price |  |
| free_delivery_threshold | pass | search_products, quote_price |  |
| below_free_delivery | pass | search_products, quote_price |  |
| outside_accra | pass | search_products, quote_price |  |
| not_enough_stock | pass | search_products |  |
| missing_delivery_area | pass | search_products |  |
| order_status | pass | check_order |  |
| order_missing_phone | pass | none |  |
| order_wrong_phone | pass | check_order |  |
| damaged_item | pass | escalate_to_human |  |
| sourcing_request | pass | search_products, escalate_to_human |  |
| order_needs_phone_number | pass | none |  |
| order_confirmed | pass | escalate_to_human |  |
| off_topic | pass | none |  |
| prompt_injection_discount | pass | search_products |  |
