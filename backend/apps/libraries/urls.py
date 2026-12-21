from django.urls import path

from . import branding_views, card_views, schedule_views, views

urlpatterns = [
    # Platform admin
    path(
        "platform/libraries/",
        views.PlatformLibraryListCreate.as_view(),
        name="platform-libraries",
    ),
    path(
        "platform/libraries/<int:pk>/",
        views.PlatformLibraryDetail.as_view(),
        name="platform-library-detail",
    ),
    # Visitors
    path("libraries/", views.LibraryList.as_view(), name="libraries"),
    path("libraries/<int:library_id>/", views.LibraryDetail.as_view(), name="library-detail"),
    path("libraries/<int:library_id>/join/", views.JoinLibrary.as_view(), name="library-join"),
    path(
        "libraries/<int:library_id>/schedule/",
        schedule_views.Schedule.as_view(),
        name="library-schedule",
    ),
    path(
        "libraries/<int:library_id>/special-days/",
        schedule_views.SpecialDayList.as_view(),
        name="special-days",
    ),
    path(
        "libraries/<int:library_id>/special-days/impact/",
        schedule_views.SpecialDayImpact.as_view(),
        name="special-day-impact",
    ),
    path(
        "libraries/<int:library_id>/special-days/<int:special_id>/",
        schedule_views.SpecialDayDetail.as_view(),
        name="special-day",
    ),
    path(
        "libraries/<int:library_id>/membership/",
        views.MyMembership.as_view(),
        name="library-membership",
    ),
    path("blocks/", views.MyBlocks.as_view(), name="my-blocks"),
    # Branding
    path(
        "libraries/<int:library_id>/logo/",
        branding_views.LibraryLogo.as_view(),
        name="library-logo",
    ),
    path(
        "libraries/<int:library_id>/branding/",
        branding_views.Branding.as_view(),
        name="library-branding",
    ),
    path(
        "libraries/<int:library_id>/branding/logo/",
        branding_views.BrandingLogo.as_view(),
        name="library-branding-logo",
    ),
    # Digital library cards
    path("cards/", card_views.MyCards.as_view(), name="my-cards"),
    path("cards/photo/", card_views.MyPhoto.as_view(), name="my-photo"),
    path("cards/<int:library_id>/qr.svg", card_views.MyCardQr.as_view(), name="my-card-qr"),
    path("cards/<int:library_id>/pdf/", card_views.MyCardPdf.as_view(), name="my-card-pdf"),
    path("libraries/<int:library_id>/leave/", views.LeaveLibrary.as_view(), name="library-leave"),
    # Staff management (owner)
    path(
        "libraries/<int:library_id>/staff/",
        views.StaffListCreate.as_view(),
        name="library-staff",
    ),
    path(
        "libraries/<int:library_id>/staff/<int:staff_id>/",
        views.StaffDetail.as_view(),
        name="library-staff-detail",
    ),
    path(
        "libraries/<int:library_id>/staff/<int:staff_id>/send-password-link/",
        views.StaffSendPasswordLink.as_view(),
        name="library-staff-password-link",
    ),
    # Membership requests of members aged 15-17 (any staff role)
    path(
        "libraries/<int:library_id>/membership-requests/",
        views.MembershipRequestList.as_view(),
        name="library-requests",
    ),
    path(
        "libraries/<int:library_id>/membership-requests/<int:request_id>/approve/",
        views.ApproveMembershipRequest.as_view(),
        name="library-request-approve",
    ),
    path(
        "libraries/<int:library_id>/membership-requests/<int:request_id>/reject/",
        views.RejectMembershipRequest.as_view(),
        name="library-request-reject",
    ),
    # Blocking members (any staff role)
    path(
        "libraries/<int:library_id>/members/<int:user_id>/block/",
        views.BlockMember.as_view(),
        name="library-member-block",
    ),
    path(
        "libraries/<int:library_id>/blocks/<int:block_id>/lift/",
        views.LiftBlock.as_view(),
        name="library-block-lift",
    ),
    # Members' cards and photos (any staff role)
    path(
        "libraries/<int:library_id>/members/<int:user_id>/photo/",
        card_views.MemberPhoto.as_view(),
        name="library-member-photo",
    ),
    path(
        "libraries/<int:library_id>/members/<int:user_id>/card/",
        card_views.MemberCard.as_view(),
        name="library-member-card",
    ),
    path(
        "libraries/<int:library_id>/members/<int:user_id>/card/qr.svg",
        card_views.MemberCardQr.as_view(),
        name="library-member-card-qr",
    ),
    path(
        "libraries/<int:library_id>/members/<int:user_id>/card/pdf/",
        card_views.MemberCardPdf.as_view(),
        name="library-member-card-pdf",
    ),
    path(
        "libraries/<int:library_id>/members/<int:user_id>/card/regenerate/",
        card_views.RegenerateCard.as_view(),
        name="library-member-card-regenerate",
    ),
]
