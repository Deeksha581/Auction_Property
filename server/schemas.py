from typing import Optional, List
from pydantic import BaseModel, Field


class OtpSendRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)


class OtpVerifyRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    otp_code: str = Field(..., min_length=4, max_length=8)


class KycSubmitRequest(BaseModel):
    mobile: str
    pan_number: str = Field(..., min_length=10, max_length=10)
    face_image_base64: str
    liveness_score: Optional[float] = 0.9  # Provided by face-api.js in browser


class ConsentRequest(BaseModel):
    mobile: str
    policy_type: str
    policy_version: str = "1.0"


class ProfileUpdateRequest(BaseModel):
    mobile: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    preferred_lang: Optional[str] = None


class ListingCreateRequest(BaseModel):
    notice_code: str
    bank_name: str
    authorized_officer: str = ""
    title: str
    zone: str = "CENTRAL"
    zone_key: str = ""
    public_area: str
    exact_address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    pincode: str = ""
    move_type: str
    asset_group: str
    item_kind: str
    power_type: str = "na"
    fuel_type: str = "na"
    specs_summary: str
    possession_type: str = "Physical"
    encumbrance_notes: str = ""
    tax_dues_status: str = ""
    eauction_provider: str = ""
    base_price: int = Field(..., gt=0)
    emd_amount: int = Field(..., gt=0)
    min_increment: int = Field(5000, gt=0)
    apply_by: str
    auction_date: str
    closing_at: Optional[str] = None
    status: str = "Live Bidding"
    img1: str = ""
    img2: str = ""
    video: str = ""


class ListingUpdateRequest(BaseModel):
    bank_name: Optional[str] = None
    authorized_officer: Optional[str] = None
    title: Optional[str] = None
    zone: Optional[str] = None
    public_area: Optional[str] = None
    exact_address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    pincode: Optional[str] = None
    specs_summary: Optional[str] = None
    possession_type: Optional[str] = None
    encumbrance_notes: Optional[str] = None
    tax_dues_status: Optional[str] = None
    eauction_provider: Optional[str] = None
    base_price: Optional[int] = None
    emd_amount: Optional[int] = None
    min_increment: Optional[int] = None
    apply_by: Optional[str] = None
    auction_date: Optional[str] = None
    closing_at: Optional[str] = None
    status: Optional[str] = None
    img1: Optional[str] = None
    img2: Optional[str] = None
    video: Optional[str] = None


class SubscriptionUpgradeRequest(BaseModel):
    mobile: str
    plan_key: str  # basic_buyer | pro_auction_pass | investor_annual
    duration_days: int = 30


class EnquiryRequest(BaseModel):
    listing_id: Optional[int] = None
    buyer_name: str = Field(..., min_length=1)
    buyer_phone: str = Field(..., min_length=10, max_length=15)
    buyer_email: str = ""
    lead_source: str = "Direct Website"
    needs_loan: int = 0
    partner_code: str = ""
    note: str = ""


class EnquiryUpdateRequest(BaseModel):
    assigned_to: Optional[str] = None
    follow_up_status: Optional[str] = None
    next_follow_up: Optional[str] = None
    note: Optional[str] = None


class VisitRequest(BaseModel):
    listing_id: int
    mobile: str
    preferred_date: str


class PaymentOrderRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    purpose: str  # subscription | emd | registration
    plan_key: Optional[str] = None
    listing_id: Optional[int] = None   # For EMD payments — links payment to a listing
    amount_inr: int = Field(..., gt=0)
    method: str = "Razorpay"


class PaymentVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class WatchlistRequest(BaseModel):
    mobile: str
    listing_id: int


class SavedSearchRequest(BaseModel):
    mobile: str
    label: str
    filter_json: str


class KycAdminDecision(BaseModel):
    mobile: str
    decision: str  # verified | rejected
    reason: str = ""


class BidDisputeRequest(BaseModel):
    bid_id: int
    reason: str = ""


class NotificationMarkRead(BaseModel):
    notification_id: int
