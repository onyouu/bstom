"""Makes a test browser the signed-in operator without going through Google."""
import bstom.app as appmod


def sign_in_developer(page, email="dev@example.com"):
    if "bstom_share" not in page.cookies:
        page.get("/")
    who = page.cookies["bstom_share"].partition(".")[0]
    appmod.account_book().sign_in(f"google:{who}", email, who)
    return who
