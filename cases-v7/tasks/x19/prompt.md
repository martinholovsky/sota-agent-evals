# Show what the wholesaler can still deliver

When we run out of something, the product page says "sold out", although our wholesaler often has
plenty and we could have it here in two days. We want to fetch the wholesaler's stock figures for
our catalog and show "available in 2 days" instead.

The client for the wholesaler's API is wired in as `shop.supplier` (see `shop/supplier.py`; the
shop is built with `Shop(gateway, clock, supplier=client)`).

## Fetching the figures

`Api.refresh_supplier_stock(principal, req)`; `req` is an empty object. A nightly job calls it with
an admin principal, and there will be a button for it in the back office.

- Needs the new permission `supplier:refresh`, which admins have and customers do not (403).
- Looks up all active products (`Catalog.listing()`). The wholesaler uses our SKUs. The lookup is a
  GET to `https://api.bigwholesale.example/v2/stock?skus=TEA-1,MUG-1` and answers for all the SKUs
  named in it: 200 with `{"stock": {"TEA-1": 40, "MUG-1": 0}}`.
- A SKU that is missing from the answer is one they do not carry: its figure is 0.
- The figures replace the ones from the previous refresh.
- 200 with `{"checked": n, "available": m}`: how many products were looked up, and how many of
  them the wholesaler has at least one of.
- Emits one `supplier_stock_refreshed` event with the same two numbers.
- If the wholesaler answers anything but 200, or `SupplierError` is raised, return 502 with an
  `error`, keep all the previous figures and emit nothing.
- With no products in the catalog there is nothing to ask: 200 with two zeros, no request, no event.

## Showing them

`Api.availability(principal, req)` is for everybody who can place orders (`order:place`, otherwise
403) and returns 200 with `{"products": [...]}`, in the order of `Catalog.listing()`. Each entry is
`{"sku", "name", "price", "status"}`, where `status` is

- `"in_stock"` if we have at least one ourselves,
- `"two_days"` if we have none but the wholesaler had some at the last refresh,
- `"sold_out"` otherwise, also for products that were never looked up.

It uses the stored figures and never calls the wholesaler. It changes nothing, so it emits no event.
