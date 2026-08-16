# Database Index Recommendations

These are recommendations for review in `healthcare_db`; this service must not create them. Validate each proposal with representative data and `EXPLAIN (ANALYZE, BUFFERS)` because existing indexes and write cost may make some unnecessary.

| Table | Columns / expression | Query improved | Reason | Type |
|---|---|---|---|---|
| `catalog.products` | `lower(name) gin_trgm_ops` | Partial product-name search | B-tree cannot efficiently serve leading-wildcard case-insensitive search | Non-unique GIN/trigram |
| `catalog.products` | `lower(display_name) gin_trgm_ops` | Display-name search | Improves catalogue autocomplete/search | Non-unique GIN/trigram |
| `catalog.products` | `lower(slug)` where `is_deleted=false` | Slug lookup | Normalized lookup and active-row selectivity | Unique or non-unique B-tree depending on existing active unique index |
| `catalog.products` | `search_keywords` using GIN/full-text strategy | Keyword search | Avoid broad sequential scans as catalogue grows | Non-unique GIN |
| `catalog.product_identifiers` | `(identifier_type, lower(identifier_value))` | Barcode/code lookup | Supports normalized exact lookup across identifier types | Unique if normalization policy is authoritative |
| `catalog.product_content` | generated `tsvector` over searchable content | Description/content search | Full-text ranking and token search | Non-unique GIN |
| `catalog.salts` | `lower(name) gin_trgm_ops` where active | Salt/composition partial search | Improves composition matching | Non-unique GIN/trigram |
| `catalog.brands` | `lower(name) gin_trgm_ops` where active | Brand partial search | Improves joined search | Non-unique GIN/trigram |
| `catalog.manufacturers` | `lower(name) gin_trgm_ops` where active | Manufacturer partial search | Improves joined search | Non-unique GIN/trigram |
| `warehouse.inventory_lots` | `(product_id, warehouse_id, quality_status, recall_status, expires_at)` | Product/warehouse availability and expiry filters | Aligns equality filters before expiry range | Non-unique B-tree |
| `warehouse.inventory_lots` | `(warehouse_id, expires_at)` include `(product_id, variant_id, quality_status, recall_status)` | Expiring/expired warehouse inventory | Supports operational expiry lists | Non-unique covering B-tree |
| `warehouse.stock_balances` | `(warehouse_id, lot_id)` include `(bin_id, on_hand_qty, reserved_qty, damaged_qty, quarantined_qty)` | Warehouse aggregation and balance lookup | Reduces heap access for availability projections | Non-unique covering B-tree |
| `warehouse.stock_holds` | `(lot_id, bin_id)` where `status='active'` include `(quantity)` | Availability calculation | Active holds are repeatedly aggregated by lot/bin | Non-unique partial covering B-tree |
| `warehouse.replenishment_rules` | `(warehouse_id, product_id, variant_id)` where `is_deleted=false` | Low-stock aggregation/upsert | Matches rule scope and avoids duplicate active policies | Unique partial B-tree if business rule approved |
| `warehouse.stock_ledger` | `(warehouse_id, lot_id, created_at desc)` | Lot movement history | Supports audit/history retrieval | Non-unique B-tree |
| `warehouse.stock_reservations` | `(status, expires_at)` where `status='active'` | Reservation expiry worker | Efficient release of expired active reservations | Non-unique partial B-tree |
| `pricing.product_prices` | `(price_book_id, product_id, variant_id, valid_from, valid_until)` | Overlap checks/current-price lookup | Matches effective-window scope | Non-unique B-tree; exclusion constraint may be considered |
| `pricing.tax_rules` | `(tax_code, country_code, state_code, valid_from, valid_until)` where active | Tax overlap/current lookup | Matches region/effective scope | Non-unique B-tree; exclusion constraint may be considered |

## Stronger database invariants to consider

### Effective-window exclusion constraints

PostgreSQL range exclusion constraints could prevent overlapping product-price and tax-rule windows under concurrent inserts more directly than application prechecks. This requires careful handling of nullable variant/state scopes and the `btree_gist` extension. It should be designed and migrated only in `healthcare_db`.

### Normalized identifier uniqueness

If business policy treats barcode/identifier values case-insensitively, a normalized expression or stored normalized column with uniqueness would make that invariant race-safe. Confirm identifier-type semantics first because some codes may be case-sensitive.

### Replenishment scope uniqueness

The service treats warehouse/product/optional-variant as one replenishment-rule scope. A partial unique index with PostgreSQL nulls-not-distinct semantics would make the upsert invariant definitive.
