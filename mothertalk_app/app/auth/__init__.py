# auth: sign up, log in and log out. This is the only place passwords are checked.
# Two-factor login (TOTP) lives here too, but only for admins, and only
# when the admin has turned it on. Learners and contributors are never
# asked for a code.
import base64
import io
import os
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps

import pyotp
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from app import db, log_activity
from app import email_utils
from app.extensions import limiter
from app.models import User

bp = Blueprint("auth", __name__)

MIN_PASSWORD_LENGTH = 10

# Password reset by email code: a 6-digit number, good for 10 minutes,
# usable once. The code is never stored raw, only its hash.
RESET_OTP_TTL = timedelta(minutes=10)


def new_reset_otp():
    """A 6-digit reset code, as a string, for example "483920".
    secrets keeps it unpredictable; the leading digit is never 0,
    so the code is always six digits long."""
    return str(secrets.randbelow(900000) + 100000)

# Roles a new account may pick on the register page. "admin" is never
# accepted from the form; admins are created with the create-admin
# command only.
REGISTER_ROLES = ("learner", "contributor")

# Built-in cartoon display pictures, in app/static/img/avatars/.
# A user may also upload their own picture instead.
BUILTIN_AVATARS = [
    ("img/avatars/lion.webp", "Simba the lion"),
    ("img/avatars/giraffe.webp", "Twiga the giraffe"),
    ("img/avatars/elephant.webp", "Tembo the elephant"),
    ("img/avatars/zebra.webp", "Punda the zebra"),
    ("img/avatars/baobab.webp", "Mbuyu the baobab"),
    ("img/avatars/dhow.webp", "Jahazi the dhow"),
]

# A real email address: letters, digits and ._%+- before the @, a
# domain with at least one dot, and a top-level domain of two or more
# letters. The format check is the first check; the confirmation
# email (and the welcome email after it) is the real proof the
# address belongs to the user.
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# A username (nickname): 3 to 20 characters, letters, digits and
# underscore only. No @, so a nickname can never be confused with
# an email address.
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")


def new_contributor_code():
    """A unique code for a new contributor, for example MT-C-A1B2C3.
    Retries when the random code is already taken (very unlikely)."""
    while True:
        code = "MT-C-" + secrets.token_hex(3).upper()
        if not User.query.filter_by(contributor_code=code).first():
            return code


def password_is_strong(password):
    """A new password must be at least 10 characters and hold both a
    letter and a number, so a short or all-digit password cannot be
    used for an account."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Password must contain both letters and numbers."
    return None


def roles_required(*roles):
    """Role check for every protected route (Chapter 3 security requirement)."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                flash("You do not have permission for that page.")
                return redirect(url_for("story.select"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def redirect_for_role(user):
    """Each role lands on its own side after logging in: admins on the
    panel, contributors on their dashboard, learners on their progress
    dashboard."""
    if user.role == "admin":
        return redirect(url_for("admin.panel"))
    if user.role == "contributor":
        return redirect(url_for("contribute.dashboard"))
    return redirect(url_for("story.dashboard"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        # The username is the nickname, the name the user wants to be
        # called by in the system. It is shown on the dashboard and
        # the leaderboard, and it is unique, so no two learners share
        # a name on the board.
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "learner")
        if role not in REGISTER_ROLES:
            role = "learner"  # never let the form create an admin
        if not first_name or not last_name or not username or not email or not password:
            flash("First name, second name, username, email and password are all required.")
            return render_template("auth/register.html")
        if not USERNAME_RE.match(username):
            flash("Username must be 3 to 20 characters, letters, numbers and underscore only.")
            return render_template("auth/register.html")
        if not EMAIL_RE.match(email):
            flash("Please enter a valid email address, like name@example.com.")
            return render_template("auth/register.html")
        weak = password_is_strong(password)
        if weak:
            flash(weak)
            return render_template("auth/register.html")
        if User.query.filter_by(username=username).first():
            flash("That username is taken. Please choose another one.")
            return render_template("auth/register.html")
        if User.query.filter_by(email=email).first():
            flash("An account with that email already exists. Please log in.")
            return render_template("auth/register.html")
        user = User(username=username, full_name=f"{first_name} {last_name}",
                    email=email, role=role)
        if role == "contributor":
            # A contributor gets their own unique code at sign-up, so
            # a contributor has an identity apart from a learner.
            user.contributor_code = new_contributor_code()
        user.set_password(password)  # hashed with Werkzeug, never stored raw
        db.session.add(user)
        db.session.commit()
        # A confirmation email goes to the address they gave, with a
        # link that proves it is theirs. The account works straight
        # away; the link only marks the address verified.
        sent = email_utils.send_confirmation_email(user)
        log_activity(user.username, "registered",
                     f"{role.capitalize()} account created.")
        if sent:
            flash("Account created. We sent a confirmation email to "
                  + email + ". Please open it and click the link.")
        else:
            flash("Account created. Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


@bp.route("/confirm/<token>")
def confirm_email(token):
    """The link from the confirmation email. A good link marks the
    address verified and sends the welcome email; a bad or old link
    says so plainly and offers a fresh one."""
    user_id = email_utils.verify_confirm_token(token)
    user = User.query.get(user_id) if user_id else None
    if not user:
        flash("That confirmation link is not valid or has expired. "
              "Please ask for a new one.")
        return redirect(url_for("auth.login"))
    if user.email_verified:
        flash("Your email is already confirmed. Please log in.")
        return redirect(url_for("auth.login"))
    user.email_verified = True
    db.session.commit()
    log_activity(user.username, "email confirmed",
                 "Email address confirmed from the link.")
    email_utils.send_welcome_email(user)
    flash("Your email is confirmed. Karibu! Please log in.")
    return redirect(url_for("auth.login"))


@bp.route("/resend-confirmation", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def resend_confirmation():
    """Send the confirmation email again, for an address that never
    got the first one. Only the address is asked for, and the reply
    never says whether an account exists, so the page cannot be used
    to probe for accounts."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first() if email else None
        if user and not user.email_verified:
            email_utils.send_confirmation_email(user)
        flash("If an unconfirmed account uses that address, a new "
              "confirmation email is on its way.")
        return redirect(url_for("auth.login"))
    return render_template("auth/resend_confirmation.html")


@bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    """Forgot password: ask for a 6-digit code, sent to the email the
    account was registered with. The reply never says whether an
    account exists, so the page cannot be used to probe for accounts.
    Admins have no password (name + secret code + authenticator), so
    no code is ever sent for an admin account."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first() if email else None
        if user and user.role != "admin" and user.email:
            code = new_reset_otp()
            user.reset_otp_hash = generate_password_hash(code)
            user.reset_otp_expires = datetime.utcnow() + RESET_OTP_TTL
            db.session.commit()
            email_utils.send_reset_otp_email(user, code)
        flash("If an account uses that address, a 6-digit code is on "
              "its way. It works for 10 minutes.")
        return redirect(url_for("auth.reset_password", email=email))
    return render_template("auth/forgot_password.html")


@bp.route("/reset-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def reset_password():
    """Reset password with the emailed code: the code, then a new
    password twice. A wrong code, an expired code, or a code already
    used all fail the same way, and a weak new password is refused
    by the same rule as sign-up (10 characters, letters and numbers).
    A good code changes the password once and is then cleared, so it
    cannot be used again."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        code = request.form.get("code", "").strip().replace(" ", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        user = User.query.filter_by(email=email).first() if email else None
        ok = (user is not None
              and user.role != "admin"
              and user.reset_otp_hash
              and user.reset_otp_expires
              and user.reset_otp_expires > datetime.utcnow()
              and check_password_hash(user.reset_otp_hash, code))
        if not ok:
            flash("That code is wrong or has expired. Ask for a new one.")
            return render_template("auth/reset_password.html", email=email)
        weak = password_is_strong(new_password)
        if weak:
            flash(weak)
            return render_template("auth/reset_password.html", email=email)
        if new_password != confirm:
            flash("The two new passwords do not match.")
            return render_template("auth/reset_password.html", email=email)
        user.set_password(new_password)
        user.reset_otp_hash = None
        user.reset_otp_expires = None
        db.session.commit()
        log_activity(user.username, "password reset",
                     "Password changed with the emailed code.")
        flash("Your password is changed. Please log in with the new one.")
        return redirect(url_for("auth.login"))
    email = request.args.get("email", "")
    return render_template("auth/reset_password.html", email=email)


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if request.method == "POST":
        # Learners log in with the email they signed up with. The
        # username lookup keeps older accounts (made before email
        # login) working too.
        ident = (request.form.get("email", "")
                 or request.form.get("username", "")).strip()
        user = (User.query.filter_by(email=ident.lower()).first()
                or User.query.filter_by(username=ident).first())
        if user and user.check_password(request.form.get("password", "")):
            if not user.is_active:
                flash("This account has been deactivated. Please contact the administrator.")
                return render_template("auth/login.html")
            # Admins never log in here: they use the admin login page
            # (name + secret code + password + authenticator code).
            if user.role == "admin":
                flash("Admins log in on the admin login page.")
                return redirect(url_for("auth.admin_login"))
            login_user(user)
            log_activity(user.username, "login",
                         f"{user.role.capitalize()} logged in.")
            return redirect_for_role(user)
        flash("Wrong email or password.")
    return render_template("auth/login.html")


@bp.route("/admin-login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def admin_login():
    """Admin login: name + secret code. Both must check out, and a
    wrong guess never says which one failed, so guessing teaches an
    attacker nothing. Two-factor is mandatory for admins: without an
    authenticator secret they must set one up first, with one they
    prove it on the code page."""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        secret_code = request.form.get("secret_code", "").strip()
        user = User.query.filter_by(username=username).first()
        ok = (user is not None
              and user.role == "admin"
              and user.is_active
              and user.admission_number is not None
              and user.admission_number == secret_code)
        if not ok:
            flash("Wrong name or secret code.")
            return render_template("auth/admin_login.html")
        if not user.totp_secret:
            session["pending_admin_setup_id"] = user.id
            return redirect(url_for("auth.two_factor"))
        session["pending_2fa_user_id"] = user.id
        return redirect(url_for("auth.verify_code"))
    return render_template("auth/admin_login.html")


@bp.route("/verify-code", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def verify_code():
    """Verify the 6-digit code from the authenticator app."""
    user_id = session.get("pending_2fa_user_id")
    user = User.query.get(user_id) if user_id else None
    if not user:
        # No admin waiting in the session (it expired, or the page was
        # opened on its own): back to the admin login to start again,
        # not the learner login, which cannot take an admin anywhere.
        return redirect(url_for("auth.admin_login"))
    if request.method == "POST":
        code = request.form.get("code", "").strip().replace(" ", "")
        # valid_window=1 accepts the code from the previous or next
        # 30-second step too, so a slow clock still works.
        if user.totp_secret and pyotp.TOTP(user.totp_secret).verify(code, valid_window=1):
            session.pop("pending_2fa_user_id", None)
            login_user(user)
            log_activity(user.username, "login",
                         "Admin logged in (two-factor code).")
            return redirect_for_role(user)
        flash("That code is wrong. Check your authenticator app and try again.")
    return render_template("auth/verify_code.html", username=user.username)


def _qr_data_url(otpauth_url):
    """QR code for the authenticator app, as a data URL for the page.
    Returns None when the qrcode library is not available; the page
    then shows the secret text and the otpauth:// link instead, so
    setup still works by typing the secret in by hand."""
    try:
        import qrcode
    except ImportError:
        return None
    img = qrcode.make(otpauth_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@bp.route("/two-factor", methods=["GET", "POST"])
def two_factor():
    """Turn two-factor login on or off (admins only). Turning it on
    shows a QR code and asks for one code from the authenticator app;
    the secret is only saved once that code checks out. Turning it off
    asks for a code or the password first, so a stolen session cannot
    quietly remove the second factor.

    Two ways in: a logged-in admin (the settings link), or an admin who
    just passed name + secret code + password at the admin login page
    and has no authenticator yet. The second one must finish setup
    before entering the portal: turning it on logs them in at once."""
    # Who is setting up. A logged-in admin, or the admin waiting in the
    # session after the admin login page. Anyone else goes to log in.
    if current_user.is_authenticated and current_user.role == "admin":
        user = current_user
        pending_setup = False
    else:
        pending_id = session.get("pending_admin_setup_id")
        user = User.query.get(pending_id) if pending_id else None
        if not user or user.role != "admin" or user.totp_secret:
            # No admin waiting to set up (session expired, or the page
            # was opened on its own): back to the admin login to start
            # again, not the learner login.
            return redirect(url_for("auth.admin_login"))
        pending_setup = True

    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "enable":
            secret = session.get("pending_totp_secret", "")
            code = request.form.get("code", "").strip().replace(" ", "")
            if secret and pyotp.TOTP(secret).verify(code, valid_window=1):
                user.totp_secret = secret
                db.session.commit()
                session.pop("pending_totp_secret", None)
                log_activity(user.username, "two-factor enabled",
                             "Two-factor login turned on.")
                if pending_setup:
                    # Setup done: the admin is logged in now, straight
                    # into the portal, with no extra login step.
                    session.pop("pending_admin_setup_id", None)
                    login_user(user)
                    log_activity(user.username, "login",
                                 "Admin logged in (two-factor set up).")
                    flash("Two-factor login is on. You are logged in.")
                    return redirect(url_for("admin.panel"))
                flash("Two-factor login is on. Keep your authenticator app safe.")
                return redirect(url_for("auth.two_factor"))
            flash("That code is wrong. Try again with the code your app shows now.")
        elif action == "disable":
            code = request.form.get("code", "").strip().replace(" ", "")
            password = request.form.get("password", "")
            code_ok = (user.totp_secret
                       and pyotp.TOTP(user.totp_secret).verify(code, valid_window=1))
            if code_ok or (password and user.check_password(password)):
                user.totp_secret = None
                db.session.commit()
                log_activity(user.username, "two-factor disabled",
                             "Two-factor login turned off.")
                flash("Two-factor login is off. You now log in with your password alone.")
                return redirect(url_for("auth.two_factor"))
            flash("That code or password is wrong. Two-factor login is still on.")
        return redirect(url_for("auth.two_factor"))

    # GET: show the page. A fresh secret is made for setup but only
    # kept in the session until a code proves the app was set up.
    enabled = bool(user.totp_secret)
    secret = session.get("pending_totp_secret") or pyotp.random_base32()
    if not enabled:
        session["pending_totp_secret"] = secret
    otpauth_url = pyotp.TOTP(secret).provisioning_uri(
        name=user.username, issuer_name="MotherTalk")
    qr_data_url = _qr_data_url(otpauth_url)
    return render_template("auth/two_factor.html", enabled=enabled,
                           secret=secret, otpauth_url=otpauth_url,
                           qr_data_url=qr_data_url, user=user,
                           pending_setup=pending_setup)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """My profile: the display picture and the name I am called by.

    The display picture is either one of the built-in cartoons or a
    picture the user uploads themselves. The nickname (username) can
    be changed here too, as long as the new one is free. The page
    also shows the contributor code, when the user is a contributor."""
    if request.method == "POST":
        # Nickname change, when the field was sent and is different.
        new_name = request.form.get("username", "").strip()
        if new_name and new_name != current_user.username:
            if not USERNAME_RE.match(new_name):
                flash("Username must be 3 to 20 characters, letters, numbers and underscore only.")
                return redirect(url_for("auth.profile"))
            if User.query.filter_by(username=new_name).first():
                flash("That username is taken. Please choose another one.")
                return redirect(url_for("auth.profile"))
            old_name = current_user.username
            current_user.username = new_name
            db.session.commit()
            log_activity(new_name, "username changed",
                         f"Username changed from {old_name} to {new_name}.")
            flash("Your username is now " + new_name + ".")
        # Built-in cartoon choice.
        choice = request.form.get("avatar", "")
        if choice:
            if choice not in [path for path, _ in BUILTIN_AVATARS]:
                flash("That picture is not one of the choices.")
                return redirect(url_for("auth.profile"))
            current_user.avatar = choice
            db.session.commit()
            log_activity(current_user.username, "avatar changed",
                         "Display picture changed to a cartoon.")
            flash("Your display picture is updated.")
            return redirect(url_for("auth.profile"))
        # Own picture upload.
        upload = request.files.get("photo")
        if upload and upload.filename:
            if upload.filename.rsplit(".", 1)[-1].lower() not in ("png", "jpg", "jpeg", "webp"):
                flash("Please upload a picture: PNG, JPG or WebP.")
                return redirect(url_for("auth.profile"))
            # 2 MB limit, so a huge photo cannot fill the disk.
            upload.seek(0, os.SEEK_END)
            size = upload.tell()
            upload.seek(0)
            if size > 2 * 1024 * 1024:
                flash("That picture is too big. Please use one under 2 MB.")
                return redirect(url_for("auth.profile"))
            folder = os.path.join(current_app.static_folder,
                                  "img", "avatars", "uploads")
            os.makedirs(folder, exist_ok=True)
            safe = secure_filename(upload.filename)
            stem, ext = os.path.splitext(safe)
            name = f"user{current_user.id}_{stem[:20]}{ext.lower()}"
            upload.save(os.path.join(folder, name))
            current_user.avatar = f"img/avatars/uploads/{name}"
            db.session.commit()
            log_activity(current_user.username, "avatar changed",
                         "Display picture uploaded.")
            flash("Your display picture is updated.")
            return redirect(url_for("auth.profile"))
        flash("Nothing to change. Pick a cartoon or upload a picture.")
        return redirect(url_for("auth.profile"))
    from app import gamification
    game = gamification.summary(current_user.id) if current_user.role == "learner" else None
    return render_template("auth/profile.html", avatars=BUILTIN_AVATARS,
                           game=game)


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
