"""ORM-to-contract mapping for catalogue responses."""

from __future__ import annotations

from app.modules.products.repositories import ProductDetails, ProductSummaryRow
from app.modules.products.schemas import (
    ProductAttributeResponse,
    ProductContentResponse,
    ProductIdentifierResponse,
    ProductMediaResponse,
    ProductRegulatoryResponse,
    ProductResponse,
    ProductSaltResponse,
    ProductSummaryResponse,
    ProductVariantResponse,
)


def product_summary_response(row: ProductSummaryRow) -> ProductSummaryResponse:
    product = row.product
    return ProductSummaryResponse(
        id=product.id,
        sku=product.sku,
        name=product.name,
        display_name=product.display_name,
        slug=product.slug,
        product_type=product.product_type,
        status=product.status,
        brand_id=product.brand_id,
        brand_name=row.brand_name,
        manufacturer_id=product.manufacturer_id,
        manufacturer_name=row.manufacturer_name,
        category_id=product.category_id,
        category_name=row.category_name,
        prescription_required=product.prescription_required,
        available_quantity=row.available_quantity,
        created_at=product.created_at,
        updated_at=product.updated_at,
        row_version=product.row_version,
    )


def product_response(details: ProductDetails) -> ProductResponse:
    product = details.summary.product
    summary = product_summary_response(details.summary)
    regulatory = details.regulatory
    return ProductResponse(
        **summary.model_dump(),
        dosage_form_id=product.dosage_form_id,
        strength_display=product.strength_display,
        pack_size_display=product.pack_size_display,
        schedule_class=product.schedule_class,
        is_returnable=product.is_returnable,
        return_window_days=product.return_window_days,
        tax_code=product.tax_code,
        hsn_code=product.hsn_code,
        published_at=product.published_at,
        discontinued_at=product.discontinued_at,
        search_keywords=product.search_keywords,
        is_deleted=product.is_deleted,
        variants=[
            ProductVariantResponse(
                id=item.id,
                variant_sku=item.variant_sku,
                name=item.name,
                strength_display=item.strength_display,
                pack_quantity=item.pack_quantity,
                pack_uom_id=item.pack_uom_id,
                status=item.status,
                is_default=item.is_default,
                row_version=item.row_version,
            )
            for item in details.variants
        ],
        identifiers=[
            ProductIdentifierResponse(
                id=item.id,
                identifier_type=item.identifier_type,
                identifier_value=item.identifier_value,
                is_primary=item.is_primary,
            )
            for item in details.identifiers
        ],
        salts=[
            ProductSaltResponse(
                id=item.id,
                salt_id=item.salt_id,
                salt_name=salt_name,
                strength=item.strength,
                sequence=item.sequence,
            )
            for item, salt_name in details.salts
        ],
        attributes=[
            ProductAttributeResponse(
                id=item.id,
                attribute_key=item.attribute_key,
                attribute_value=item.attribute_value,
                is_filterable=item.is_filterable,
            )
            for item in details.attributes
        ],
        content=[
            ProductContentResponse(
                id=item.id,
                locale=item.locale,
                content_type=item.content_type,
                title=item.title,
                body=item.body,
                structured_content=item.structured_content,
            )
            for item in details.content
        ],
        media=[
            ProductMediaResponse(
                id=item.id,
                variant_id=item.variant_id,
                media_type=item.media_type,
                file_object_id=item.file_object_id,
                alt_text=item.alt_text,
                display_order=item.display_order,
                is_primary=item.is_primary,
            )
            for item in details.media
        ],
        regulatory=(
            ProductRegulatoryResponse(
                id=regulatory.id,
                drug_license_category=regulatory.drug_license_category,
                storage_conditions=regulatory.storage_conditions,
                controlled_substance=regulatory.controlled_substance,
                max_order_quantity=regulatory.max_order_quantity,
                requires_cold_chain=regulatory.requires_cold_chain,
                requires_age_verification=regulatory.requires_age_verification,
                narcotic_register_required=regulatory.narcotic_register_required,
                regulatory_metadata=regulatory.regulatory_metadata,
            )
            if regulatory
            else None
        ),
    )
