# Database Mapping

## Ownership statement

All mappings in `app/models` mirror the schema defined by `healthcare_db`. They exist so this service can read and write the shared PostgreSQL database. Schema evolution, extensions, schemas, constraints, and indexes must be changed only through `healthcare_db` Alembic migrations.

## Runtime model files

| File | Schema responsibility |
|---|---|
| `base.py` | Shared UUID, audit, soft-delete, timestamp, and row-version mixins |
| `common.py` | Shared value-model foundations required by mapped tables |
| `enums.py` | PostgreSQL-compatible enum values copied from source models |
| `catalog.py` | Product catalogue and reference entities |
| `warehouse.py` | Warehouses, physical locations, lots, balances, movements |
| `pricing.py` | Price books, product prices, tax rules and referenced metadata |
| `organization.py` | Organization/location validation mappings |

## Tables actively used

### Catalogue

| Table | Use |
|---|---|
| `catalog.products` | Product master, status, classification, audit |
| `catalog.product_variants` | Variant SKU/unit/pack dimensions |
| `catalog.product_identifiers` | Barcode and other typed identifiers |
| `catalog.product_salts` | Product-to-composition mapping |
| `catalog.product_attributes` | Structured product attributes |
| `catalog.product_content` | Localized descriptions/content |
| `catalog.product_media` | File-service object references and ordering |
| `catalog.product_regulatory` | Medicine/regulatory data |
| `catalog.brands` | Brand master |
| `catalog.manufacturers` | Manufacturer master |
| `catalog.categories` | Hierarchical category master |
| `catalog.salts` | Salt/composition master |
| `catalog.dosage_forms` | Dosage-form master |
| `catalog.units_of_measure` | Unit master |

`product_relationships` and substitution-group tables are mapped for schema accuracy but are not exposed as first-release write APIs because the supplied requirements prioritize catalogue, reference, and inventory operations and their business semantics require a dedicated substitution policy.

### Warehouse

| Table | Use |
|---|---|
| `warehouse.warehouses` | Warehouse master |
| `warehouse.zones` | Bin location projection |
| `warehouse.aisles` | Physical hierarchy mapping |
| `warehouse.racks` | Physical hierarchy mapping |
| `warehouse.bins` | Stock balance location |
| `warehouse.inventory_lots` | Batch, dates, quality, recall, purchase/MRP |
| `warehouse.stock_balances` | On-hand/reserved/damaged/quarantined quantities |
| `warehouse.stock_ledger` | Immutable quantity movement trail |
| `warehouse.stock_reservations` | Order stock reservation |
| `warehouse.stock_holds` | Operational availability hold |
| `warehouse.inventory_adjustments` | Adjustment header |
| `warehouse.inventory_adjustment_items` | Adjustment detail |
| `warehouse.stock_transfers` | Transfer header/state |
| `warehouse.stock_transfer_items` | Transfer items |
| `warehouse.replenishment_rules` | Min/max/reorder policy |

Cycle-count tables are mapped but not currently exposed because a complete count workflow requires assignment, approval, and discrepancy-policy ownership beyond a generic CRUD API.

### Pricing

| Table | Use |
|---|---|
| `pricing.price_books` | Channel/region/seller/warehouse-scoped price definition |
| `pricing.product_prices` | Effective-dated MRP/selling/cost prices |
| `pricing.tax_rules` | Effective tax reference records |

Promotions, coupons, redemptions, and pricing evaluations are outside this service boundary.

### Organization

| Table | Use |
|---|---|
| `organization.organizations` | Validate warehouse organization |
| `organization.locations` | Validate location belongs to organization |

## Relationship loading

Product detail retrieval uses batched explicit queries for each nested collection. This avoids lazy loading in async code and prevents per-row N+1 behavior. Collection endpoints use joined aggregate projections and never retrieve unbounded nested graphs.

## Schema-only distinctions

- There is no `product_locations` table. API location records are derived from balances, bins, lots, zones, racks, and warehouses.
- There is no stock-balance `incoming_qty` column. The API does not invent one.
- There is no independent pack-type or strength reference table. Existing product/variant display and unit fields are used.
- Selling price is represented by `pricing.product_prices`; purchase and MRP values also exist on inventory lots for batch provenance.

## Migration process

1. Change the authoritative model/migration in `healthcare_db`.
2. Generate and review the Alembic migration there.
3. Apply it to environments.
4. Update the mirrored runtime mapping in this project in the same release train.
5. Run model-contract and PostgreSQL integration tests.

Never generate a migration from this repository.
