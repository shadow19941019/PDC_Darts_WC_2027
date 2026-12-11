from collections import defaultdict
from datetime import datetime, timezone
from functools import wraps
from flask import abort, flash, redirect, render_template, request, url_for, Response
from flask_login import current_user, login_required, login_user, logout_user
from . import db
from .excel_import import import_matches
from .models import (
    Match,
    Prediction,
    User,
    ChampionOdds,
    ChampionPrediction
)
from zoneinfo import ZoneInfo
import json

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin: abort(403)
        return fn(*args, **kwargs)
    return wrapped

# ==========================================
# VILÁGBAJNOKI TIPP HATÁRIDEJE
# ==========================================

CHAMPION_DEADLINE = datetime(
    2026,
    12,
    11,
    18,
    0,
    tzinfo=timezone.utc
)


def champion_predictions_locked():

    now = datetime.now(timezone.utc)

    return now >= CHAMPION_DEADLINE

def register_routes(app):
    @app.get("/")
    def index():
        if current_user.is_authenticated: return redirect(url_for("matches"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and user.check_password(request.form.get("password", "")):
                login_user(user); return redirect(url_for("matches"))
            flash("Hibás felhasználónév vagy jelszó.", "danger")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout(): logout_user(); return redirect(url_for("login"))

    @app.get("/matches")
    @login_required
    def matches():
        items = Match.query.order_by(
            Match.start_at,
            Match.id
        ).all()
        own = {
            p.match_id:p 
            for p in Prediction.query.filter_by(
                user_id=current_user.id
            ).all()
        }
        
        local_times={}
        
        for match in items:
            utc_time = match.start_at
            
            if utc_time.tzinfo is None:
                utc_time = utc_time.replace(
                    tzinfo=timezone.utc
                )
            local_times[match.id] = utc_time.astimezone(
                ZoneInfo("Europe/Budapest")
            )

        return render_template(
            "matches.html", 
            matches=items, 
            own=own,
            local_times=local_times
        )

    @app.post("/predict/<int:match_id>")
    @login_required
    def predict(match_id):
        match = db.get_or_404(Match, match_id)
        if match.is_locked: abort(403)
        values = {k:request.form.get(k) for k in ("winner","most_180","highest_checkout")}
        if values["winner"] not in {"p1","p2"} or values["most_180"] not in {"p1","p2"} or values["highest_checkout"] not in {"p1","p2"}:
            flash("Mindhárom tippet add meg.", "danger"); return redirect(url_for("matches"))
        p = Prediction.query.filter_by(user_id=current_user.id, match_id=match.id).first() or Prediction(user_id=current_user.id, match_id=match.id)
        p.winner, p.most_180, p.highest_checkout = values["winner"], values["most_180"], values["highest_checkout"]
        db.session.add(p); db.session.commit(); flash("Tipp elmentve.", "success")
        return redirect(url_for("matches") + f"#match-{match.id}")

    @app.get("/leaderboard")
    @login_required
    def leaderboard():
        rows=[]
        for user in User.query.filter_by(is_admin=False).all():
            preds=Prediction.query.filter_by(user_id=user.id).all()
            cats=[sum(p.winner==p.match.winner for p in preds if p.match.winner),sum(p.most_180==p.match.most_180 for p in preds if p.match.most_180),sum(p.highest_checkout==p.match.highest_checkout for p in preds if p.match.highest_checkout)]
            rows.append((user, *cats, sum(cats)))
        rows.sort(key=lambda x:(-x[4], x[0].username.lower()))
        return render_template("leaderboard.html", rows=rows)

    @app.get("/community")
    @login_required
    def community():
        locked=Match.query.filter(Match.start_at <= datetime.now(timezone.utc)).order_by(Match.start_at.desc()).all()
        users=User.query.filter_by(is_admin=False).order_by(User.username).all()
        pred={(p.user_id,p.match_id):p for p in Prediction.query.all()}
        return render_template("community.html", matches=locked, users=users, pred=pred)

    @app.route("/admin", methods=["GET", "POST"])
    @admin_required
    def admin():
        if request.method == "POST":
            file=request.files.get("excel")
            if not file or not file.filename.lower().endswith(".xlsx"):
                flash("Válassz egy .xlsx fájlt.", "danger")
            else:
                try: flash(f"{import_matches(file)} meccs importálva/frissítve.", "success")
                except Exception as exc: db.session.rollback(); flash(f"Importhiba: {exc}", "danger")
        return render_template("admin.html", users=User.query.order_by(User.username).all())

    @app.post("/admin/users")
    @admin_required
    def create_user():
        username=request.form.get("username", "").strip(); password=request.form.get("password", "")
        if len(username)<2 or len(password)<6: flash("Legalább 2 karakteres név és 6 karakteres jelszó kell.", "danger")
        elif User.query.filter_by(username=username).first(): flash("Ez a felhasználónév már létezik.", "danger")
        else:
            u=User(username=username); u.set_password(password); db.session.add(u); db.session.commit(); flash("Felhasználó létrehozva.", "success")
        return redirect(url_for("admin"))

        # ==========================================
    # ADATBÁZIS BIZTONSÁGI MENTÉSE
    # ==========================================

    @app.get("/admin/backup")
    @admin_required
    def backup_database():

        users = User.query.all()
        matches = Match.query.all()
        predictions = Prediction.query.all()

        backup = {
            "backup_version": 1,

            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "users": [],

            "matches": [],

            "predictions": []
        }

        # FELHASZNÁLÓK

        for user in users:

            backup["users"].append({
                "id": user.id,
                "username": user.username,
                "password_hash": user.password_hash,
                "is_admin": user.is_admin
            })

        # MÉRKŐZÉSEK

        for match in matches:

            backup["matches"].append({
                "id": match.id,
                "external_id": match.external_id,
                "start_at": match.start_at.isoformat(),
                "session_name": match.session_name,
                "round_name": match.round_name,
                "player1": match.player1,
                "player2": match.player2,
                "winner": match.winner,
                "most_180": match.most_180,
                "highest_checkout": match.highest_checkout
            })

        # TIPPEK

        for prediction in predictions:

            backup["predictions"].append({
                "id": prediction.id,
                "user_id": prediction.user_id,
                "match_id": prediction.match_id,
                "winner": prediction.winner,
                "most_180": prediction.most_180,
                "highest_checkout": prediction.highest_checkout,
                "updated_at": (
                    prediction.updated_at.isoformat()
                    if prediction.updated_at
                    else None
                )
            })

        # JSON ELŐÁLLÍTÁSA

        json_data = json.dumps(
            backup,
            ensure_ascii=False,
            indent=4
        )

        filename = (
            "PDC_backup_"
            + datetime.now(timezone.utc).strftime(
                "%Y%m%d_%H%M%S"
            )
            + ".json"
        )

        return Response(
            json_data,
            mimetype="application/json",
            headers={
                "Content-Disposition":
                    f'attachment; filename="{filename}"',
                "Cache-Control": "no-store"
            }
        )

        # ==========================================
    # VILÁGBAJNOKI TIPPELÉS
    # ==========================================

    @app.get("/champion")
    @login_required
    def champion():

        players = ChampionOdds.query.order_by(
            ChampionOdds.player_name
        ).all()

        prediction = ChampionPrediction.query.filter_by(
            user_id=current_user.id
        ).first()

        locked = champion_predictions_locked()

        return render_template(
            "champion.html",
            players=players,
            prediction=prediction,
            locked=locked
        )

        # ==========================================
    # VILÁGBAJNOKI TIPP MENTÉSE
    # ==========================================

    @app.post("/champion/predict")
    @login_required
    def predict_champion():

        # Határidő ellenőrzése

        if champion_predictions_locked():
            abort(403)

        # Kiválasztott játékos azonosítója

        player_id = request.form.get(
            "champion_id",
            type=int
        )

        if player_id is None:
            flash(
                "Válassz egy játékost!",
                "danger"
            )

            return redirect(url_for("champion"))

        # Játékos keresése

        player = db.get_or_404(
            ChampionOdds,
            player_id
        )

        # Korábbi tipp keresése

        prediction = ChampionPrediction.query.filter_by(
            user_id=current_user.id
        ).first()

        # Ha még nincs tipp, létrehozzuk

        if prediction is None:

            prediction = ChampionPrediction(
                user_id=current_user.id,
                champion_odds_id=player.id,
                potential_points=player.points
            )

        # Ha már van tipp, módosítjuk

        else:

            prediction.champion_odds_id = player.id

            prediction.potential_points = player.points

            prediction.updated_at = datetime.now(
                timezone.utc
            )

        # Mentés

        db.session.add(prediction)

        db.session.commit()

        flash(
            "Világbajnoki tipped sikeresen elmentve!",
            "success"
        )

        return redirect(url_for("champion"))
