from pydantic import BaseModel, field_validator, model_validator, Field
from datetime import date
from decimal import Decimal
from typing import Optional
from enum import Enum
from uuid import uuid4, UUID

class TransactionCategory(str, Enum):
    REVENUE = "Revenue"
    EXPENSE = "Expense"
    COGS = "Cost of Goods Sold"

class Platform(str, Enum):
    EBAY = "eBay"
    ETSY = "Etsy"
    WHATNOT = "Whatnot"

VALID_SUBTYPES: dict[TransactionCategory, dict[str, set[str]]] = {

    TransactionCategory.REVENUE: {

        # Money received from selling inventory (parts, hardware, etc.) on any platform.
        # The item price only — excludes shipping and taxes.
        "Sale": {},

        # The net result of buyer-paid shipping vs actual label cost.
        # Positive when buyer overpaid (you pocketed the difference),
        # recorded as Expense / Shipping / Shortfall when buyer underpaid.
        "Net Shipping": {},

        # Non-sale revenue from bonuses, promotional credits, or incentives.
        # Examples: platform referral bonuses, seller performance rewards.
        "Incentive": {},
    },

    TransactionCategory.EXPENSE: {

        # Fees charged by marketplaces for using their platform.
        # Logged at full amount per transaction.
        "Platform Fees": {

            # Fee charged per completed sale, typically a percentage of the sale price.
            "Transaction Fee",

            # Payment processing fee charged on the transaction amount.
            # Covers the cost of processing the buyer's payment method.
            "Processing Fee",

            # Fee charged for creating or renewing a product listing.
            # Common on Etsy where listings expire and must be renewed.
            "Listing Fee",

            # Sales tax charged by the platform on your seller fees.
            # Not to be confused with buyer-paid sales tax which is stripped
            # during normalization as a pass-through.
            "Fee Tax",

            # Any platform fee that does not fit the above subtypes.
            # Always include a clear description in the notes field.
            "Misc Fee",
        },

        # Costs incurred to promote or advertise products on or off platform.
        # Subtypes will expand as eBay and Whatnot ad structures are encountered.
        "Marketing": {

            # Internal advertisting on platforms which promotes listings.
            "Promoted Listings",

            # External advertising that promotes listings on external sites and search engines.
            "Offsite Ads",
        },

        # Costs directly related to shipping sold items to buyers.
        "Shipping": {

            # Full postage cost covered by the seller on free shipping listings
            # where the buyer paid nothing toward shipping.
            "Full",

            # The portion of postage cost absorbed by the seller when
            # buyer-paid shipping did not fully cover the label cost.
            "Shortfall",

            # Physical materials used to pack and ship orders.
            # Examples: boxes, bubble wrap, poly mailers, tape, padding.
            "Supplies",
        },

        # Business expenses that do not fit any category above.
        # Always include a clear description in the notes field.
        # Candidates for promotion to their own type as patterns emerge.
        "Other": {},
    },
}

class Transaction(BaseModel):

    # Unique identifier, auto-generated at instantiation.
    transaction_id: UUID = Field(default_factory=uuid4)

    # Date the transaction occurred — never the payout or settlement date.
    date: date

    # Brief description of the transaction. Must not be blank.
    # Example: "Lenovo ThinkCentre M93p — eBay sale"
    description: str

    # High-level financial classification: Revenue, Expense, or COGS.
    # Determines which section of the Income Statement this belongs to.
    category: TransactionCategory

    # Classification within the category.
    # Must be a valid type for the given category per VALID_SUBTYPES.
    # Example: "Sale", "Platform Fees", "Merchandise"
    type: str

    # Optional further breakdown within the category/type.
    # Must be a valid subtype for the given category/type per VALID_SUBTYPES.
    # Example: "Transaction Fee" under Expense/Platform Fees
    subtype: Optional[str] = None

    # Transaction amount in USD. Always positive — category determines
    # financial direction. Decimal to avoid floating-point rounding errors.
    amount: Decimal

    # Business or individual the transaction was conducted with.
    # Normalizers should use consistent canonical names for known vendors.
    # Must not be blank.
    vendor: str

    # Account or method through which the transaction was paid or received.
    # Used for reconciliation against bank and payment processor statements.
    payment_method: str

    # Optional platform or vendor-assigned identifier.
    # Used to trace a transaction back to its source document.
    # Example: eBay order ID, Etsy receipt number, utility invoice number
    reference_number: Optional[str] = None

    # Optional context that does not fit elsewhere. Use for adjustment
    # explanations, business-use percentages, or anything useful for
    # future reference. Example: "Etsy confirmed billing error 2026-03-15"
    notes: Optional[str] = None

    # Vendor location. Defaults to "Online" for digital transactions.
    # Use a real address for in-person transactions to distinguish
    # between locations of the same vendor.
    address: Optional[str] = "Online"

    # Flags this as a correction to a previously recorded transaction.
    # Category/type/subtype reflect what is being corrected.
    # Always explain in notes and reference the original transaction.
    # Defaults to False — opt-in only.
    is_adjustment: bool = False

    @field_validator("description")
    @classmethod
    def description_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Description must not be blank")
        return v.strip()

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("Amount must be positive")
        return v

    @field_validator("payment_method")
    @classmethod
    def payment_method_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Payment method must not be blank")
        return v.strip()

    @model_validator(mode="after")
    def validate_type_and_subtype(self) -> "Transaction":

        # get compatible types for category
        valid_types = VALID_SUBTYPES.get(self.category)

        # check we have types and current type is valid
        if valid_types is None:
            raise ValueError(
                f"Category '{self.category.value}' has no defined types."
            )
        if self.type not in valid_types:
            raise ValueError(
                f"Type '{self.type}' is not valid for category '{self.category.value}'. "
                f"Valid types are: {sorted(valid_types.keys())}"
            )

        # validate subtype against category/type (if provided)
        if self.subtype is not None:

            valid_subtypes = valid_types.get(self.type, set())

            # Empty set means no subtypes are defined for this type yet —
            # subtype should not be provided until subtypes are defined.
            if not valid_subtypes:
                raise ValueError(
                    f"Type '{self.type}' under category '{self.category.value}' "
                    f"does not currently support subtypes."
                )

            if self.subtype not in valid_subtypes:
                raise ValueError(
                    f"Subtype '{self.subtype}' is not valid for "
                    f"category '{self.category.value}' / type '{self.type}'. "
                    f"Valid subtypes are: {sorted(valid_subtypes)}"
                )

        return self


if __name__ == "__main__":
    from pydantic import ValidationError

    # Transaction Example: Minimal revenue transaction
    t1 = Transaction(
        date=date(2026, 3, 15),
        description="Lenovo ThinkCentre M93p motherboard",
        category=TransactionCategory.REVENUE,
        type="Sale",
        amount=Decimal("45.00"),
        vendor="eBay",
        payment_method="PayPal",
        reference_number="12345-67890",
    )
    print(f"[1] Revenue/Sale created successfully")
    print(f"    ID:     {t1.transaction_id}")
    print(f"    Date:   {t1.date}")
    print(f"    Amount: ${t1.amount}")
    print(f"    Vendor: {t1.vendor}\n")
    #print(f"Serialized t1: {t1.model_dump()}")

    # Transaction Example: Expense with subtype
    t2 = Transaction(
        date=date(2026, 3, 15),
        description="Etsy transaction fee — March 2026",
        category=TransactionCategory.EXPENSE,
        type="Platform Fees",
        subtype="Transaction Fee",
        amount=Decimal("1.13"),
        vendor="Etsy",
        payment_method="Etsy Balance",
        reference_number="ETX-98765",
    )
    print(f"[2] Expense/Platform Fees/Transaction Fee created successfully")
    print(f"    ID:      {t2.transaction_id}")
    print(f"    Amount:  ${t2.amount}")
    print(f"    Subtype: {t2.subtype}\n")
    #print(f"Serialized t2: {t2.model_dump()}")

    # Transaction Example: Adjustment transaction
    t3 = Transaction(
        date=date(2026, 3, 20),
        description="Etsy marketing fee credit — billing error",
        category=TransactionCategory.EXPENSE,
        type="Marketing",
        subtype="Promoted Listings",
        amount=Decimal("3.00"),
        vendor="Etsy",
        payment_method="Etsy Balance",
        is_adjustment=True,
        notes="Etsy confirmed billing error via email 2026-03-20",
    )
    print(f"[3] Adjustment transaction created successfully")
    print(f"    ID:            {t3.transaction_id}")
    print(f"    Is Adjustment: {t3.is_adjustment}")
    print(f"    Notes:         {t3.notes}\n")
    #print(f"Serialized t3: {t3.model_dump()}")

    # Transaction Example: Checking for Invalid Values
    cases = [
        (
            "Negative amount",
            dict(
                date=date(2026, 3, 15),
                description="Bad amount",
                category=TransactionCategory.REVENUE,
                type="Sale",
                amount=Decimal("-10.00"),
                vendor="eBay",
                payment_method="PayPal",
            ),
        ),
        (
            "Invalid type for category",
            dict(
                date=date(2026, 3, 15),
                description="Bad type",
                category=TransactionCategory.REVENUE,
                type="Platform Fees",
                amount=Decimal("10.00"),
                vendor="eBay",
                payment_method="PayPal",
            ),
        ),
        (
            "Invalid subtype for type",
            dict(
                date=date(2026, 3, 15),
                description="Bad subtype",
                category=TransactionCategory.EXPENSE,
                type="Platform Fees",
                subtype="Unknown Fee",
                amount=Decimal("1.00"),
                vendor="Etsy",
                payment_method="Etsy Balance",
            ),
        ),
        (
            "Subtype on type with none defined",
            dict(
                date=date(2026, 3, 15),
                description="Subtype where unsupported",
                category=TransactionCategory.REVENUE,
                type="Sale",
                subtype="Wholesale",
                amount=Decimal("20.00"),
                vendor="eBay",
                payment_method="PayPal",
            ),
        ),
        (
            "Blank description",
            dict(
                date=date(2026, 3, 15),
                description="   ",
                category=TransactionCategory.REVENUE,
                type="Sale",
                amount=Decimal("20.00"),
                vendor="eBay",
                payment_method="PayPal",
            ),
        ),
    ]

    # outputs the results of checking for bad values
    for label, data in cases:
        try:
            Transaction(**data)
            print(f"[FAIL] '{label}' — should have raised ValidationError")
        except ValidationError as e:
            errors = e.errors()
            print(f"[OK] '{label}' correctly rejected")
            for err in errors:
                field = " / ".join(str(loc) for loc in err["loc"]) or "model"
                print(f"     Field: {field}")
                print(f"     Error: {err['msg']}")
            print()
