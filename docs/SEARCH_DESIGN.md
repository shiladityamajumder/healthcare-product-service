# Search Design

## Current implementation

Search is PostgreSQL-backed and expressed through SQLAlchemy bound expressions. It supports case-insensitive partial matching and exact code/identifier behavior across the schema-supported fields:

- product name and display name
- SKU and slug
- typed product identifiers/barcodes
- brand name
- manufacturer name
- category name
- salt/composition name
- localized product content
- search keywords

It can be scoped by warehouse and availability state. List and search results use stable ordering and bounded page/pageSize pagination.

## Provider contract

```python
class ProductSearchProvider(Protocol):
    async def search_products(
        self,
        *,
        request: ProductSearchRequest,
        page: PageSpec,
    ) -> tuple[list[ProductSummaryRow], int]: ...
```

Routes call `ProductService`; the service calls the provider contract. Transport schemas do not expose SQLAlchemy types. This is the replacement seam for Elasticsearch.

## SQL safety

- Search values are bound parameters.
- User-provided field names are never inserted into SQL.
- Sort fields are selected from explicit maps.
- Search length and page size are limited.
- Aggregate joins are built from known ORM columns.

## PostgreSQL behavior

The first implementation uses lower-case matching and `EXISTS`-style relationship searches rather than requiring schema changes. This is intentionally deployable against the existing migrated schema.

For larger catalogues, recommended trigram and full-text indexes are listed in `DATABASE_INDEX_RECOMMENDATIONS.md`. They must be added only by `healthcare_db` after query-plan review.

## Elasticsearch migration path

1. Add an Elasticsearch implementation of `ProductSearchProvider`.
2. Build a denormalized index document containing product, reference, identifier, composition, and availability facets.
3. Populate through a migration/backfill process.
4. Introduce a transactional outbox in `healthcare_db` for product/inventory changes.
5. Consume outbox events into the search index idempotently.
6. Bind the provider through dependency injection/configuration.
7. Preserve API request/response schemas and pagination semantics where practical.
8. Add fallback/readiness policy explicitly; do not silently return stale mixed-source results.

## Suggested index document

A future document may contain:

- product ID, SKU, slug, names, type, status
- brand/manufacturer/category IDs and names
- category ancestry
- identifiers
- salts/compositions
- dosage form and strength/pack display
- prescription flag
- searchable localized content
- warehouse availability summaries
- active price summary only if product-search ownership is agreed
- version/timestamp for idempotent updates

## Consistency model

PostgreSQL remains the system of record. Elasticsearch would be an eventually consistent read model. Product creation/update should not fail solely because indexing is unavailable. Operational APIs requiring exact current stock must continue to read PostgreSQL, even after Elasticsearch is introduced.
