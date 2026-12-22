from django.urls import path

from . import branding_views, card_views, schedule_views, views

urlpatterns = [
    path("library/", views.LibraryDetail.as_view(), name="library-detail"),
    path("library/membership/", views.Membership.as_view(), name="library-membership"),
    path(
        "library/registration/",
        views.LibraryRegistration.as_view(),
        name="library-registration",
    ),
    path(
        "library/schedule/",
        schedule_views.Schedule.as_view(),
        name="library-schedule",
    ),
    path(
        "library/special-days/",
        schedule_views.SpecialDayList.as_view(),
        name="special-days",
    ),
    path(
        "library/special-days/impact/",
        schedule_views.SpecialDayImpact.as_view(),
        name="special-day-impact",
    ),
    path(
        "library/special-days/<int:special_id>/",
        schedule_views.SpecialDayDetail.as_view(),
        name="special-day",
    ),
    path("blocks/", views.MyBlocks.as_view(), name="my-blocks"),
    # Branding
    path(
        "library/logo/",
        branding_views.LibraryLogo.as_view(),
        name="library-logo",
    ),
    path(
        "library/favicon.png",
        branding_views.LibraryFavicon.as_view(),
        name="library-favicon",
    ),
    path(
        "library/branding/",
        branding_views.Branding.as_view(),
        name="library-branding",
    ),
    path(
        "library/branding/logo/",
        branding_views.BrandingLogo.as_view(),
        name="library-branding-logo",
    ),
    # Digital library cards
    path("card/", card_views.MyCards.as_view(), name="my-card"),
    path("cards/photo/", card_views.MyPhoto.as_view(), name="my-photo"),
    path("card/qr.svg", card_views.MyCardQr.as_view(), name="my-card-qr"),
    path("card/pdf/", card_views.MyCardPdf.as_view(), name="my-card-pdf"),
    # Staff management (owner)
    path(
        "library/staff/",
        views.StaffListCreate.as_view(),
        name="library-staff",
    ),
    path(
        "library/staff/<int:staff_id>/",
        views.StaffDetail.as_view(),
        name="library-staff-detail",
    ),
    path(
        "library/staff/<int:staff_id>/send-password-link/",
        views.StaffSendPasswordLink.as_view(),
        name="library-staff-password-link",
    ),
    # Membership requests of members aged 15-17 (any staff role)
    path(
        "library/membership-requests/",
        views.MembershipRequestList.as_view(),
        name="library-requests",
    ),
    path(
        "library/membership-requests/<int:request_id>/approve/",
        views.ApproveMembershipRequest.as_view(),
        name="library-request-approve",
    ),
    path(
        "library/membership-requests/<int:request_id>/reject/",
        views.RejectMembershipRequest.as_view(),
        name="library-request-reject",
    ),
    # Blocking members (any staff role)
    path(
        "library/members/<int:user_id>/block/",
        views.BlockMember.as_view(),
        name="library-member-block",
    ),
    path(
        "library/blocks/<int:block_id>/lift/",
        views.LiftBlock.as_view(),
        name="library-block-lift",
    ),
    # Members' cards and photos (any staff role)
    path(
        "library/members/<int:user_id>/photo/",
        card_views.MemberPhoto.as_view(),
        name="library-member-photo",
    ),
    path(
        "library/members/<int:user_id>/card/",
        card_views.MemberCard.as_view(),
        name="library-member-card",
    ),
    path(
        "library/members/<int:user_id>/card/qr.svg",
        card_views.MemberCardQr.as_view(),
        name="library-member-card-qr",
    ),
    path(
        "library/members/<int:user_id>/card/pdf/",
        card_views.MemberCardPdf.as_view(),
        name="library-member-card-pdf",
    ),
    path(
        "library/members/<int:user_id>/card/regenerate/",
        card_views.RegenerateCard.as_view(),
        name="library-member-card-regenerate",
    ),
]
