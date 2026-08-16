# Product Domain

## Aggregate boundary

`catalog.products` is the aggregate root. Product creation and detail replacement coordinate related records in one database transaction.

Nested records include:

- variants
- identifiers
- salts/compositions
- attributes
- localized content
- media references
- regulatory data

## Product creation

Creation performs the following sequence:

1. Normalize/generate slug.
2. Validate duplicate values inside the request.
3. Validate file object references through the file-metadata abstraction.
4. Check active SKU/slug duplicates.
5. Validate brand, manufacturer, category, dosage form, salts, and units.
6. Check identifier collisions.
7. Insert product and flush to obtain its UUID.
8. Insert nested records.
9. Reload through the product mapper and commit atomically.

## Immutable fields

- `sku`
- `productType`

These are intentionally absent from the update request. Changing them would alter identity/classification semantics and could invalidate inventory, pricing, and downstream references.

## Status management

Status transitions are validated by an explicit transition table. Activation sets `published_at` if necessary. Discontinuation sets `discontinued_at`. Restoring a soft-deleted product returns it to an inactive state rather than publishing it automatically.

Bulk status changes lock all products, verify that every requested ID exists, validate every transition first, and then apply the change atomically.

## Duplicate rules

- Active SKU and slug must be unique.
- Variant SKU must be unique according to the database schema.
- Identifier type/value pairs must not collide across products.
- Nested attributes are unique by key within a product request.
- Localized content is unique by locale/content type within a product request.
- Only one supplied variant may be marked default.

Application checks produce specific errors; database indexes/constraints remain the race-safe final guard.

## Nested detail replacement

`PUT /products/{productId}/details` replaces only fields explicitly supplied. It does not silently clear omitted collections.

- Identifiers and salts use controlled hard replacement where the schema treats them as dependent link records.
- Audited nested entities are soft-deleted before replacement.
- Regulatory data is replaced only when its field is present.
- Variant-specific media must reference an active persisted variant.
- Variant-specific media cannot be supplied in the same call that replaces variants because new variant UUIDs are assigned during the transaction.

## Categories

Categories store `parent_id`, path, and level. Parent changes validate:

- parent exists
- category is not its own parent
- new parent is not a descendant

The service recalculates the moved node and descendant paths/levels in the same transaction. Tree output is assembled without per-node database queries.

## Reference masters

Brands, manufacturers, salts, dosage forms, and units share consistent list/create/read/update/deactivate/reactivate behavior while preserving entity-specific schemas and duplicate scopes.

## Deletion

Products and master records use soft deletion. Reactivation checks whether a new active record has taken the original unique name/code/slug/SKU. Hard deletion is limited to dependent link rows during aggregate replacement where history and external references are not represented as standalone business records.

## File-service integration

The service does not receive binary uploads. Product media stores the existing file-object identifier and metadata supported by the schema. `FileMetadataValidator` is the extension seam for calling the separate file service; the default implementation performs no remote dependency call and preserves loose coupling.
