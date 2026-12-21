from django.urls import path

from . import views

lib = "libraries/<int:library_id>/"

urlpatterns = [
    path("loans/", views.MyLoans.as_view(), name="my-loans"),
    path("loans/<int:loan_id>/renew/", views.RenewLoan.as_view(), name="loan-renew"),
    path("loans/<int:loan_id>/cancel/", views.CancelMyRequest.as_view(), name="loan-cancel"),
    path(f"{lib}books/<int:book_id>/loan/", views.RequestBookLoan.as_view(), name="book-loan"),
    path(f"{lib}issues/<int:issue_id>/loan/", views.RequestIssueLoan.as_view(), name="issue-loan"),
    path(f"{lib}loan-settings/", views.LoanRules.as_view(), name="loan-settings"),
    path(f"{lib}loan-profiles/", views.LoanProfileList.as_view(), name="loan-profiles"),
    path(
        f"{lib}loan-profiles/<int:profile_id>/",
        views.LoanProfileDetail.as_view(),
        name="loan-profile",
    ),
    path("reservations/", views.MyReservations.as_view(), name="my-reservations"),
    path(
        "reservations/<int:reservation_id>/cancel/",
        views.LeaveLine.as_view(),
        name="reservation-cancel",
    ),
    path(f"{lib}books/<int:book_id>/reserve/", views.ReserveBook.as_view(), name="book-reserve"),
    path(
        f"{lib}issues/<int:issue_id>/reserve/", views.ReserveIssue.as_view(), name="issue-reserve"
    ),
    path(
        f"{lib}books/<int:item_id>/queue/",
        views.ItemQueue.as_view(kind="book"),
        name="book-queue",
    ),
    path(
        f"{lib}issues/<int:item_id>/queue/",
        views.ItemQueue.as_view(kind="issue"),
        name="issue-queue",
    ),
    path(f"{lib}queues/", views.LibraryQueues.as_view(), name="library-queues"),
    path(
        f"{lib}reservations/<int:reservation_id>/remove/",
        views.StaffRemoveFromLine.as_view(),
        name="reservation-remove",
    ),
    path(f"{lib}circulation/", views.CirculationOverview.as_view(), name="circulation"),
    path(f"{lib}loans/", views.LibraryLoans.as_view(), name="library-loans"),
    path(f"{lib}loans/export/", views.LibraryLoansExport.as_view(), name="library-loans-export"),
    path(f"{lib}members/", views.LibraryMembers.as_view(), name="library-members"),
    path(
        f"{lib}circulation/members/",
        views.CirculationMembers.as_view(),
        name="circulation-members",
    ),
    path(
        f"{lib}circulation/members/<int:user_id>/",
        views.CirculationMember.as_view(),
        name="circulation-member",
    ),
    path(
        f"{lib}circulation/copies/<int:number>/",
        views.CirculationCopy.as_view(),
        name="circulation-copy",
    ),
    path(
        f"{lib}loans/<int:loan_id>/pickup/",
        views.StaffLoanAction.as_view(action="pickup"),
        name="loan-pickup",
    ),
    path(
        f"{lib}loans/<int:loan_id>/return/",
        views.StaffLoanAction.as_view(action="return"),
        name="loan-return",
    ),
    path(
        f"{lib}loans/<int:loan_id>/staff-cancel/",
        views.StaffLoanAction.as_view(action="cancel"),
        name="loan-staff-cancel",
    ),
]
