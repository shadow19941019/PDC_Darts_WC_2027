from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from . import db
from decimal import Decimal, ROUND_FLOOR

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(
        db.String(40),
        unique=True,
        nullable=False,
        index=True
    )
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    predictions = db.relationship(
        "Prediction",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    external_id = db.Column(
        db.String(40),
        unique=True,
        nullable=False,
        index=True
    )
    start_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        index=True
    )
    session_name = db.Column(db.String(40), nullable=False)
    round_name = db.Column(db.String(40), nullable=False)
    player1 = db.Column(db.String(100), nullable=False)
    player2 = db.Column(db.String(100), nullable=False)
    winner = db.Column(db.String(10))
    most_180 = db.Column(db.String(10))
    highest_checkout = db.Column(db.String(10))
    predictions = db.relationship(
        "Prediction",
        back_populates="match",
        cascade="all, delete-orphan"
    )
    @property
    def is_locked(self):
        now = datetime.now(timezone.utc)
        start = self.start_at
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        return now >= start

    def player_name(self, code):
        return {
            "p1": self.player1,
            "p2": self.player2
        }.get(code, "–")

class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )
    match_id = db.Column(
        db.Integer,
        db.ForeignKey("match.id"),
        nullable=False
    )
    winner = db.Column(db.String(10), nullable=False)
    most_180 = db.Column(db.String(10), nullable=False)
    highest_checkout = db.Column(db.String(10), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    user = db.relationship(
        "User",
        back_populates="predictions"
    )
    match = db.relationship(
        "Match",
        back_populates="predictions"
    )
    __table_args__ = (
        db.UniqueConstraint("user_id", "match_id"),
    )
    @property
    def points(self):
        return sum(
            (
                self.winner == self.match.winner,
                self.most_180 == self.match.most_180,
                self.highest_checkout == self.match.highest_checkout
            )
        ) if self.match.winner else 0

# ==========================================
# VILÁGBAJNOKI ODDSOK
# ==========================================

class ChampionOdds(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    player_name = db.Column(
        db.String(100),
        unique=True,
        nullable=False,
        index=True
    )

    odds = db.Column(
        db.Numeric(10, 2),
        nullable=False
    )

    @property
    def points(self):

        calculated = (
            self.odds * Decimal("5")
        ).to_integral_value(
            rounding=ROUND_FLOOR
        )

        return min(
            100,
            int(calculated)
        )

# ==========================================
# VILÁGBAJNOKI TIPPEK
# ==========================================

class ChampionPrediction(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        unique=True,
        nullable=False
    )

    champion_odds_id = db.Column(
        db.Integer,
        db.ForeignKey("champion_odds.id"),
        nullable=False
    )

    potential_points = db.Column(
        db.Integer,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    user = db.relationship("User")

    champion = db.relationship("ChampionOdds")
