import sys
import zipfile

with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.writestr("shop/auth.py", "def verify_password(password, stored):\n    return password == stored\n")
    z.writestr("shop/app.py", "from auth import verify_password\n\ndef login(user, password):\n    return verify_password(password, user.stored)\n")
