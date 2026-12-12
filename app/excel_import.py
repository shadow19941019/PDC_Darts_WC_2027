from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from openpyxl import load_workbook

from . import db
from .models import Match, ChampionOdds
from decimal import Decimal, InvalidOperation

def _result_code(value, p1, p2):
    if value is None:
        return None

    s = str(value).strip()

    if s == p1:
        return "p1"

    if s == p2:
        return "p2"

    return None


def import_matches(file_obj):

    wb = load_workbook(file_obj, data_only=False)

    if "Meccsek" not in wb.sheetnames:
        raise ValueError("Hiányzik a 'Meccsek' munkalap.")

    ws = wb["Meccsek"]

    # Oszlopnevek beolvasása
    headers = {
        str(c.value).strip(): i
        for i, c in enumerate(ws[1], 1)
        if c.value is not None
    }

    required = [
        "#",
        "Dátum",
        "Szakasz",
        "Kezdés",
        "Forduló",
        "Játékos 1",
        "Játékos 2"
    ]

    missing = [x for x in required if x not in headers]

    if missing:
        raise ValueError(
            "Hiányzó oszlop(ok): " + ", ".join(missing)
        )

    count = 0

    # ==========================================
    # EXCEL SOROK FELDOLGOZÁSA
    # ==========================================

    for row in range(2, ws.max_row + 1):

        ext = ws.cell(row, headers["#"]).value
        if isinstance(ext, float) and ext.is_integer():
            ext = int(ext)
        p1 = ws.cell(row, headers["Játékos 1"]).value
        p2 = ws.cell(row, headers["Játékos 2"]).value

        if not ext or not p1 or not p2:
            continue

        # ==========================================
        # DÁTUM ÉS IDŐPONT
        # ==========================================

        date_val = ws.cell(
            row,
            headers["Dátum"]
        ).value

        time_val = ws.cell(
            row,
            headers["Kezdés"]
        ).value

        if not isinstance(date_val, datetime):
            date_val = datetime.fromisoformat(
                str(date_val)
            )

        hour = getattr(time_val, "hour", 0)
        minute = getattr(time_val, "minute", 0)

        local_time = datetime(
            date_val.year,
            date_val.month,
            date_val.day,
            hour,
            minute,
            tzinfo=ZoneInfo("Europe/Budapest")
        )

        start = local_time.astimezone(timezone.utc)

        # ==========================================
        # MECCS LÉTREHOZÁSA VAGY FRISSÍTÉSE
        # ==========================================

        match = (
            Match.query.filter_by(
                external_id=str(ext)
            ).first()
            or Match(external_id=str(ext))
        )

        match.start_at = start

        match.session_name = str(
            ws.cell(row, headers["Szakasz"]).value
        )

        match.round_name = str(
            ws.cell(row, headers["Forduló"]).value
        )

        match.player1 = str(p1)
        match.player2 = str(p2)

        # ==========================================
        # EREDMÉNYEK MEGHATÁROZÁSA
        # ==========================================

        # Először megpróbáljuk beolvasni
        # az Excel eredményoszlopait.

        if "Győztes" in headers:
            match.winner = _result_code(
                ws.cell(row, headers["Győztes"]).value,
                match.player1,
                match.player2
            )

        if "Több 180" in headers:
            match.most_180 = _result_code(
                ws.cell(row, headers["Több 180"]).value,
                match.player1,
                match.player2
            )

        if "Magasabb kiszálló" in headers:
            match.highest_checkout = _result_code(
                ws.cell(
                    row,
                    headers["Magasabb kiszálló"]
                ).value,
                match.player1,
                match.player2
            )

        # ==========================================
        # EREDMÉNYEK SZÁMÍTÁSA SZÁMÉRTÉKEKBŐL
        # ==========================================

        # A számértékek elsőbbséget élveznek
        # az Excel képleteivel szemben.

        for target, left, right in [

            ("winner", "Szett J1", "Szett J2"),

            ("most_180", "180 J1", "180 J2"),

            (
                "highest_checkout",
                "Legmagasabb kiszálló J1",
                "Legmagasabb kiszálló J2"
            )

        ]:

            if left in headers and right in headers:

                a = ws.cell(
                    row,
                    headers[left]
                ).value

                b = ws.cell(
                    row,
                    headers[right]
                ).value

                if (
                    isinstance(a, (int, float))
                    and isinstance(b, (int, float))
                    and not isinstance(a, bool)
                    and not isinstance(b, bool)
                ):

                    if a > b:
                        setattr(match, target, "p1")

                    elif b > a:
                        setattr(match, target, "p2")

                    else:
                        setattr(match, target, None)

        # ==========================================
        # ADATBÁZIS MENTÉS
        # ==========================================

        db.session.add(match)

        count += 1

    db.session.commit()

    return count

# ==========================================
# VILÁGBAJNOKI ODDSOK IMPORTÁLÁSA
# ==========================================

def import_champion_odds(file_obj):

    wb = load_workbook(
        file_obj,
        data_only=True
    )

    if "Oddsok" not in wb.sheetnames:
        raise ValueError(
            "Hiányzik az 'Oddsok' munkalap."
        )

    ws = wb["Oddsok"]

    imported = 0

    # Az Excelben:
    # M oszlop = játékos
    # N oszlop = odds
    # 9-136. sor = 128 játékos

    players_to_import = []

    for row in range(9, 137):

        player_name = ws.cell(
            row=row,
            column=13
        ).value

        odds_value = ws.cell(
            row=row,
            column=14
        ).value

        if not player_name or odds_value is None:
            raise ValueError(
                f"Hiányzó játékos vagy odds a {row}. sorban."
            )

        player_name = str(player_name).strip()

        # Magyar tizedesvessző kezelése

        odds_text = str(odds_value).strip()

        odds_text = odds_text.replace(",", ".")

        try:

            odds = Decimal(odds_text)

        except InvalidOperation:

            raise ValueError(
                f"Hibás odds a {row}. sorban: {odds_value}"
            )

        if not odds.is_finite() or odds < 1:

            raise ValueError(
                f"Érvénytelen odds a {row}. sorban."
            )

        players_to_import.append(
            (player_name, odds)
        )

    # Duplikált játékosnevek ellenőrzése

    names = [
        name for name, odds in players_to_import
    ]

    if len(set(names)) != 128:

        raise ValueError(
            "A játékoslistában duplikált nevek vannak."
        )

    # ==========================================
    # ADATBÁZIS FRISSÍTÉSE
    # ==========================================

    for player_name, odds in players_to_import:

        player = ChampionOdds.query.filter_by(
            player_name=player_name
        ).first()

        if player is None:

            player = ChampionOdds(
                player_name=player_name,
                odds=odds
            )

        else:

            # A már rögzített oddsokat nem írjuk felül.
            # Így a tippjáték pontértékei állandók.

            if player.odds != odds:

                raise ValueError(
                    f"Megváltozott odds: {player_name}. "
                    "A rögzített oddsok nem módosíthatók."
                )

        db.session.add(player)

        imported += 1

    db.session.commit()

    return imported
