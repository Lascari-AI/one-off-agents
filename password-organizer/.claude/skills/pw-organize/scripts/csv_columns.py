"""Supported input columns in lookup order."""

TITLE_COLUMNS = ("Title", "title")
URL_COLUMNS = ("Url", "URL", "url", "Website", "website")
USERNAME_COLUMNS = ("Username", "username", "User", "Login", "Email", "email")
TYPE_COLUMNS = ("Type", "type")


def first_nonempty_column(row, columns):
    for column in columns:
        value = row.get(column)
        if value:
            return value
    return ""
