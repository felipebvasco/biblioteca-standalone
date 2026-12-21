from django.urls import path

from . import magazine_views as mviews
from . import views

prefix = "libraries/<int:library_id>/"

urlpatterns = [
    path(f"{prefix}catalog/isbn/<str:value>/", views.IsbnLookup.as_view(), name="isbn-lookup"),
    path(
        f"{prefix}catalog/covers/<str:token>/", views.StashedCover.as_view(), name="stashed-cover"
    ),
    path(f"{prefix}books/", views.BookListCreate.as_view(), name="books"),
    path(f"{prefix}books/<int:book_id>/", views.BookDetail.as_view(), name="book-detail"),
    path(f"{prefix}books/<int:book_id>/cover/", views.BookCover.as_view(), name="book-cover"),
    path(
        f"{prefix}books/<int:book_id>/copies/", views.CopyListCreate.as_view(), name="book-copies"
    ),
    path(f"{prefix}copies/<int:copy_id>/", views.CopyDetail.as_view(), name="copy-detail"),
    path(
        f"{prefix}copies/<int:copy_id>/history/",
        views.CopyHistory.as_view(),
        name="copy-history",
    ),
    path(f"{prefix}genres/", views.GenreListCreate.as_view(), name="genres"),
    path(f"{prefix}magazines/", mviews.MagazineListCreate.as_view(), name="magazines"),
    path(
        f"{prefix}magazines/<int:magazine_id>/",
        mviews.MagazineDetail.as_view(),
        name="magazine-detail",
    ),
    path(
        f"{prefix}magazines/<int:magazine_id>/issues/",
        mviews.IssueCreate.as_view(),
        name="magazine-issues",
    ),
    path(f"{prefix}issues/<int:issue_id>/", mviews.IssueDetail.as_view(), name="issue-detail"),
    path(f"{prefix}issues/<int:issue_id>/cover/", mviews.IssueCover.as_view(), name="issue-cover"),
    path(
        f"{prefix}issues/<int:issue_id>/copies/",
        mviews.IssueCopyListCreate.as_view(),
        name="issue-copies",
    ),
]
